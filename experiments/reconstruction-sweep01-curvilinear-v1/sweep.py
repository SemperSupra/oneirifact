#!/usr/bin/env python3
"""DOE-SWEEP01: observed curvilinear frame proposals vs planar profile library."""
import argparse,hashlib,importlib.util,itertools,json,time
from pathlib import Path
import numpy as np
from PIL import Image
spec=importlib.util.spec_from_file_location("profile02",Path(__file__).resolve().parents[1]/"reconstruction-profile02-robust-v1/robust.py")
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
h=r.h;c=r.c;m=r.m;p=r.p;s=r.s;o=r.o
OBS=[(32,14),(92,-19),(152,26),(212,-21),(272,37),(332,-28)]
HELD=[(46,-32),(131,39),(232,-34),(349,28)]
FAMILIES=("arc","curved_s","variable_helix")
FACTORS={"family":FAMILIES,"missing":("none","shifted_stripe"),"field_cap":(96,192)}
SEEDS=(28571,79309)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def unit(v):
    n=np.linalg.norm(v)
    if n<1e-10:raise ValueError("zero direction")
    return v/n
def frames(centers,normal):
    # Minimal-rotation transport between consecutive sampled tangents.
    C=np.asarray(centers,float);T=np.asarray([unit(x) for x in np.gradient(C,axis=0)])
    N=[unit(np.asarray(normal)-T[0]*np.dot(normal,T[0]))]
    for i in range(1,len(C)):
        a,b=T[i-1],T[i];w=np.cross(a,b);sn=np.linalg.norm(w);cs=float(np.clip(a@b,-1,1))
        if cs<-.999:raise ValueError("antiparallel tangent")
        q=N[-1]
        if sn>1e-9:
            k=w/sn;q=q*cs+np.cross(k,q)*sn+k*(k@q)*(1-cs)
        N.append(unit(q-b*np.dot(q,b)))
    N=np.asarray(N);B=np.cross(N,T)
    assert np.max(np.abs(np.sum(N*T,axis=1)))<1e-7 and np.allclose(np.linalg.norm(B,axis=1),1,atol=1e-7)
    return T,N,B
def mesh(q,sides=16,subdiv=4):
    if q["kind"]!="sweep":return c.mesh(q)
    C=np.asarray(q["centers"],float);rad=np.asarray(q["radii"],float);n=len(C)
    assert 3<=n<=65 and C.shape==(n,3) and rad.shape==(n,2) and np.isfinite(C).all() and np.isfinite(rad).all() and (rad>.004).all()
    dist=np.linalg.norm(np.diff(C,axis=0),axis=1);assert (dist>1e-5).all()
    a=np.concatenate(([0.],np.cumsum(dist)));t=np.linspace(0,a[-1],(n-1)*subdiv+1)
    centers=np.column_stack([np.interp(t,a,C[:,j]) for j in range(3)])
    rr=np.column_stack([np.interp(t,a,rad[:,j]) for j in range(2)])
    T,N,B=frames(centers,q["initial_normal"]);theta=np.arange(sides)*2*np.pi/sides
    rings=centers[:,None,:]+np.cos(theta)[None,:,None]*rr[:,0,None,None]*N[:,None,:]+np.sin(theta)[None,:,None]*rr[:,1,None,None]*B[:,None,:]
    verts=rings.reshape(-1,3).tolist();f=[];num=len(centers)
    for i in range(num-1):
        for j in range(sides):
            k=(j+1)%sides;a=i*sides+j;b=i*sides+k;c0=a+sides;d=b+sides;f.extend(((a,c0,b),(b,c0,d)))
    bot=len(verts);verts.append(centers[0].tolist());top=len(verts);verts.append(centers[-1].tolist())
    for j in range(sides):
        k=(j+1)%sides;off=(num-1)*sides;f.extend(((bot,j,k),(top,off+k,off+j)))
    return np.asarray(verts,dtype="<f4").astype(float),np.asarray(f,np.int64)
def fields(q):
    return 3+5*len(q["centers"]) if q["kind"]=="sweep" else h.fields(q)
def recipe(parts):
    return {"schema":"oneirifact.public-rdte.curvilinear-sweep/v1","parts":parts,"authored_structure":"UNKNOWN","unknown_hidden_geometry":True,"not_native_graph":True,"frame":"minimal-rotation tangent transport"}
def compile_recipe(rec):
    assert rec["schema"]=="oneirifact.public-rdte.curvilinear-sweep/v1" and rec["authored_structure"]=="UNKNOWN"
    vv=[];ff=[]
    for q in rec["parts"]:
        v,f=mesh(q);assert p.valid(p.audit(v,f));vv.append(v);ff.append(f)
    return p.combine(vv,ff)
