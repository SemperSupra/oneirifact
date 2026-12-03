#!/usr/bin/env python3
"""Blocked factorial screening: visible-point decomposition, baseline versus bounded split search."""
import argparse,hashlib,itertools,json,sys,time
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-repeated-motif-v1"))
import motif as m
p=m.p;s=m.s;o=m.o
OBS=[(7,12),(53,-19),(99,23),(145,-9),(191,12),(237,-22),(283,41),(329,-37)]
HELD=[(39,29),(126,-33),(216,34),(309,-28)]
FACTORS={"spacing":[.42,.285,.21],"layout":["line","branch"],"views":[4,8]}
PENALTY=.008;AMBIGUITY=.01
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def oracle(spacing,layout,seed):
    rng=np.random.default_rng(seed);R=m.rot(rng);off=rng.uniform(-.02,.02,3)
    r=np.array([.15,.112,.081])*rng.uniform(.96,1.04)
    locs=[[-1.5,0,0],[-.5,0,0],[.5,0,0],[1.5,0,0]] if layout=="line" else [[-1,0,0],[0,0,0],[1,0,0],[0,1,0]]
    parts=[]
    for i,c in enumerate(locs):
        radius=r*np.exp(np.array([.025,-.03,.04])*(i%2))
        parts.append(s.primitive(np.asarray(c)*spacing@R.T+off,radius,R.copy(),2.))
    old=(p.LAT,p.LON);p.LAT,p.LON=24,32
    try:v,f=p.combine(*zip(*(p.indexed_part(q) for q in parts)))
    finally:p.LAT,p.LON=old
    return v,f,{"parts":parts,"template_labels":[0,1,0,1]}
def kmeans(points,k,seed):
    # Farthest point seeding with two deterministic starts, no oracle component count.
    rng=np.random.default_rng(seed);c=[points[rng.integers(len(points))]]
    while len(c)<k:
        d=np.min(np.sum((points[:,None,:]-np.asarray(c)[None,:,:])**2,axis=2),axis=1)
        c.append(points[int(np.argmax(d))])
    c=np.asarray(c)
    for _ in range(25):
        d=np.sum((points[:,None,:]-c[None,:,:])**2,axis=2);idx=np.argmin(d,axis=1)
        groups=[points[idx==i] for i in range(k)]
        if min(map(len,groups))<80:return None
        new=np.asarray([q.mean(0) for q in groups])
        if np.max(np.abs(new-c))<1e-5:break
        c=new
    return groups
def fit_groups(groups):
    if groups is None or not 1<=len(groups)<=8:return None
    try:
        parts=[m.fit(g)[0] for g in groups]
        rec=m.recipe(parts,[[i] for i in range(len(parts))]);v,f=m.compile_recipe(rec)
        return rec,v,f
    except (ValueError,AssertionError,np.linalg.LinAlgError):return None
def centers(rec,truth):
    c=np.asarray([q["center"] for q in rec["instances"]]);t=np.asarray([q["center"] for q in truth["parts"]]);d=np.linalg.norm(c[:,None,:]-t[None,:,:],axis=2);ii,jj=linear_sum_assignment(d);pairs=[float(d[i,j]) for i,j in zip(ii,jj) if d[i,j]<.10]
    return {"recovered":len(c),"reference":len(t),"matched":len(pairs),"missed":len(t)-len(pairs),"spurious":len(c)-len(pairs),"mean_center_error":float(np.mean(pairs)) if pairs else None}
