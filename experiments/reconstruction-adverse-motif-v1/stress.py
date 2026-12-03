#!/usr/bin/env python3
"""Fresh stress fixtures; source-observation motif proposals, explicit abstention."""
import argparse, hashlib, json, sys, time
from pathlib import Path
import numpy as np
from scipy.ndimage import binary_dilation,label
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-repeated-motif-v1"))
import motif as m
p=m.p;s=m.s;o=m.o
FAMILIES=("separated","near_touch","overlap","restricted_views","near_distinct")
OBS=[(16,7),(76,-21),(136,15),(196,-9),(256,12),(316,-19),(29,52),(209,-48)]
HELD=[(41,32),(118,-35),(237,26),(329,-30)]
def sha(b):return hashlib.sha256(b).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def oracle(family,rng):
    # Dense source meshes; no original centers, labels, frame or count provided to estimator.
    R=m.rot(rng);off=rng.uniform(-.045,.045,3)
    spacing={"separated":.46,"near_touch":.285,"overlap":.21,"restricted_views":.46,"near_distinct":.46}[family]
    base=np.array([.151,.110,.085])*rng.uniform(.96,1.04)
    parts=[];labels=[]
    for j in range(2):
        for i in range(3):
            loc=np.array([(i-1)*spacing,(j-.5)*.51,.018*((i+j)%2)])
            k=(i+j)%2
            # Deliberately similar, but unequal, shapes in near_distinct; otherwise alternating distinct sizes.
            fac=np.array([1.025,.98,1.01]) if family=="near_distinct" else np.array([1.09,.77,.71])
            r=base*(fac if k else 1.)
            if family in ("near_touch","overlap"):Q=R.copy()
            else:Q=m.rot(rng)
            parts.append(s.primitive(loc@R.T+off,r,Q,2.));labels.append(k)
    old=(p.LAT,p.LON);p.LAT,p.LON=24,32
    try:v,f=p.combine(*zip(*(p.indexed_part(x) for x in parts)))
    finally:p.LAT,p.LON=old
    return v,f,{"family":family,"parts":parts,"template_labels":labels}
def count_clusters(points,vox):
    q=np.floor(points/vox).astype(int);ix=q-q.min(0)+3;shape=tuple((ix.max(0)+4).tolist());assert max(shape)<200
    occ=np.zeros(shape,bool);occ[tuple(ix.T)]=True
    st=np.ones((3,3,3),bool);lab,n=label(binary_dilation(occ,structure=st),structure=st)
    ids=lab[tuple(ix.T)];return sum(int((ids==k).sum())>=80 for k in range(1,n+1))
def evidence_guard(obs,groups,parts,methods,rec,observed):
    allpoints=np.concatenate([o.lift(x) for x in obs])
    counts=[count_clusters(allpoints,v) for v in (.020,.025,.030)]
    # Guard features depend only on visible geometry. No oracle count.
    max_error=0.;min_octants=8
    for g,part in zip(groups,parts):
        loc=(g-np.asarray(part["center"]))@np.asarray(part["basis"])/np.asarray(part["radii"])
        max_error=max(max_error,float(np.quantile(np.abs(np.linalg.norm(loc,axis=1)-1),.95)))
        octants=(loc[:,0]>=0).astype(int)*4+(loc[:,1]>=0).astype(int)*2+(loc[:,2]>=0).astype(int)
        min_octants=min(min_octants,sum(np.count_nonzero(octants==k)>=8 for k in range(8)))
    spread=0.
    for d in rec["definitions"]:
        ids=[int(x["id"][1:]) for x in rec["instances"] if x["definition"]==d["id"]]
        for i in ids:
            for j in ids:spread=max(spread,float(np.linalg.norm(np.log(parts[i]["radii"])-np.log(parts[j]["radii"]))))
    reasons=[]
    if len(obs)<4:reasons.append("insufficient_camera_diversity")
    if len(set(counts))!=1 or counts[1]!=len(groups):reasons.append("segmentation_scale_instability")
    if any(x!="algebraic" for x in methods):reasons.append("fallback_shape_fit")
    if max_error>.065:reasons.append("surface_fit_residual")
    if min_octants<6:reasons.append("incomplete_sampled_surface_octants")
    if observed["objective"]>.10:reasons.append("observed_ray_residual")
    if spread>.055:reasons.append("incompatible_shared_radii")
    return {"decision":"ABSTAIN" if reasons else "PROVISIONAL","reasons":reasons,"scale_component_counts":counts,"max_radial_p95":max_error,"min_occupied_octants":min_octants,"max_shared_log_radii_distance":spread,"hidden_geometry":"UNKNOWN"}
