#!/usr/bin/env python3
"""Fresh views/pose, bounded heterogeneous reconstruction; diagnostic only."""
import argparse, collections, hashlib, json, math, sys, time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-indexed-poles-v1"))
import repair as p
s=p.s;o=p.o
OBS=[(23,9),(113,-13),(203,9),(293,-13),(71,51),(251,-47)]
HELD=[(47,-26),(156,24),(221,-33),(337,37)]
BUDGETS=(128,256,512)
MAX_NODES=127
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,x):path.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def encode(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def loft(q,R):
    # All station parameters derived from observed points in a local PCA frame.
    R=R[:,[1,0,2]].copy()
    if np.linalg.det(R)<0:R[:,2]*=-1
    origin=q.mean(0);local=(q-origin)@R
    lo,hi=np.quantile(local[:,1],[.015,.985]);span=hi-lo
    transverse=np.quantile(local[:,[0,2]],[.05,.95],axis=0)
    if span<.035 or span<1.4*max(transverse[1]-transverse[0]):return None
    st=[]
    for y in np.linspace(lo,hi,3):
        d=np.abs(local[:,1]-y);w=local[d<=.30*span]
        if len(w)<12:w=local[np.argsort(d)[:min(24,len(local))]]
        a,b=np.quantile(w[:,[0,2]],[.025,.975],axis=0);c=(a+b)/2;r=np.maximum((b-a)/2,.008)
        st.append([float(y),*c.tolist(),*r.tolist()])
    return {"kind":"loft","basis":R.tolist(),"origin":origin.tolist(),"stations":st}
def mesh(part):
    if part["kind"]!="loft":return p.indexed_part(part)
    st=np.asarray(part["stations"],float);R=np.asarray(part["basis"],float);origin=np.asarray(part["origin"],float)
    assert st.shape==(3,5) and np.isfinite(st).all() and (np.diff(st[:,0])>0).all() and (st[:,3:]>0).all()
    assert np.allclose(R.T@R,np.eye(3),atol=1e-6) and np.linalg.det(R)>.999
    ys=np.linspace(st[0,0],st[-1,0],9);theta=np.arange(16)*2*np.pi/16
    v=[];f=[];n=16
    for y in ys:
        x,z,rx,rz=[np.interp(y,st[:,0],st[:,j]) for j in range(1,5)]
        v.extend(np.column_stack((x+rx*np.cos(theta),np.full(n,y),z+rz*np.sin(theta))).tolist())
    bot=len(v);v.append([st[0,1],st[0,0],st[0,2]]);top=len(v);v.append([st[-1,1],st[-1,0],st[-1,2]])
    for i in range(len(ys)-1):
        for j in range(n):
            a=i*n+j;b=i*n+(j+1)%n;c=a+n;d=b+n
            f.extend(((a,c,b),(b,c,d)))
    for j in range(n):
        k=(j+1)%n;off=(len(ys)-1)*n
        f.extend(((bot,j,k),(top,off+k,off+j)))
    return (np.asarray(v)@R.T+origin).astype("<f4").astype(float),np.asarray(f,np.int64)
def cost(part):return 27 if part["kind"]=="loft" else 16
def compile_parts(parts):
    vv,ff=zip(*(mesh(x) for x in parts));return p.combine(vv,ff)
def pool(nodes,hybrid):
    parts=[];fallback=0
    for q in nodes:
        R=s.pca(q)
        variants=[s.fit_local(q,np.eye(3),2.,.95),s.fit_local(q,R,2.,.95),s.fit_local(q,R,4.,.95)]
        alt=loft(q,R) if hybrid else None
        if alt is None:
            alt=s.fit_local(q,R,2.,1.15)
            if hybrid:fallback+=1
        parts.extend(variants+[alt])
    assert len(parts)==4*len(nodes)
    return parts,fallback
def search(obs,nodes,hybrid):
    start=time.monotonic();parts,fallback=pool(nodes,hybrid)
    t=s.targets(obs);fg=int(np.isfinite(t).sum());cache=[]
    for part in parts:
        v,f=mesh(part);d=s.render_depth(v,f,obs);ix=np.flatnonzero(np.isfinite(d)).astype(np.int32);cache.append((ix,d[ix]))
    cur=np.full_like(t,np.inf);chosen=[];remaining=set(range(len(parts)));spent=0;calls=0;snap={};trace=[]
    for budget in BUDGETS:
        while len(chosen)<32 and remaining:
            eligible=[i for i in remaining if spent+cost(parts[i])<=budget]
            if not eligible:break
            ranked=[(s.gain(cur,t,*cache[i])/cost(parts[i]),-i) for i in eligible];calls+=len(eligible)
            g,i=max(ranked);i=-i
            if g<=1e-10:break
            before=s.total_loss(cur,t);s.combine(cur,cache[i]);after=s.total_loss(cur,t)
            assert after<=before+1e-6
            chosen.append(i);remaining.remove(i);spent+=cost(parts[i])
            trace.append({"parts":len(chosen),"scalar_fields":spent,"loss":float(after/fg)})
        snap[budget]=[parts[i] for i in chosen]
        assert snap[budget] and sum(map(cost,snap[budget]))<=budget
    return snap,{"proposal_count":len(parts),"loft_proposals":sum(x["kind"]=="loft" for x in parts),"loft_fallbacks":fallback,"candidate_evaluations":calls,"search_trace":trace,"seconds":time.monotonic()-start}
def metric(views,v,f):
    rr=[o.render(v,f,x["camera"]) for x in views]
    rows=[o.compare(a,b) for a,b in zip(views,rr)]
    dep=[r["overlap_depth_mae_normalized_units"] for r in rows if r["overlap_depth_mae_normalized_units"] is not None]
    loss=s.total_loss(s.render_depth(v,f,views),s.targets(views))/max(1,sum(int(x["mask"].sum()) for x in views))
    return {"mean_iou":float(np.mean([x["silhouette_iou"] for x in rows])),"mean_overlap_depth_mae":float(np.mean(dep)) if dep else None,"objective":float(loss),"views":rows},rr
def review(path,held,products):
    names=["Reference",*products];img=Image.new("RGB",(o.N*len(names),o.N*len(held)+28),"white");d=ImageDraw.Draw(img)
    for i,name in enumerate(names):
        d.text((i*o.N+3,7),name,fill="black")
        for j,x in enumerate(held if i==0 else products[name]):img.paste(Image.fromarray(x["rgb"]),(i*o.N,28+j*o.N))
    img.save(path)
def controls():
    o.control()
    part={"kind":"loft","stations":[[-.3,0.,0.,.1,.08],[0.,.02,0.,.13,.09],[.3,.07,0.,.08,.06]],"basis":np.eye(3).tolist(),"origin":[0.,0.,0.]}
    v,f=mesh(part);assert p.valid(p.audit(v,f))
    q=json.loads(json.dumps(part));q["stations"][1][0]=-.5
    try:mesh(q)
    except AssertionError:pass
    else:raise AssertionError("invalid stations")
    assert not set(OBS)&set(HELD)
def main():
    a=argparse.ArgumentParser();a.add_argument("--kind",choices=("museum","character"),required=True);a.add_argument("--input",type=Path,required=True);a.add_argument("--sha256");a.add_argument("--out",type=Path,required=True);a=a.parse_args()
    start=time.monotonic();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(p.__file__).read_bytes())=="f42bf76eda66baf220c072cb0952198b95547334"
    assert p.blob(Path(s.__file__).read_bytes())=="d56be266e0064e66df6d4245765ea181046f781c"
    assert p.blob(Path(o.__file__).read_bytes())=="4d3831a79ab06a5468d948dacefcfb00e4dbdd4a"
    controls();v,f,identity=o.source(a)
    if a.kind=="character":
        x=json.loads(a.input.read_text());assert x["prior_clip"]!=x["clip"] and x["max_prior_pose_vertex_delta"]>1e-4
        identity.update({k:x[k] for k in ("prior_clip","prior_seconds","max_prior_pose_vertex_delta")})
    obs=[o.render(v,f,o.camera(*q)) for q in OBS];assert all(x["mask"].sum()>100 for x in obs)
    for i,x in enumerate(obs):o.save_obs(a.out,"observed-"+str(i),x)
    pts=np.concatenate([o.lift(x) for x in obs]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),24000),dtype=int)]
    nodes,_=s.hierarchy(pts);nodes=nodes[:MAX_NODES];assert len(nodes)==MAX_NODES
    rows={};products={};stats={}
    for arm,hybrid in (("ellipsoid",False),("hybrid",True)):
        snaps,stats[arm]=search(obs,nodes,hybrid)
        for budget,parts in snaps.items():
            tag=arm+"-"+str(budget);recipe={"schema":"oneirifact.public-rdte.heterogeneous-parts/v1","parts":parts,"unknown_hidden_geometry":True,"not_native_graph":True,"surface_union":"overlapping exterior proxy components, not Boolean solid"}
            rb=encode(recipe);pv,pf=compile_parts(parts);b=p.glb(pv,pf)
            cv,cf=compile_parts(json.loads(rb)["parts"]);assert p.glb(cv,cf)==b
            for part in parts:
                q,g=mesh(part);assert p.valid(p.audit(q,g))
            m,_=metric(obs,pv,pf)
            rows[tag]={"recipe_sha256":sha(rb),"recipe_bytes":len(rb),"glb_sha256":sha(b),"glb_bytes":len(b),"scalar_fields":sum(map(cost,parts)),"parts":len(parts),"lofts":sum(x["kind"]=="loft" for x in parts),"triangles":len(pf),"observed":m}
            (a.out/(tag+"-recipe.json")).write_bytes(rb);(a.out/(tag+"-candidate.glb")).write_bytes(b);products[tag]=(pv,pf,recipe)
    assert stats["ellipsoid"]["proposal_count"]==stats["hybrid"]["proposal_count"]==508
    # Fixed complexity budgets and proposal families, no held-view selection.
    write(a.out/"frozen-candidates.json",{"observed_cameras":OBS,"held_cameras":HELD,"rows":rows})
    frozen=sha((a.out/"frozen-candidates.json").read_bytes())
    held=[o.render(v,f,o.camera(*q)) for q in HELD]
    for i,x in enumerate(held):o.save_obs(a.out,"held-"+str(i),x)
    panels={};scores={}
    for tag,(pv,pf,recipe) in products.items():
        m,rr=metric(held,pv,pf);scores[tag]={"held":m,**rows[tag]}
        if tag.endswith("-512"):panels[tag]=rr
    review(a.out/"review.png",held,panels)
    rec=json.loads(json.dumps(products["hybrid-512"][2]));part=rec["parts"][0]
    if part["kind"]=="loft":part["stations"][1][3]*=1.1
    else:part["radii"][0]*=1.1
    ev,ef=compile_parts(rec["parts"]);eb=p.glb(ev,ef);assert sha(eb)!=rows["hybrid-512"]["glb_sha256"]
    write(a.out/"edited-recipe.json",rec);(a.out/"edited-example.glb").write_bytes(eb)
    summary={tag:{k:r[k] for k in ("scalar_fields","parts","lofts","recipe_bytes","triangles")}|{"held_iou":r["held"]["mean_iou"],"held_depth_mae":r["held"]["mean_overlap_depth_mae"],"observed_loss":r["observed"]["objective"]} for tag,r in scores.items()}
    report={"scope":"Actual existing source mesh with new controlled camera views and new authored pose for characters; known normalization, not captured media, not new subjects or anatomy/rig recovery. Components individually topology-checked, overlap not solved.","identity":identity,"freeze_sha256":frozen,"solver_stats":stats,"scores":scores,"summary":summary,"seconds":time.monotonic()-start,"source_sha256":sha(Path(__file__).read_bytes())}
    write(a.out/"report.json",report);print(json.dumps({"identity":identity,"summary":summary,"solver_stats":{k:{j:v for j,v in x.items() if j!="search_trace"} for k,x in stats.items()},"source_sha256":report["source_sha256"]},sort_keys=True),flush=True)
if __name__=="__main__":main()
