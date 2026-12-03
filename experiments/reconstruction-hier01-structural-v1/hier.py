#!/usr/bin/env python3
"""DOE-HIER-01: shape hypotheses, approximation hierarchy, and separate authored identity."""
import argparse,hashlib,importlib.util,itertools,json,sys,time
from pathlib import Path
import numpy as np
from PIL import Image
spec=importlib.util.spec_from_file_location("cd02",Path(__file__).resolve().parents[1]/"reconstruction-cd02-heterogeneous-v1/experiment.py")
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
m=c.m;p=c.p;s=c.s;o=c.o
OBS=[(24,16),(83,-14),(147,23),(207,-18),(267,34),(324,-30)]
HELD=[(48,-33),(126,31),(230,-25),(343,38)]
FAMILIES=("tapered_bend","s_profile","compound")
FACTORS={"family":list(FAMILIES),"missing":["none","shifted_stripe"],"field_cap":[96,192]}
PENALTY=.0004
SEEDS=(51803,76241)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def encode(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def fields(part):return 12+5*len(part["stations"]) if part["kind"]=="loft" else 16
def oracle(seed,family):
    rng=np.random.default_rng(seed+107*FAMILIES.index(family));Q=m.rot(rng);off=rng.uniform(-.035,.035,3)
    r=rng.uniform(.90,1.10,3);t=np.linspace(-1,1,29)
    def profile(kind,origin,R,scale):
        if kind=="tapered_bend":
            x=.16*r[0]*(t*t-.35);z=.06*r[1]*t;rx=.115*r[1]*(1+.42*t);rz=.09*r[2]*(1+.18*t)
        else:
            x=.19*r[0]*np.sin(2.2*t);z=.045*r[1]*np.cos(2.8*t);rx=.105*r[1]*(1+.24*np.cos(2*np.pi*t));rz=.082*r[2]*(1+.18*np.sin(2.1*t))
        st=np.column_stack((.44*r[2]*t,x,z,rx,rz))*scale
        return {"kind":"loft","basis":R.tolist(),"origin":np.asarray(origin).tolist(),"stations":st.tolist()}
    if family!="compound":parts=[profile(family,off,Q,1.)]
    else:
        parts=[profile("tapered_bend",np.array([-.27,0.,0.])@Q.T+off,Q,.58),
               profile("s_profile",np.array([.27,.05,.04])@Q.T+off,Q@m.rot(rng),.58),
               s.primitive(np.array([0.,-.25,-.06])@Q.T+off,[.13,.10,.08],Q,4.)]
    vv=[];ff=[]
    for q in parts:
        if q["kind"]=="loft":v,f=c.loft_mesh(q,32,1)
        else:
            old=(p.LAT,p.LON);p.LAT,p.LON=24,32
            try:v,f=p.indexed_part(q)
            finally:p.LAT,p.LON=old
        assert p.valid(p.audit(v,f));vv.append(v);ff.append(f)
    v,f=p.combine(vv,ff)
    return v,f,{"parts":parts,"authored_component_ids":[f"source-{i}" for i in range(len(parts))]}
def observations(v,f,missing):
    rows=[]
    for i,ang in enumerate(OBS):
        a=o.render(v,f,o.camera(*ang));known=np.ones_like(a["mask"],bool)
        if missing=="shifted_stripe":
            k=(51,87,69,101,43,91)[i]
            if i%2:known[k-12:k+12,:]=False
            else:known[:,k-12:k+12]=False
        a["known"]=known;a["mask"]&=known;a["depth"]=np.where(a["mask"],a["depth"],0)
        a["rgb"]=a["rgb"].copy();a["rgb"][~known]=[180,180,180];rows.append(a)
    return rows
def profile_fit(points,n,axis):
    # Local frame and cross-section bounds estimated solely from lifted visible points.
    P=s.pca(points);cols=[i for i in range(3) if i!=axis];R=P[:,[cols[0],axis,cols[1]]].copy()
    if np.linalg.det(R)<0:R[:,2]*=-1
    origin=points.mean(0);local=(points-origin)@R;lo,hi=np.quantile(local[:,1],[.002,.998]);span=hi-lo
    if span<.04:return None
    ys=np.linspace(lo,hi,n);h=span/(n-1);st=[]
    for y in ys:
        d=np.abs(local[:,1]-y);q=local[d<=.55*h]
        if len(q)<20:q=local[np.argsort(d)[:min(40,len(local))]]
        a,b=np.quantile(q[:,[0,2]],[.015,.985],axis=0);center=(a+b)/2;r=np.maximum((b-a)/2,.009)
        st.append([float(y),*center.tolist(),*r.tolist()])
    part={"kind":"loft","basis":R.tolist(),"origin":origin.tolist(),"stations":st}
    try:v,f=c.mesh(part)
    except (ValueError,AssertionError):return None
    return part if p.valid(p.audit(v,f)) else None
def geometry_recipe(parts):
    return {"schema":"oneirifact.public-rdte.hierarchical-approximation/v1","root":{"id":"surface-hypothesis","relation":"geometry_approximation_only","children":[f"approx-{i}" for i in range(len(parts))]},"geometry_nodes":[{"id":f"approx-{i}","primitive":q} for i,q in enumerate(parts)],"authored_structure":{"status":"UNKNOWN","count":None,"reason":"observed exterior does not identify authoring or independent motion"},"unknown_hidden_geometry":True,"not_native_graph":True}
def compile_recipe(rec):
    assert rec["schema"]=="oneirifact.public-rdte.hierarchical-approximation/v1"
    nodes=rec["geometry_nodes"];assert nodes and len(nodes)<=8
    assert [q["id"] for q in nodes]==rec["root"]["children"] and len({q["id"] for q in nodes})==len(nodes)
    assert rec["root"]["relation"]=="geometry_approximation_only" and rec["authored_structure"]["status"]=="UNKNOWN" and rec["authored_structure"]["count"] is None
    return c.compile_parts([q["primitive"] for q in nodes])
def structural_metadata(manifest,source_digest,source_ids):
    # Controlled evidence witness only; digest binds bytes, does not authenticate an author.
    if manifest is None:return {"status":"UNKNOWN","count":None}
    if set(manifest)!={"source_mesh_sha256","declared_groups"} or manifest["source_mesh_sha256"]!=source_digest:return {"status":"REJECTED","count":None}
    g=manifest["declared_groups"]
    if not isinstance(g,list) or not g or any(not isinstance(x,list) or not x or any(not isinstance(i,str) for i in x) for x in g):return {"status":"REJECTED","count":None}
    ids=[i for x in g for i in x]
    if len(ids)!=len(set(ids)) or set(ids)!=set(source_ids):return {"status":"REJECTED","count":None}
    return {"status":"DECLARED_NOT_INFERRED","count":len(g)}
def metadata_control(source_digest,ids):
    a={"source_mesh_sha256":source_digest,"declared_groups":[ids]}
    b={"source_mesh_sha256":source_digest,"declared_groups":[[i] for i in ids]}
    x=structural_metadata(a,source_digest,ids);y=structural_metadata(b,source_digest,ids)
    assert x["count"]==1 and y["count"]==len(ids) and structural_metadata(None,source_digest,ids)["count"] is None
    for bad in ({"source_mesh_sha256":"0"*64,"declared_groups":[ids]},
                {"source_mesh_sha256":source_digest,"declared_groups":[ids+ids]},
                {"source_mesh_sha256":source_digest,"declared_groups":[["unbound"]]}):
        assert structural_metadata(bad,source_digest,ids)["status"]=="REJECTED"
    return {"same_mesh_sha256":source_digest,"grouped":a,"separate":b,"grouped_result":x,"separate_result":y,"no_metadata":"UNKNOWN","different_authored_group_counts_same_mesh":len(ids)>1,"negative_controls":3}
def search(obs,seed):
    baseline,meshes,_,_,stats=c.search(obs,seed)
    known=np.concatenate([a["known"].ravel() for a in obs]);t=s.targets(obs)[known];fg=int(np.isfinite(t).sum())
    records={};products={};extra={"profile_fits":0,"profile_renders":0,"extra_loss_evaluations":0}
    def add(tag,parts,score=None):
        if not parts or len(parts)>8:return
        rec=geometry_recipe(parts);v,f=compile_recipe(rec);b=p.glb(v,f);rb=encode(rec)
        vv,ff=compile_recipe(json.loads(rb));assert p.glb(vv,ff)==b
        if score is None:
            extra["profile_renders"]+=len(obs);extra["extra_loss_evaluations"]+=1
            score=float(s.total_loss(s.render_depth(v,f,obs)[known],t)/fg)
        n=sum(fields(q) for q in parts)
        records[tag]={"fields":n,"parts":len(parts),"lofts":sum(q["kind"]=="loft" for q in parts),"observed_loss":score,"penalized":score+PENALTY*n,"recipe_sha256":sha(rb),"glb_sha256":sha(b),"recipe_bytes":len(rb)}
        products[tag]=(rec,v,f,rb,b)
    for tag,r in baseline.items():add("base-"+tag,meshes[tag][0]["parts"],r["observed_loss"])
    if fg>=80:
        pts=np.concatenate([o.lift(x) for x in obs]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),12000),dtype=int)]
        for n in (3,5,9):
            for axis in (0,1,2):
                extra["profile_fits"]+=1;q=profile_fit(pts,n,axis)
                if q is not None:add(f"profile-global-{n}-{axis}",[q])
        try:groups,_=m.clusters(obs)
        except (ValueError,AssertionError):groups=[]
        if 2<=len(groups)<=6:
            for n in (3,5,9):
                parts=[]
                for g in groups:
                    extra["profile_fits"]+=1;q=profile_fit(g,n,0)
                    if q is None:break
                    parts.append(q)
                if len(parts)==len(groups):add(f"profile-clusters-{n}",parts)
    return records,products,stats,extra