def run(out,seed,spacing,layout,n):
    out.mkdir();start=time.monotonic();v,f,truth=oracle(spacing,layout,seed);ref=p.glb(v,f);angles=OBS if n==8 else OBS[::2];obs=m.render(v,f,angles)
    pts=np.concatenate([o.lift(x) for x in obs]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),12000),dtype=int)]
    candidates={};records={}
    def add(tag,groups):
        result=fit_groups(groups)
        if result is None:return
        rec,q,t=result;loss,_=m.metric(obs,q,t);rb=m.encode(rec);b=p.glb(q,t);q2,t2=m.compile_recipe(json.loads(rb));assert p.glb(q2,t2)==b
        candidates[tag]=(rec,q,t);records[tag]={"parts":len(rec["instances"]),"observed":loss,"penalized":loss["objective"]+PENALTY*len(rec["instances"]),"recipe_sha256":sha(rb),"glb_sha256":sha(b),"recipe_bytes":len(rb)}
        (out/(tag+"-recipe.json")).write_bytes(rb);(out/(tag+"-candidate.glb")).write_bytes(b)
    try:groups,seg=m.clusters(obs)
    except (AssertionError,ValueError):groups=[];seg={"failure":"occupancy clustering"}
    if groups:add("baseline",groups)
    for k in range(1,9):
        for j in range(2 if k>1 else 1):
            add("split-%d-%d"%(k,j),kmeans(pts,k,seed+101*k+j))
    if not candidates:
        raise RuntimeError("no diagnostic proposal")
    selected=min(records,key=lambda k:(records[k]["penalized"],records[k]["parts"],k))
    by_count={}
    for tag,r in records.items():by_count[r["parts"]]=min(by_count.get(r["parts"],float("inf")),r["penalized"])
    near=[k for k,x in by_count.items() if x<=records[selected]["penalized"]+AMBIGUITY]
    decision="UNKNOWN_COMPONENT_COUNT" if len(near)>1 or records[selected]["observed"]["objective"]>.10 else "PROVISIONAL_ONLY"
    frozen={"factors":{"spacing":spacing,"layout":layout,"views":n},"observed_cameras":angles,"held_cameras":HELD,"segmentation":seg,"proposal_budget":16,"records":records,"selected":selected,"decision":decision,"near_optimal_counts":near,"unknown_hidden_geometry":True}
    write(out/"frozen.json",frozen);digest=sha((out/"frozen.json").read_bytes())
    # Truth and held camera observations are first used after freeze.
    held=m.render(v,f,HELD);(out/"reference.glb").write_bytes(ref);write(out/"reference-oracle.json",truth)
    scores={};panels={}
    for tag in dict.fromkeys(["baseline",selected]):
        if tag not in candidates:continue
        rec,q,t=candidates[tag];metric,rr=m.metric(held,q,t);match=centers(rec,truth)
        scores["baseline" if tag=="baseline" else "selected"]={"tag":tag,"held":metric,"centers":match,"observed":records[tag]["observed"],"correct_count_and_match":match["recovered"]==match["reference"]==match["matched"]};panels[tag]=rr
    if selected=="baseline":scores["selected"]=dict(scores["baseline"])
    m.review(out,held,panels)
    r={"factors":frozen["factors"],"seed":seed,"reference_sha256":sha(ref),"freeze_sha256":digest,"decision":decision,"near_optimal_counts":near,"proposal_count":len(records),"scores":scores,"seconds":time.monotonic()-start}
    write(out/"report.json",r);print(json.dumps({"factors":r["factors"],"selected":selected,"decision":decision,"proposals":len(records),"scores":{k:{"iou":x["held"]["mean_iou"],"centers":x["centers"],"correct":x["correct_count_and_match"],"observed":x["observed"]["objective"]} for k,x in scores.items()}},sort_keys=True),flush=True);return r
def main():
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=(21731,46093),required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(m.__file__).read_bytes())=="fa39c5087f5b8e4aaab7bddd5c07d06afc612d4c";o.control();assert not set(OBS)&set(HELD)
    design=list(itertools.product(*FACTORS.values()));order=np.random.default_rng(a.seed+7).permutation(len(design));results=[]
    write(a.out/"design.json",{"design":"full factorial randomized order, seed block, same latent pose per block and matched algorithm comparisons","factors":FACTORS,"seed":a.seed,"order":[list(design[i]) for i in order],"complexity_penalty":PENALTY,"ambiguity_band":AMBIGUITY,"predeclared_endpoints":["correct instance count and matched centers","held silhouette/depth","observed loss","proposal count","uncertainty"],"scope":"analytic ellipsoid assemblies; no generalization or calibrated risk claim"})
    for i in order:
        d,l,n=design[i];results.append(run(a.out/("cell-%02d"%i),a.seed,d,l,n))
    summary={"seed":a.seed,"cells":len(results),"source_sha256":sha(Path(__file__).read_bytes()),"baseline_correct":sum(r["scores"].get("baseline",{}).get("correct_count_and_match",False) for r in results),"selected_correct":sum(r["scores"]["selected"]["correct_count_and_match"] for r in results),"provisional":sum(r["decision"]=="PROVISIONAL_ONLY" for r in results),"provisional_wrong":sum(r["decision"]=="PROVISIONAL_ONLY" and not r["scores"]["selected"]["correct_count_and_match"] for r in results),"cells_summary":[{"factors":r["factors"],"decision":r["decision"],"proposals":r["proposal_count"],"scores":{k:{"iou":x["held"]["mean_iou"],"centers":x["centers"],"correct":x["correct_count_and_match"],"observed":x["observed"]["objective"]} for k,x in r["scores"].items()}} for r in results]}
    write(a.out/"report.json",summary);print(json.dumps(summary,sort_keys=True),flush=True)
if __name__=="__main__":main()
