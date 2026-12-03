#!/usr/bin/env python3
"""Fresh synthetic cross-section profile/ellipsoid bakeoff, observation-only fitting."""
import argparse,hashlib,json,math,sys,time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"realistic-search-pareto-v1"))
import search as s
o=s.o
OBS=[(12,8),(102,-8),(192,8),(282,-8),(64,56),(244,-52)]
HELD=[(43,22),(128,-19),(217,33),(314,-31)]
FAMILIES=("taper","bend","double-bulge","offset-profile")
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def loft_mesh(stations,R,origin,sides=24,subdiv=4):
    st=np.asarray(stations,float);R=np.asarray(R,float);origin=np.asarray(origin,float)
    if st.ndim!=2 or st.shape[1]!=5 or len(st)<2 or len(st)>64 or not np.isfinite(st).all() or not (np.diff(st[:,0])>0).all() or not (st[:,3:]>0).all() or not np.allclose(R.T@R,np.eye(3),atol=1e-6) or np.linalg.det(R)<.999:raise ValueError("invalid loft")
    y=np.concatenate([np.linspace(st[i,0],st[i+1,0],subdiv,endpoint=False) for i in range(len(st)-1)]+[st[-1:,0]])
    v=[];f=[];theta=np.arange(sides)*2*np.pi/sides
    for t in y:
        x,z,rx,rz=[np.interp(t,st[:,0],st[:,j]) for j in range(1,5)]
        v.extend(np.column_stack((x+rx*np.cos(theta),np.full(sides,t),z+rz*np.sin(theta))).tolist())
    bot=len(v);v.append([st[0,1],st[0,0],st[0,2]]);top=len(v);v.append([st[-1,1],st[-1,0],st[-1,2]])
    for i in range(len(y)-1):
        for j in range(sides):
            a=i*sides+j;b=i*sides+(j+1)%sides;c=a+sides;d=b+sides
            f.extend(((a,c,b),(b,c,d)))
    for j in range(sides):
        k=(j+1)%sides;off=(len(y)-1)*sides
        f.extend(((bot,j,k),(top,off+k,off+j)))
    return (np.asarray(v)@R.T+origin).astype("<f4").astype(float),np.asarray(f,np.int64)
def check_mesh(v,f):
    assert np.isfinite(v).all() and f.min()>=0 and f.max()<len(v)
    n=np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]])
    assert (np.linalg.norm(n,axis=1)>1e-10).all()
    q=v-v.mean(0);assert np.einsum("ij,ij->i",q[f[:,0]],np.cross(q[f[:,1]],q[f[:,2]])).sum()>0
    import collections
    e=collections.Counter(tuple(sorted((a,b))) for i,j,k in f.tolist() for a,b in ((i,j),(j,k),(k,i)))
    assert all(n==2 for n in e.values()) and len(v)-len(e)+len(f)==2
def glb(v,f):
    w=o.rig.Writer();pi=w.add(v.astype("<f4").tobytes(),5126,"VEC3",len(v));fi=w.add(f.astype("<u4").tobytes(),5125,"SCALAR",f.size)
    doc={"asset":{"version":"2.0","generator":"Oneirifact fresh profile sweep"},"scene":0,"scenes":[{"nodes":[0]}],"nodes":[{"mesh":0}],"meshes":[{"primitives":[{"attributes":{"POSITION":pi},"indices":fi,"mode":4}]}],"_views":w.views,"_accessors":w.accessors}
    return o.rig.serialize_glb(doc,w.binary)
def oracle(family,rng):
    # Dense independently specified analytic stations; candidate never receives these or the frame.
    t=np.linspace(-1,1,49);a,b,c=rng.uniform(.85,1.15,3);phase=float(rng.uniform(-.35,.35))
    if family=="taper":
        x=.045*a*t;z=.018*np.sin(np.pi*t);rx=.19*a*(1+.48*t);rz=.14*b*(1+.25*t)
    elif family=="bend":
        x=.23*a*(t*t-.4);z=.1*b*np.sin(1.7*t+phase);rx=.155*b*(1-.18*t);rz=.13*c*(1+.1*t)
    elif family=="double-bulge":
        x=.08*a*np.sin(2*t);z=.06*b*t;rx=.17*a*(1-.35*np.cos(2*np.pi*t+phase));rz=.13*c*(1-.23*np.cos(2*np.pi*t+phase))
    else:
        x=.20*a*np.sin(1.6*t+phase);z=.14*b*(t*t-.4);rx=.155*b*(1+.35*t+.12*np.sin(3*t));rz=.12*c*(1-.24*t)
    Q,_=np.linalg.qr(rng.normal(size=(3,3)));Q[:,0]*=np.linalg.det(Q);origin=rng.uniform(-.07,.07,3)
    st=np.column_stack((.61*c*t,x,z,rx,rz));v,f=loft_mesh(st,Q,origin,48,1);check_mesh(v,f)
    return v,f,{"family":family,"reference_stations":st.tolist(),"reference_basis":Q.tolist(),"reference_origin":origin.tolist(),"sides":48}
