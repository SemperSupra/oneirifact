#!/usr/bin/env python3
"""Fresh synthetic direct point-cloud centerline proposals, independent of fixed-frame fits."""
import argparse,hashlib,importlib.util,itertools,json,time
from pathlib import Path
import numpy as np
from PIL import Image
SEEDS=(10739,86263)
OBS=[(19,24),(79,-28),(139,11),(199,-33),(259,29),(319,-14)]
HELD=[(47,-36),(122,42),(224,35),(347,-22)]
FAMILIES=("arc","curved_s","variable_helix")
MISSING=("none","shifted_stripe")
CAPS=(96,192)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def direct(points,n,axis_index,blend):
    # A proposal from raw observed points, not a converted loft. Longitudinal
    # ordering is a PCA hypothesis; local radial fits use tangent-normal frames.
    mean=points.mean(0);_,_,V=np.linalg.svd(points-mean,full_matrices=False)
    axis=V[axis_index];axis*=1 if axis[np.argmax(np.abs(axis))]>0 else -1
    normal=V[(axis_index+1)%3];t=(points-mean)@axis
    lo,hi=np.quantile(t,[.015,.985]);assert hi-lo>.1
    stations=np.linspace(lo,hi,n);w=(hi-lo)/(n-1)
    C=[]
    for z in stations:
        group=points[np.abs(t-z)<=.8*w]
        assert len(group)>=16
        q=np.quantile(group,[.08,.92],axis=0);center=(q[0]+q[1])/2
        C.append(center+axis*(z-(center-mean)@axis))
    C=np.asarray(C);rad=np.full((n,2),.06)
    for _ in range(2):
        T,N,B=S.frames(C,normal);new=C.copy()
        for i,z in enumerate(stations):
            group=points[np.abs(t-z)<=.8*w];d=group-C[i]
            rel=np.column_stack((d@N[i],d@B[i]));q=np.quantile(rel,[.05,.95],axis=0)
            mid=(q[0]+q[1])/2
            new[i]+=blend*(mid[0]*N[i]+mid[1]*B[i]);rad[i]=np.clip((q[1]-q[0])/2,.008,.18)
        C=new
    return {"kind":"sweep","centers":C.tolist(),"radii":rad.tolist(),"initial_normal":normal.tolist()}