def run_pair(out,seed,family,missing):
    out.mkdir();start=time.monotonic();v,f,truth=oracle(seed,family);ref=p.glb(v,f);obs=observations(v,f,missing)
    for i,a in enumerate(obs):
        o.save_obs(out,"observed-"+str(i),a);Image.fromarray(a["known"].astype(np.uint8)*255).save(out/f"observed-{i}-known.png")
    records,products,counts,extra=search(obs,seed)
    for tag,(_,_,_,rb,_) in products.items():(out/(tag+"-recipe.json")).write_bytes(rb)
    choices={}
    for budget in FACTORS["field_cap"]:
        choices[str(budget)]={}
        for arm in ("baseline","hierarchy"):
            tags=[k for k,r in records.items() if r["fields"]<=budget and (arm=="hierarchy" or k.startswith("base-"))]
            if tags:choices[str(budget)][arm]=min(tags,key=lambda k:(records[k]["penalized"],records[k]["fields"],k))
    frozen={"family":family,"missing":missing,"records":records,"choices":choices,"counts":counts,"additional_profile_work":extra,"observed_cameras":OBS,"held_cameras":HELD,"authored_structure":"UNKNOWN","field_penalty":PENALTY}
    write(out/"frozen.json",frozen);digest=sha((out/"frozen.json").read_bytes())
    # Freeze all geometry hypotheses and choices before source metadata or held views.
    held=m.render(v,f,HELD);(out/"reference.glb").write_bytes(ref);write(out/"reference-oracle.json",truth)
    metadata=metadata_control(sha(ref),truth["authored_component_ids"]);write(out/"structure-evidence-control.json",metadata)
    rows=[]
    for budget,arms in choices.items():
        scores={};panels={}
        for arm,tag in arms.items():
            rec,q,g,rb,b=products[tag];metric,rr=m.metric(held,q,g)
            scores[arm]={"tag":tag,**records[tag],"held_iou":metric["mean_iou"],"held_depth_mae":metric["mean_depth_mae"],"authored_count":None}
            panels[arm]=rr
            (out/f"{budget}-{arm}-selected.glb").write_bytes(b)
        m.review(out,held,panels);(out/"review.png").rename(out/f"review-{budget}.png")
        rows.append({"factors":{"family":family,"missing":missing,"field_cap":int(budget)},"scores":scores})
    report={"family":family,"missing":missing,"seed":seed,"reference_sha256":sha(ref),"freeze_sha256":digest,"rows":rows,"counts":counts,"additional_profile_work":extra,"metadata_controls":metadata,"seconds":time.monotonic()-start}
    write(out/"report.json",report);print(json.dumps({"family":family,"missing":missing,"rows":[{"factors":r["factors"],"scores":{k:{j:z[j] for j in ("tag","fields","parts","lofts","held_iou","held_depth_mae","observed_loss")} for k,z in r["scores"].items()}} for r in rows]},sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=SEEDS,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(c.__file__).read_bytes())=="10b00ea1b8ac7e581e867963c5d1389555c92f09";o.control();assert not set(OBS)&set(HELD)
    design=list(itertools.product(FAMILIES,FACTORS["missing"]));order=np.random.default_rng(a.seed+7).permutation(len(design))
    write(a.out/"design.json",{"design":"3x2 whole plots; nested paired 96/192 field budgets from same frozen proposals; randomized whole-plot order within seed block","factors":FACTORS,"seed":a.seed,"order":[list(design[i]) for i in order],"primary":"held silhouette IoU and depth; geometry field complexity; authored structure unknown absent explicit evidence","scope":"synthetic profile/mixed families, extra proposals not matched compute, no population claim"})
    reports=[run_pair(a.out/f"cell-{i:02d}",a.seed,*design[i]) for i in order]
    assert len({r["reference_sha256"] for r in reports})==3
    rows=[row for r in reports for row in r["rows"]]
    report={"seed":a.seed,"source_sha256":sha(Path(__file__).read_bytes()),"cells":len(rows),"rows":rows,"reference_hashes":sorted({r["reference_sha256"] for r in reports}),"candidate_recipes":sum(len(json.loads((a.out/f"cell-{i:02d}/frozen.json").read_text())["records"]) for i in order),"structural_witnesses":sum(r["metadata_controls"]["different_authored_group_counts_same_mesh"] for r in reports),"scope":"No automatic authored part count inferred; reference grouping control is explicit source metadata, not visual recovery."}
    write(a.out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="rows"},sort_keys=True),flush=True)
if __name__=="__main__":main()