def observed(v,f,angles):return [o.render(v,f,o.camera(*a)) for a in angles]
def fit_lofts(obs):
    p=np.concatenate([o.lift(x) for x in obs]);assert len(p)>1000
    # Deterministic PCA only on lifted visible surfaces, not oracle frame or geometry.
    R=s.pca(p)[:,[1,0,2]].copy()
    if np.linalg.det(R)<0:R[:,2]*=-1
    origin=p.mean(0);q=(p-origin)@R
    ymin,ymax=float(q[:,1].min()),float(q[:,1].max())
    candidates=[]
    for n in (3,5,7,9):
        knots=np.linspace(ymin,ymax,n);h=(ymax-ymin)/(n-1)
        st=[]
        for y in knots:
            dist=np.abs(q[:,1]-y);w=q[dist<=.45*h]
            if len(w)<32:w=q[np.argsort(dist)[:min(128,len(q))]]
            lo,hi=np.quantile(w[:,[0,2]],[.015,.985],axis=0)
            center=(lo+hi)/2;r=np.maximum((hi-lo)/2,.01)
            st.append([float(y),*center.tolist(),*r.tolist()])
        for scale in (.90,1.,1.10):
            z=np.asarray(st,float);z[:,3:]*=scale
            recipe={"family":"piecewise-linear elliptical loft","stations":z.tolist(),"basis":R.tolist(),"origin":origin.tolist(),"sides":24,"subdivisions":4,"unknown_hidden_geometry":True,"not_native_graph":True}
            v,f=loft_mesh(z,R,origin,24,4);check_mesh(v,f)
            candidates.append(("loft-%d-%.2f"%(n,scale),recipe,v,f,12+5*n))
    return candidates
def fit_ellipsoids(obs):
    # Same frozen search implementation, capped proposal library; expose all matched part budgets.
    s.BUDGETS=(1,2,4,8,16,32)
    snap,info=s.library_search(obs,"mixed")
    rows=[]
    for k,p in snap.items():
        v,f=s.compile_parts(p)
        recipe={"family":"oriented Lp library","parts":p,"unknown_hidden_geometry":True,"not_native_graph":True}
        rows.append(("mixed-"+k,recipe,v,f,16*len(p)))
    return rows,{"pool_candidates":info["pool_candidates"],"objective_candidate_evaluations":info["objective_candidate_evaluations"],"rewrite":info.get("rewrite")}
def metric(obs,v,f):
    got=observed(v,f,[(0,0)]) if False else [o.render(v,f,x["camera"]) for x in obs]
    rows=[o.compare(a,b) for a,b in zip(obs,got)]
    obj=s.total_loss(s.render_depth(v,f,obs),s.targets(obs))/max(1,int(sum(x["mask"].sum() for x in obs)))
    return {"objective":float(obj),"mean_iou":float(np.mean([x["silhouette_iou"] for x in rows])),"mean_depth_mae":float(np.mean([x["overlap_depth_mae_normalized_units"] for x in rows])) if all(x["overlap_depth_mae_normalized_units"] is not None for x in rows) else None,"views":rows},got
def compile_recipe(r):
    if r["family"]=="piecewise-linear elliptical loft":return loft_mesh(r["stations"],r["basis"],r["origin"],r["sides"],r["subdivisions"])
    return s.compile_parts(r["parts"])
def review(out,held,products):
    names=["Reference",*products];canvas=Image.new("RGB",(o.N*len(names),o.N*len(held)+28),"white");d=ImageDraw.Draw(canvas)
    for i,label in enumerate(names):
        d.text((o.N*i+3,7),label,fill="black")
        rr=held if i==0 else products[label]
        for j,row in enumerate(rr):canvas.paste(Image.fromarray(row["rgb"]),(o.N*i,28+o.N*j))
    canvas.save(out/"review.png")