def run_case(out,family,rng):
    out.mkdir();v,f,truth=oracle(family,rng);raw=p.glb(v,f);angles=OBS[:2] if family=="restricted_views" else OBS
    obs=m.render(v,f,angles)
    for i,x in enumerate(obs):o.save_obs(out,"observed-"+str(i),x)
    candidate=None;guard={"decision":"ABSTAIN","reasons":["no_admissible_proposal"],"hidden_geometry":"UNKNOWN"};frozen={"scope":"observed only","cameras":angles,"held":HELD}
    try:
        groups,seg=m.clusters(obs);fits=[m.fit(g) for g in groups];parts=[x[0] for x in fits];methods=[x[1] for x in fits];rows={};products={}
        for g in m.partitions(parts):
            rec=m.recipe(parts,g);q,t=m.compile_recipe(rec);b=p.glb(q,t);rb=m.encode(rec)
            cv,cf=m.compile_recipe(json.loads(rb));assert p.glb(cv,cf)==b
            score,_=m.metric(obs,q,t);tag="templates-"+str(len(g))
            rows[tag]={"observed":score,"templates":len(g),"recipe_sha256":sha(rb),"glb_sha256":sha(b),"recipe_bytes":len(rb)}
            products[tag]=(rec,q,t);(out/(tag+"-recipe.json")).write_bytes(rb);(out/(tag+"-candidate.glb")).write_bytes(b)
        base="templates-"+str(len(parts));limit=rows[base]["observed"]["objective"]+m.TOL
        selected=min((k for k in rows if rows[k]["observed"]["objective"]<=limit),key=lambda k:(rows[k]["templates"],rows[k]["observed"]["objective"],k))
        rec,q,t=products[selected];guard=evidence_guard(obs,groups,parts,methods,rec,rows[selected]["observed"])
        candidate=(rec,q,t);frozen.update({"rows":rows,"selected":selected,"baseline":base,"segmentation":seg,"fit_methods":methods})
    except (AssertionError,ValueError,np.linalg.LinAlgError) as e:
        frozen["proposal_failure"]=type(e).__name__
    frozen["guard"]=guard;write(out/"frozen.json",frozen);digest=sha((out/"frozen.json").read_bytes())
    # Truth and held images are only consumed after frozen observed-only selection.
    held=m.render(v,f,HELD);(out/"reference.glb").write_bytes(raw);write(out/"reference-oracle.json",truth)
    for i,x in enumerate(held):o.save_obs(out,"held-"+str(i),x)
    grouping=None;metrics=None;safe=False
    if candidate is not None:
        rec,q,t=candidate;metrics,rr=m.metric(held,q,t);grouping=m.grouping_truth(rec,truth)
        safe=grouping["matched_centers"]==grouping["reference_instances"]==grouping["recovered_instances"] and not grouping["fp_pairs"] and not grouping["fn_pairs"] and metrics["mean_iou"]>=.90
        m.review(out,held,{"proposal":rr})
    else:m.review(out,held,{})
    report={"family":family,"reference_sha256":sha(raw),"frozen_sha256":digest,"guard":guard,"baseline_proposal":candidate is not None,"truth_grouping":grouping,"held_metrics":metrics,"scoped_correct":safe,"unsafe_baseline":candidate is not None and not safe,"unsafe_guarded":guard["decision"]=="PROVISIONAL" and not safe,"guarded_correct":guard["decision"]=="PROVISIONAL" and safe,"scope":"Synthetic analytic stress only; provisional decision is not product acceptance or population risk calibration."}
    write(out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="held_metrics"}|{"held_iou":metrics["mean_iou"] if metrics else None},sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=(18311,29741),required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(m.__file__).read_bytes())=="fa39c5087f5b8e4aaab7bddd5c07d06afc612d4c";assert not set(OBS)&set(HELD);o.control()
    rng=np.random.default_rng(a.seed);rows=[run_case(a.out/f,f,rng) for f in FAMILIES];assert len({r["reference_sha256"] for r in rows})==len(rows)
    summary={"seed":a.seed,"cases":len(rows),"baseline_proposals":sum(r["baseline_proposal"] for r in rows),"unsafe_baseline":sum(r["unsafe_baseline"] for r in rows),"guarded_provisional":sum(r["guard"]["decision"]=="PROVISIONAL" for r in rows),"unsafe_guarded":sum(r["unsafe_guarded"] for r in rows),"guarded_correct":sum(r["guarded_correct"] for r in rows),"source_sha256":sha(Path(__file__).read_bytes()),"reference_hashes":[r["reference_sha256"] for r in rows],"scope":"Fixed exploratory thresholds, not calibrated risk or production admission."};write(a.out/"report.json",summary);print(json.dumps(summary,sort_keys=True),flush=True)
if __name__=="__main__":main()
