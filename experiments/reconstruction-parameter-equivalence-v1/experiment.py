#!/usr/bin/env python3
"""Blocked factorial screening: observed-only parameter equivalence, approximate families and overrides."""
import argparse,hashlib,itertools,json,sys
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-repeated-motif-v1"))
import motif as m
p=m.p;s=m.s;o=m.o
OBS=[(11,8),(57,-22),(103,18),(149,-12),(193,11),(239,-16),(285,42),(331,-38)]
HELD=[(34,30),(121,-31),(208,35),(307,-27)]
FACTORS={"shape_delta":[0.,.015,.08],"depth_quantum":[0.,.002],"views":[4,8]}
TOL=.005
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def oracle(delta,seed):
    rng=np.random.default_rng(seed);R=m.rot(rng);off=rng.uniform(-.035,.035,3)
    r=np.array([.146,.107,.079])*rng.uniform(.90,1.08);parts=[];labels=[]
    for i,(y,x) in enumerate(itertools.product((-.34,.34),(-.49,0.,.49))):
        k=i%2;radius=r*np.exp(np.array([1.,-.7,.45])*delta*k)
        parts.append(s.primitive(np.array([x,y,.018*(2*k-1)])@R.T+off,radius,m.rot(rng),2.));labels.append(k if delta else 0)
    old=(p.LAT,p.LON);p.LAT,p.LON=24,32
    try:v,f=p.combine(*zip(*(p.indexed_part(q) for q in parts)))
    finally:p.LAT,p.LON=old
    return v,f,{"parts":parts,"template_labels":labels}
def views(v,f,n,quantum):
    angles=OBS if n==8 else OBS[::2];obs=m.render(v,f,angles)
    for x in obs:
        if quantum:
            d=x["depth"].copy();mask=x["mask"];d[mask]=np.round(d[mask]/quantum)*quantum;x["depth"]=d
    return obs,angles
def fit_parameters(obs):
    groups,seg=m.clusters(obs);full=[m.fit(g) for g in groups];parts=[q for q,method in full]
    # Block split by camera; each visible sample associated with a full-data component center.
    centers=np.asarray([q["center"] for q in parts]);est=[]
    for half in (obs[::2],obs[1::2]):
        pts=np.concatenate([o.lift(x) for x in half]);d=np.linalg.norm(pts[:,None,:]-centers[None,:,:],axis=2);idx=np.argmin(d,axis=1);sub=[]
        for i in range(len(parts)):
            q=pts[idx==i]
            if len(q)<80:sub.append(None);continue
            r,method=m.fit(q);sub.append(r if method=="algebraic" else None)
        est.append(sub)
    log=np.log([q["radii"] for q in parts]);unc=[]
    for i,(part,method) in enumerate(full):
        if method!="algebraic" or any(a[i] is None for a in est):unc.append(None)
        else:
            # Empirical sensitivity envelope, not a statistical confidence interval.
            u=max(float(np.max(np.abs(np.log(a[i]["radii"])-log[i]))) for a in est)
            unc.append(u+.0005)
    return parts,log,unc,seg
def relation(a,b,ua,ub):
    d=float(np.max(np.abs(a-b)))
    if ua is None or ub is None:return "unknown",d,None,None
    lower=max(0.,d-ua-ub);upper=d+ua+ub
    return ("equivalent_within_tolerance" if upper<=TOL else "distinct" if lower>TOL else "unknown"),d,lower,upper
def approx_recipe(parts,log):
    # Approximate template families are not exact equivalence assertions. Effective radii remain instance-specific.
    groups=[]
    for i in range(len(parts)):
        possible=[g for g in groups if all(np.max(np.abs(log[i]-log[j]))<=.12 for j in g)]
        if possible:possible[0].append(i)
        else:groups.append([i])
    rec=m.recipe(parts,groups);rec["schema"]="oneirifact.public-rdte.approximate-variant-assembly/v1"
    for x in rec["instances"]:
        x["radii_override"]=parts[int(x["id"][1:])]["radii"]
    rec["definition_semantics"]="approximate family; absolute instance radii override; not exact identity"
    return rec