def oracle(seed,family):
    rng=np.random.default_rng(seed+113*FAMILIES.index(family));Q=m.rot(rng);off=rng.uniform(-.03,.03,3);r=rng.uniform(.90,1.10,3);t=np.linspace(-1,1,49)
    if family=="arc":
        C=np.column_stack((.28*(1-np.cos(1.45*t)),.43*np.sin(1.45*t),.025*t))
        rad=np.column_stack((.073*(1+.2*t),.061*(1-.18*t)))
    elif family=="curved_s":
        C=np.column_stack((.14*np.sin(2.65*t),.44*t,.045*np.sin(3*t+.2)))
        rad=np.column_stack((.054*(1+.16*np.cos(2.2*t)),.047*(1+.15*t)))
    else:
        C=np.column_stack((.135*np.cos(3.1*t),.43*t,.135*np.sin(3.1*t)))
        rad=np.column_stack((.065*(1+.25*np.sin(3*t)),.045*(1+.17*t)))
    C=(C*r)@Q.T+off;rad*=rng.uniform(.92,1.08);q={"kind":"sweep","centers":C.tolist(),"radii":rad.tolist(),"initial_normal":Q[:,0].tolist()}
    v,f=mesh(q,40,1);assert p.valid(p.audit(v,f));return v,f,{"parts":[q],"scope":"synthetic analytic centerline; no author identity evidence"}
def observe(v,f,missing):
    rows=[]
    for i,angle in enumerate(OBS):
        a=o.render(v,f,o.camera(*angle));known=np.ones_like(a["mask"],bool)
        if missing=="shifted_stripe":
            k=(47,96,63,109,55,89)[i]
            if i%2:known[k-13:k+13,:]=False
            else:known[:,k-13:k+13]=False
        a["known"]=known;a["mask"]&=known;a["depth"]=np.where(a["mask"],a["depth"],0)
        a["rgb"]=a["rgb"].copy();a["rgb"][~known]=[180,180,180];rows.append(a)
    return rows
def from_loft(q):
    st=np.asarray(q["stations"]);R=np.asarray(q["basis"]);C=st[:,[1,0,2]]@R.T+np.asarray(q["origin"])
    return {"kind":"sweep","centers":C.tolist(),"radii":st[:,3:].tolist(),"initial_normal":R[:,0].tolist()}
def fit_sweep(q,points):
    C=np.asarray(q["centers"]);rad=np.asarray(q["radii"]);T,N,B=frames(C,q["initial_normal"])
    # Assign surface samples using nearest segment rather than the fixed global slicing plane.
    A=C[:-1];D=np.diff(C,axis=0);norm=np.sum(D*D,axis=1)
    rel=points[:,None,:]-A[None,:,:];w=np.clip(np.einsum("ijk,jk->ij",rel,D)/norm,0,1)
    dist=np.sum((rel-w[:,:,None]*D[None,:,:])**2,axis=2);idx=np.argmin(dist,axis=1);t=idx+w[np.arange(len(points)),idx]
    updated=C.copy();rr=rad.copy();used=[]
    for i in range(len(C)):
        j=np.flatnonzero(abs(t-i)<=.65)
        if len(j)<24:continue
        rel=points[j]-C[i];xz=np.column_stack((rel@N[i],rel@B[i]));lo,hi=np.quantile(xz,[.025,.975],axis=0)
        mid=(lo+hi)/2;new_rad=np.clip((hi-lo)/2,.65*rad[i],1.45*rad[i])
        shift=np.clip(mid,-.025,.025);updated[i]+=shift[0]*N[i]+shift[1]*B[i];rr[i]=new_rad;used.append(int(len(j)))
    return {**q,"centers":updated.tolist(),"radii":rr.tolist()},used
def controls():
    q={"kind":"sweep","centers":[[0.,-.3,0.],[0.,0.,0.],[.05,.3,0.]],"radii":[[.05,.06]]*3,"initial_normal":[1.,0.,0.]}
    v,f=mesh(q);assert p.valid(p.audit(v,f))
    for bad in ({**q,"centers":[[0.,0.,0.]]*3},{**q,"radii":[[0.,.05]]*3}):
        try:mesh(bad)
        except (ValueError,AssertionError):pass
        else:raise AssertionError("invalid sweep admitted")
    o.control()