def run(out,seed,family,missing):
    out.mkdir();start=time.monotonic();v,f,truth=S.oracle(seed,family);obs=S.observe(v,f,missing)
    for i,x in enumerate(obs):
        S.o.save_obs(out,"observed-"+str(i),x);Image.fromarray(x["known"].astype(np.uint8)*255).save(out/f"observed-{i}-known.png")
    h,c,m,p,s,o=S.h,S.c,S.m,S.p,S.s,S.o
    known=np.concatenate([x["known"].ravel() for x in obs]);t=s.targets(obs)[known];fg=int(np.isfinite(t).sum());assert fg>80
    pts=np.concatenate([o.lift(x) for x in obs]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),12000),dtype=int)]
    records,products,base_work,extra=h.search(obs,seed)
    rows={};meshes={};count={"direct_attempts":0,"direct_rejects":0,"robust_calls":0,"raster_units":0}
    def add(tag,parts,score=None):
        try:
            rec=S.recipe(parts);q,g=S.compile_recipe(rec)
            rb=h.encode(rec);glb=p.glb(q,g);q2,g2=S.compile_recipe(json.loads(rb));assert p.glb(q2,g2)==glb
        except (ValueError,AssertionError,np.linalg.LinAlgError):
            return False
        if score is None:
            count["raster_units"]+=len(obs)*len(parts)
            score=float(s.total_loss(s.render_depth(q,g,obs)[known],t)/fg)
        n=sum(S.fields(x) for x in parts)
        rows[tag]={"fields":n,"observed_loss":score,"penalized":score+h.PENALTY*n,"recipe_sha256":sha(rb),"glb_sha256":sha(glb)}
        meshes[tag]=(q,g,glb);(out/(tag+"-recipe.json")).write_bytes(rb)
        return True
    for tag,a in records.items():
        assert add(tag,[x["primitive"] for x in products[tag][0]["geometry_nodes"]],a["observed_loss"])
    for tag in sorted(records):
        if tag.startswith("profile-global-"):
            part=products[tag][0]["geometry_nodes"][0]["primitive"]
            robust,stats=S.r.refine(part,pts);count["robust_calls"]+=stats["calls"]
            if robust is not None:add("robust-"+tag,[robust])
    for n,axis,blend in itertools.product((7,11,15),(0,1),(.5,1.)):
        count["direct_attempts"]+=1
        try:
            q=direct(pts,n,axis,blend)
            if not add(f"direct-{n}-{axis}-{blend}",[q]):count["direct_rejects"]+=1
        except (AssertionError,ValueError,np.linalg.LinAlgError):count["direct_rejects"]+=1
    choices={}
    for cap in CAPS:
        choices[str(cap)]={}
        for arm in ("fixed_robust","direct_extended"):
            keys=[k for k,r in rows.items() if r["fields"]<=cap and (arm=="direct_extended" or not k.startswith("direct-"))]
            assert keys;choices[str(cap)][arm]=min(keys,key=lambda k:(rows[k]["penalized"],rows[k]["fields"],k))
    frozen={"seed":seed,"family":family,"missing":missing,"rows":rows,"choices":choices,"counts":count,"base_work":base_work,"profile_work":extra,"observed_cameras":OBS,"held_cameras":HELD}
    write(out/"freeze.json",frozen);digest=sha((out/"freeze.json").read_bytes())
    # All choices precede final camera generation and reference geometry export.
    held=m.render(v,f,HELD);(out/"reference.glb").write_bytes(p.glb(v,f));write(out/"reference-oracle.json",truth)
    scores={}
    for cap,arms in choices.items():
        scores[cap]={};panels={}
        for arm,tag in arms.items():
            q,g,glb=meshes[tag];metric,rr=m.metric(held,q,g);panels[arm]=rr
            scores[cap][arm]={"tag":tag,**rows[tag],"held_iou":metric["mean_iou"],"held_depth_mae":metric["mean_depth_mae"]}
            (out/f"{cap}-{arm}-selected.glb").write_bytes(glb)
        m.review(out,held,panels);(out/"review.png").rename(out/f"review-{cap}.png")
    return {"seed":seed,"family":family,"missing":missing,"freeze_sha256":digest,"scores":scores,"counts":count,"seconds":time.monotonic()-start}
def main():
    global S
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=SEEDS,required=True);a.add_argument("--donor",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args()
    spec=importlib.util.spec_from_file_location("sweep",a.donor.resolve()/"experiments/reconstruction-sweep01-curvilinear-v1/sweep.py")
    S=importlib.util.module_from_spec(spec);spec.loader.exec_module(S)
    old=set(S.OBS+S.HELD);assert len(set(OBS+HELD))==10 and not old.intersection(OBS+HELD);S.OBS=OBS;S.HELD=HELD
    S.controls()
    # Analytic direct centerline positive and collapsed-cloud negative.
    y=np.linspace(-.4,.4,90);theta=np.linspace(0,2*np.pi,48,endpoint=False);Y,T=np.meshgrid(y,theta,indexing="ij")
    cloud=np.column_stack((.06*np.cos(T).ravel(),Y.ravel(),.06*np.sin(T).ravel()))
    q=direct(cloud,7,0,1.);assert max(abs(np.asarray(q["centers"])[:,[0,2]]).ravel())<.015;S.compile_recipe(S.recipe([q]))
    try:direct(np.zeros((100,3)),7,0,1.)
    except (ValueError,AssertionError,np.linalg.LinAlgError):pass
    else:raise AssertionError("collapsed cloud accepted")
    a.out.mkdir(parents=True,exist_ok=False)
    cells=list(itertools.product(FAMILIES,MISSING));np.random.default_rng(a.seed).shuffle(cells)
    results=[run(a.out/f"{f}-{m}",a.seed,f,m) for f,m in cells]
    report={"scope":"Original synthetic families, new seed and views, no native or anatomical claim","seed":a.seed,"controls":"PASS","cells":results}
    write(a.out/"report.json",report);print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