def compile_variant(rec):
    defs={d["id"]:d for d in rec["definitions"]};assert len(defs)==len(rec["definitions"])
    ids=set();blocks=[]
    for x in rec["instances"]:
        assert x["id"] not in ids;ids.add(x["id"]);d=defs[x["definition"]]
        q=s.primitive(x["center"],x.get("radii_override",d["radii"]),x["basis"],d["power"])
        v,f=p.indexed_part(q);assert p.valid(p.audit(v,f));blocks.append((v,f))
    return p.combine(*zip(*blocks))
def run(out,seed,delta,quantum,n):
    out.mkdir();v,f,truth=oracle(delta,seed);ref=p.glb(v,f);obs,angles=views(v,f,n,quantum)
    parts,log,unc,seg=fit_parameters(obs);pairs=[]
    for i,j in itertools.combinations(range(len(parts)),2):
        label,d,lo,hi=relation(log[i],log[j],unc[i],unc[j]);pairs.append({"pair":[i,j],"decision":label,"distance":d,"lower":lo,"upper":hi})
    indep=m.recipe(parts,[[i] for i in range(len(parts))]);baseline=None;rows=[]
    for g in m.partitions(parts):
        rec=m.recipe(parts,g);q,t=m.compile_recipe(rec);loss,_=m.metric(obs,q,t);rows.append((rec,loss))
    limit=rows[0][1]["objective"]+m.TOL
    baseline=min((r for r,l in rows if l["objective"]<=limit),key=lambda r:len(r["definitions"]))
    variant=approx_recipe(parts,log)
    recipes={"independent":indep,"baseline":baseline,"variant":variant};meshes={};frozen={"factors":{"shape_delta":delta,"depth_quantum":quantum,"views":n},"observed_cameras":angles,"held_cameras":HELD,"uncertainty":unc,"pair_decisions":pairs,"segmentation":seg,"recipes":{}}
    for tag,rec in recipes.items():
        comp=compile_variant if tag=="variant" else m.compile_recipe;q,t=comp(rec);rb=m.encode(rec);b=p.glb(q,t)
        q2,t2=comp(json.loads(rb));assert p.glb(q2,t2)==b
        score,_=m.metric(obs,q,t);meshes[tag]=(q,t);frozen["recipes"][tag]={"recipe_sha256":sha(rb),"glb_sha256":sha(b),"observed":score,"definitions":len(rec["definitions"]),"bytes":len(rb)}
        (out/(tag+"-recipe.json")).write_bytes(rb);(out/(tag+"-candidate.glb")).write_bytes(b)
    assert np.array_equal(meshes["variant"][0],meshes["independent"][0]) and np.array_equal(meshes["variant"][1],meshes["independent"][1])
    # Positive/negative edit controls: changing one override must only affect that instance.
    edited=json.loads(m.encode(variant));edited["instances"][0]["radii_override"][0]*=1.1
    ev,ef=compile_variant(edited);nv=178;assert not np.array_equal(ev[:nv],meshes["variant"][0][:nv]) and np.array_equal(ev[nv:],meshes["variant"][0][nv:])
    write(out/"edited-recipe.json",edited);(out/"edited-example.glb").write_bytes(p.glb(ev,ef))
    # A default-only instance follows the shared definition, overridden instances do not.
    default=json.loads(m.encode(variant));default["instances"][0].pop("radii_override");dv,df=compile_variant(default)
    did=default["instances"][0]["definition"];next(x for x in default["definitions"] if x["id"]==did)["radii"][0]*=1.1
    dd,ff=compile_variant(default);assert not np.array_equal(dd[:nv],dv[:nv]) and np.array_equal(dd[nv:],dv[nv:])
    write(out/"frozen.json",frozen);digest=sha((out/"frozen.json").read_bytes())
    # Truth and held images first consumed here.
    held=m.render(v,f,HELD);(out/"reference.glb").write_bytes(ref);write(out/"reference-oracle.json",truth)
    c=np.asarray([q["center"] for q in parts]);t=np.asarray([q["center"] for q in truth["parts"]]);dist=np.linalg.norm(c[:,None,:]-t[None,:,:],axis=2);ii,jj=linear_sum_assignment(dist);match={int(i):int(j) for i,j in zip(ii,jj) if dist[i,j]<.10}
    count={"tp":0,"fp":0,"tn":0,"fn":0,"unknown_same":0,"unknown_distinct":0,"unmatched":0}
    for q in pairs:
        i,j=q["pair"];decision=q["decision"]
        if i not in match or j not in match:count["unmatched"]+=1;continue
        same=truth["template_labels"][match[i]]==truth["template_labels"][match[j]]
        if decision=="unknown":count["unknown_same" if same else "unknown_distinct"]+=1
        elif decision=="equivalent_within_tolerance":count["tp" if same else "fp"]+=1
        else:count["fn" if same else "tn"]+=1
    scores={};panels={}
    for tag,(q,t) in meshes.items():
        score,rr=m.metric(held,q,t);scores[tag]={"held":score,"definitions":frozen["recipes"][tag]["definitions"],"recipe_bytes":frozen["recipes"][tag]["bytes"]};panels[tag]=rr
    m.review(out,held,panels)
    r={"factors":frozen["factors"],"seed":seed,"reference_sha256":sha(ref),"freeze_sha256":digest,"instances":len(parts),"matched":len(match),"pair_counts":count,"baseline_grouping":m.grouping_truth(baseline,truth),"scores":scores,"variant_geometry_preserved":True,"override_edit_isolated":True,"shared_default_edit_isolated":True}
    write(out/"report.json",r);print(json.dumps({"factors":r["factors"],"matched":r["matched"],"pairs":count,"baseline_fp":r["baseline_grouping"]["fp_pairs"],"baseline_fn":r["baseline_grouping"]["fn_pairs"],"held_iou":{k:x["held"]["mean_iou"] for k,x in scores.items()}},sort_keys=True),flush=True);return r