def run(out,seed,family,missing):
    out.mkdir();start=time.monotonic();v,f,truth=oracle(seed,family);ref=p.glb(v,f);obs=observe(v,f,missing)
    for i,a in enumerate(obs):
        o.save_obs(out,"observed-"+str(i),a);Image.fromarray(a["known"].astype(np.uint8)*255).save(out/f"observed-{i}-known.png")
    records,products,base_work,extra=h.search(obs,seed)
    # Pinned baseline is HIER01; add fixed-frame robust fits and corresponding sweep variants.
    known=np.concatenate([a["known"].ravel() for a in obs]);t=s.targets(obs)[known];fg=int(np.isfinite(t).sum());assert fg>=80
    pts=np.concatenate([o.lift(x) for x in obs]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),12000),dtype=int)]
    all_rows={};all_mesh={};counts={"robust_calls":0,"robust_function_calls":0,"sweep_attempts":0,"sweep_rejected":0,"extra_camera_rasters":0}
    def add(tag,parts,score=None,parent=None):
        rec=recipe(parts)
        try:q,g=compile_recipe(rec)
        except (ValueError,AssertionError,np.linalg.LinAlgError):
            return False
        b=p.glb(q,g);rb=h.encode(rec);q2,g2=compile_recipe(json.loads(rb));assert p.glb(q2,g2)==b
        if score is None:
            counts["extra_camera_rasters"]+=len(obs)*len(parts)
            score=float(s.total_loss(s.render_depth(q,g,obs)[known],t)/fg)
        n=sum(fields(x) for x in parts)
        all_rows[tag]={"fields":n,"parts":len(parts),"sweeps":sum(x["kind"]=="sweep" for x in parts),"observed_loss":score,"penalized":score+h.PENALTY*n,"recipe_sha256":sha(rb),"glb_sha256":sha(b),"parent":parent}
        all_mesh[tag]=(rec,q,g,rb,b)
        return True
    for tag,a in records.items():assert add(tag,[x["primitive"] for x in products[tag][0]["geometry_nodes"]],a["observed_loss"])
    # Same global station proposals and same observations for the competing frame families.
    for tag in sorted(records):
        if not tag.startswith("profile-global-"):continue
        part=products[tag][0]["geometry_nodes"][0]["primitive"]
        robust,st=r.refine(part,pts);counts["robust_calls"]+=1;counts["robust_function_calls"]+=st["calls"]
        if robust is not None:add("robust-"+tag,[robust],parent=tag)
        for label,base in (("extent",part),("robust",robust)):
            if base is None:continue
            counts["sweep_attempts"]+=2
            try:
                sweep=from_loft(base);fitted,used=fit_sweep(sweep,pts)
                for key,z in (("convert",sweep),("refit",fitted)):
                    if not add(f"sweep-{label}-{key}-{tag}",[z],parent=tag):counts["sweep_rejected"]+=1
            except (ValueError,AssertionError,np.linalg.LinAlgError):counts["sweep_rejected"]+=2
    for tag,(_,_,_,rb,_) in all_mesh.items():(out/(tag+"-recipe.json")).write_bytes(rb)
    choices={}
    for budget in FACTORS["field_cap"]:
        choices[str(budget)]={}
        for arm in ("fixed_frame","sweep_extended"):
            keys=[k for k,x in all_rows.items() if x["fields"]<=budget and (arm!="fixed_frame" or not k.startswith("sweep-"))]
            assert keys
            choices[str(budget)][arm]=min(keys,key=lambda k:(all_rows[k]["penalized"],all_rows[k]["fields"],k))
    frozen={"factors":{"family":family,"missing":missing},"records":all_rows,"choices":choices,"counts":counts,"base_work":base_work,"profile_work":extra,"observed_cameras":OBS,"held_cameras":HELD,"authored_structure":"UNKNOWN"}
    write(out/"frozen.json",frozen);digest=sha((out/"frozen.json").read_bytes())
    # Freeze all source recipes and observed-only decisions before held reference generation.
    held=m.render(v,f,HELD);(out/"reference.glb").write_bytes(ref);write(out/"reference-oracle.json",truth)
    rows=[]
    for budget,arms in choices.items():
        scores={};panels={}
        for arm,tag in arms.items():
            rec,q,g,rb,b=all_mesh[tag];metric,rr=m.metric(held,q,g)
            scores[arm]={"tag":tag,**all_rows[tag],"held_iou":metric["mean_iou"],"held_depth_mae":metric["mean_depth_mae"]};panels[arm]=rr
            (out/f"{budget}-{arm}-selected.glb").write_bytes(b)
        m.review(out,held,panels);(out/"review.png").rename(out/f"review-{budget}.png")
        rows.append({"factors":{"family":family,"missing":missing,"field_cap":int(budget)},"scores":scores})
    report={"family":family,"missing":missing,"seed":seed,"reference_sha256":sha(ref),"freeze_sha256":digest,"rows":rows,"counts":counts,"seconds":time.monotonic()-start}
    write(out/"report.json",report);print(json.dumps(report,sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=SEEDS,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(r.__file__).read_bytes())=="0337b22d5b259ca2659f37ed51beee7579f51e31";controls();assert not set(OBS)&set(HELD)
    design=list(itertools.product(FAMILIES,FACTORS["missing"]));order=np.random.default_rng(a.seed+7).permutation(len(design))
    write(a.out/"design.json",{"design":"randomized 3x2 whole plots; nested 96/192 field caps; paired planar and extended sweep library","seed":a.seed,"factors":FACTORS,"order":[list(design[i]) for i in order],"primary":"held silhouette/depth and parameter complexity; observed-only selection","scope":"synthetic sweep-family prior, extra compute not matched; topology per component only, not self-intersection proof; no physical/native claim"})
    reports=[run(a.out/f"cell-{i:02d}",a.seed,*design[i]) for i in order];assert len({r["reference_sha256"] for r in reports})==3
    rows=[row for r in reports for row in r["rows"]]
    report={"seed":a.seed,"source_sha256":sha(Path(__file__).read_bytes()),"cells":len(rows),"rows":rows,"reference_hashes":sorted({r["reference_sha256"] for r in reports}),"candidate_recipes":sum(len(json.loads((a.out/f"cell-{i:02d}/frozen.json").read_text())["records"]) for i in order)}
    write(a.out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="rows"},sort_keys=True),flush=True)
if __name__=="__main__":main()