def run_case(out,family,rng):
    out.mkdir();start=time.monotonic();v,f,truth=oracle(family,rng)
    source=glb(v,f);obs=observed(v,f,OBS);assert all(x["mask"].sum()>100 for x in obs)
    for i,x in enumerate(obs):o.save_obs(out,"observed-"+str(i),x)
    t=time.monotonic();lofts=fit_lofts(obs);lt=time.monotonic()-t
    t=time.monotonic();ellips,info=fit_ellipsoids(obs);et=time.monotonic()-t
    candidates=lofts+ellips;rows={};meshes={}
    for tag,rec,p,q,n in candidates:
        rb=json.dumps(rec,sort_keys=True,separators=(",",":"),allow_nan=False).encode();b=glb(p,q);pp,qq=compile_recipe(json.loads(rb))
        assert glb(pp,qq)==b and sha(b)!=sha(source)
        m,_=metric(obs,p,q)
        rows[tag]={"recipe_sha256":sha(rb),"recipe_bytes":len(rb),"glb_sha256":sha(b),"glb_bytes":len(b),"scalar_count":n,"triangles":len(q),"observed":m}
        meshes[tag]=(rec,p,q,rb,b)
    # Choose the winners strictly on observed loss, both unrestricted and <=64 scalar fields.
    def choose(prefix,cap):
        pool=[k for k in rows if k.startswith(prefix) and rows[k]["scalar_count"]<=cap]
        return min(pool,key=lambda k:(rows[k]["observed"]["objective"],rows[k]["scalar_count"],k))
    selected={"loft_best":choose("loft-",10**6),"ellipsoid_best":choose("mixed-",10**6),"loft_le64":choose("loft-",64),"ellipsoid_le64":choose("mixed-",64)}
    frozen={"observed_cameras":OBS,"held_cameras":HELD,"selection":"observed loss only; ties scalar count then tag","selected":selected,"rows":rows}
    write(out/"frozen-candidates.json",frozen);digest=sha((out/"frozen-candidates.json").read_bytes())
    # All candidate source bytes and selections are frozen before held-camera rendering.
    for tag,(rec,p,q,rb,b) in meshes.items():
        (out/(tag+"-recipe.json")).write_bytes(rb);(out/(tag+"-candidate.glb")).write_bytes(b)
    held=observed(v,f,HELD)
    for i,x in enumerate(held):o.save_obs(out,"held-"+str(i),x)
    all_scores={};panels={}
    for tag,(_,p,q,_,_) in meshes.items():
        m,rr=metric(held,p,q);all_scores[tag]=m
        if tag in selected.values():panels[tag]=rr
    review(out,held,{k:panels[t] for k,t in selected.items()})
    (out/"reference.glb").write_bytes(source);write(out/"reference-oracle.json",truth)
    tag=selected["loft_best"];rec=json.loads(meshes[tag][3]);rec["stations"][len(rec["stations"])//2][3]*=1.1
    p,q=compile_recipe(rec);check_mesh(p,q);b=glb(p,q);assert sha(b)!=rows[tag]["glb_sha256"]
    write(out/"edited-recipe.json",rec);(out/"edited-example.glb").write_bytes(b)
    summary={k:{"tag":tag,"observed_loss":rows[tag]["observed"]["objective"],"held_iou":all_scores[tag]["mean_iou"],"held_depth_mae":all_scores[tag]["mean_depth_mae"],"scalar_count":rows[tag]["scalar_count"],"recipe_bytes":rows[tag]["recipe_bytes"],"triangles":rows[tag]["triangles"]} for k,tag in selected.items()}
    report={"family":family,"reference_sha256":sha(source),"freeze_sha256":digest,"held":all_scores,"selected":summary,"fit_seconds":{"lofts":lt,"ellipsoids":et},"ellipsoid_search":info,"seconds":time.monotonic()-start,"scope":"Fresh original synthetic single elongated profile geometry. No real-data, anatomy, hidden geometry, native source or mesh union claim."}
    write(out/"report.json",report);print(json.dumps({"family":family,"selected":summary,"fit_seconds":report["fit_seconds"]},sort_keys=True),flush=True);return report
def main():
    p=argparse.ArgumentParser();p.add_argument("--seed",type=int,choices=(4103,8129),required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    assert blob(Path(s.__file__).read_bytes())=="d56be266e0064e66df6d4245765ea181046f781c" and blob(Path(o.__file__).read_bytes())=="4d3831a79ab06a5468d948dacefcfb00e4dbdd4a"
    assert not set(OBS)&set(HELD);o.control()
    test=np.array([[-.4,0,0,.2,.1],[.4,0,0,.1,.2]])
    check_mesh(*loft_mesh(test,np.eye(3),np.zeros(3)))
    for invalid in (test[::-1],np.array([[-.4,0,0,0,.1],[.4,0,0,.1,.2]])):
        try:loft_mesh(invalid,np.eye(3),np.zeros(3))
        except ValueError:pass
        else:raise AssertionError("invalid loft accepted")
    rng=np.random.default_rng(a.seed);cases=[run_case(a.out/f,f,rng) for f in FAMILIES]
    assert len({c["reference_sha256"] for c in cases})==len(cases)
    means={k:{m:float(np.mean([c["selected"][k][m] for c in cases])) for m in ("held_iou","held_depth_mae","observed_loss","scalar_count","recipe_bytes")} for k in cases[0]["selected"]}
    report={"seed":a.seed,"cases":len(cases),"means":means,"loft_le64_wins":sum(c["selected"]["loft_le64"]["held_iou"]>c["selected"]["ellipsoid_le64"]["held_iou"] for c in cases),"loft_best_wins":sum(c["selected"]["loft_best"]["held_iou"]>c["selected"]["ellipsoid_best"]["held_iou"] for c in cases),"source_sha256":sha(Path(__file__).read_bytes()),"reference_hashes":[c["reference_sha256"] for c in cases],"scope":"Fresh analytic profile fixtures only; descriptive held-view results, family prior favorable to lofts. No real-world generalization claim."}
    write(a.out/"report.json",report);print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