def main():
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=(34321,61937),required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(m.__file__).read_bytes())=="fa39c5087f5b8e4aaab7bddd5c07d06afc612d4c";o.control();assert not set(OBS)&set(HELD)
    assert relation(np.zeros(3),np.zeros(3),.0005,.0005)[0]=="equivalent_within_tolerance"
    assert relation(np.zeros(3),np.ones(3)*.02,.001,.001)[0]=="distinct"
    assert relation(np.zeros(3),np.ones(3)*.006,.002,.002)[0]=="unknown"
    design=list(itertools.product(*FACTORS.values()));order=np.random.default_rng(a.seed+7).permutation(len(design));results=[]
    write(a.out/"design.json",{"design":"full factorial randomized order, seed block; same latent geometry per shape level within block, matched algorithms","factors":FACTORS,"seed":a.seed,"order":[list(design[i]) for i in order],"equivalence_tolerance_log_radius":TOL,"predeclared_endpoints":["pair false equivalence","pair false distinction","unknown","center recovery","held silhouette/depth","recipe bytes","edit isolation"],"scope":"empirical split sensitivity, not confidence interval; no population inference"})
    for i in order:
        d,q,n=design[i];results.append(run(a.out/("cell-%02d"%i),a.seed,d,q,n))
    summary={"seed":a.seed,"cells":len(results),"source_sha256":sha(Path(__file__).read_bytes()),"pair_counts":{k:sum(r["pair_counts"][k] for r in results) for k in results[0]["pair_counts"]},"baseline_false_pairs":sum(r["baseline_grouping"]["fp_pairs"] for r in results),"baseline_missed_pairs":sum(r["baseline_grouping"]["fn_pairs"] for r in results),"all_edits_pass":all(r["override_edit_isolated"] and r["shared_default_edit_isolated"] for r in results),"cells_summary":[{"factors":r["factors"],"pair_counts":r["pair_counts"],"baseline_fp":r["baseline_grouping"]["fp_pairs"],"baseline_fn":r["baseline_grouping"]["fn_pairs"],"matched":r["matched"],"held_iou":{k:v["held"]["mean_iou"] for k,v in r["scores"].items()}} for r in results]}
    write(a.out/"report.json",summary);print(json.dumps(summary,sort_keys=True),flush=True)
if __name__=="__main__":main()
