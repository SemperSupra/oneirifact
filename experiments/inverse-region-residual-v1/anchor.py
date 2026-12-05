#!/usr/bin/env python3
"""Prospective orientation/anchor ablation; finite voxel shape observations."""
import hashlib,itertools,json,math,pathlib,random,resource,statistics as st,subprocess,sys,tempfile,time
import donor as d
N=d.N
PIN="c8ebc5f64e0ed5dca5ae7b42e5b3a54838daa53d56053668eb3d43250b1d6caa"
SEEDS=(34891,79631)
FAMILIES=("box","ellipsoid","compound")
POSES=("axis","oblique")
REGIMES=("clear","stripe","stripe_outlier")
METHODS=("extrema","directional_median","pca","robust_pca")
GRID=tuple(itertools.product(range(N),repeat=3))
I=((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def project(p,axes):return tuple(dot(p,a) for a in axes)
def mean(ps):return tuple(st.mean(p[k] for p in ps) for k in range(3))
def quantile(xs,q):
    a=sorted(xs);t=q*(len(a)-1);i=int(t);return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(t-i)
def frame(ps):
    # Jacobi eigenvectors of symmetric centered covariance, deterministic
    # descending eigenvalue order, explicit orthogonality witness.
    mu=mean(ps);s=[[sum((p[i]-mu[i])*(p[j]-mu[j]) for p in ps)/len(ps) for j in range(3)] for i in range(3)]
    v=[list(x) for x in I]
    for _ in range(40):
        p,q=max(((0,1),(0,2),(1,2)),key=lambda ij:abs(s[ij[0]][ij[1]]))
        if abs(s[p][q])<1e-12:break
        theta=.5*math.atan2(2*s[p][q],s[q][q]-s[p][p]);c=math.cos(theta);z=math.sin(theta)
        app,aqq,apq=s[p][p],s[q][q],s[p][q]
        for k in range(3):
            if k not in (p,q):
                x,y=s[k][p],s[k][q];s[k][p]=s[p][k]=c*x-z*y;s[k][q]=s[q][k]=z*x+c*y
        s[p][p]=c*c*app-2*c*z*apq+z*z*aqq;s[q][q]=z*z*app+2*c*z*apq+c*c*aqq;s[p][q]=s[q][p]=0.
        for k in range(3):
            x,y=v[k][p],v[k][q];v[k][p]=c*x-z*y;v[k][q]=z*x+c*y
    order=sorted(range(3),key=lambda j:(-s[j][j],j))
    axes=tuple(tuple(v[k][j] for k in range(3)) for j in order)
    assert all(abs(dot(a,b)-(i==j))<1e-8 for i,a in enumerate(axes) for j,b in enumerate(axes))
    return axes
def rot_frame(yaw,pitch,roll):
    a,b,c=map(math.radians,(yaw,pitch,roll));ca,sa=math.cos(a),math.sin(a);cb,sb=math.cos(b),math.sin(b);cc,sc=math.cos(c),math.sin(c)
    # Columns of Rz(yaw) Ry(pitch) Rx(roll).
    return ((ca*cb,sa*cb,-sb),(ca*sb*sc-sa*cc,sa*sb*sc+ca*cc,cb*sc),(ca*sb*cc+sa*sc,sa*sb*cc-ca*sc,cb*cc))
def inside(q,h,shape):
    if shape=="box":return all(abs(x)<=r+1e-9 for x,r in zip(q,h))
    return sum((x/r)**2 for x,r in zip(q,h))<=1+1e-9
def source(seed,f,pose):
    rng=random.Random(seed+1009*FAMILIES.index(f))
    center=tuple(9.5+rng.uniform(-.6,.6) for _ in range(3))
    h=(rng.uniform(5.3,6.1),rng.uniform(3.2,3.8),rng.uniform(2.1,2.7))
    angles=(0,0,0) if pose=="axis" else (rng.uniform(22,65),rng.uniform(19,43),rng.uniform(12,39))
    axes=rot_frame(*angles);v=set()
    for p in GRID:
        q=project(sub(p,center),axes)
        if f=="compound":
            ok=inside(sub(q,(-1.7,-.3,0)),(h[0]*.72,h[1],h[2]),"ellipsoid") or inside(sub(q,(2.3,1.5,.4)),(h[0]*.55,h[1]*.70,h[2]*.83),"box")
        else:ok=inside(q,h,f)
        if ok:v.add(p)
    assert v and d.components(v)==1
    return v,{"family":f,"center":center,"half_extents":h,"angles_degrees":angles,"axes":axes}
def observe(ds,seed,regime):
    rng=random.Random(seed);off=rng.randint(3,12)
    noise={(k,i):(rng.random(),rng.choice((-4,4))) for k in d.DIRS for i in range(N*N)}
    tr=[];va=[];he=[];missing=[];changed=0
    for k in d.DIRS:
        for i,t in enumerate(ds[k]):
            u,v=divmod(i,N);phase=(u+2*v)%3
            if k=="zm" or phase==2:he.append([k,i,t]);continue
            if regime!="clear" and off<=u<off+5:missing.append([k,i]);he.append([k,i,t]);continue
            q=t
            if regime=="stripe_outlier" and t<N:
                c,o=noise[k,i]
                if c<.12:q=d.clamp(t+o,0,N-1)
            changed+=q!=t
            (tr if phase==0 else va).append([k,i,q])
    parts=[{tuple(row[:2]) for row in x} for x in (tr,va,he)]
    assert sum(map(len,parts))==len(set.union(*parts))==6*N*N
    return tr,va,he,missing,changed,off
def fit(tr,method):
    pts=[d.point(k,i,t) for k,i,t in tr if t<N]
    assert len(pts)>=12
    axes=I;keep=pts;trim=0
    if method=="pca":axes=frame(pts)
    if method=="robust_pca":
        med=tuple(st.median(p[k] for p in pts) for k in range(3))
        mad=tuple(max(.5,st.median(abs(p[k]-med[k]) for p in pts)) for k in range(3))
        ranked=sorted(pts,key=lambda p:(sum(((p[k]-med[k])/mad[k])**2 for k in range(3)),p))
        keep=ranked[:max(12,math.ceil(.90*len(ranked)))];trim=len(pts)-len(keep);axes=frame(keep)
    coords=[project(p,axes) for p in (pts if method!="robust_pca" else keep)]
    b=[]
    for ax in range(3):
        xs=[p[ax] for p in coords]
        lo,hi=min(xs),max(xs)
        if method=="directional_median":
            for side,k in enumerate(("xyz"[ax]+"m","xyz"[ax]+"p")):
                hits=[d.point(kk,i,t)[ax] for kk,i,t in tr if kk==k and t<N]
                if hits:
                    if side==0:lo=st.median(hits)
                    else:hi=st.median(hits)
            if hi<lo:lo,hi=min(xs),max(xs)
        elif method=="robust_pca":lo,hi=quantile(xs,.02),quantile(xs,.98)
        b.append((lo-.5,hi+.5))
    return {"axes":axes,"bounds":b,"points":len(pts),"trimmed":trim}
def raster(recipe):
    axes=recipe["axes"];b=recipe["bounds"];mid=tuple((a+z)/2 for a,z in b);h=tuple(max(.5,(z-a)/2) for a,z in b)
    return {p for p in GRID if inside(sub(project(p,axes),mid),h,recipe["shape"])}
def solve(inp):
    tr,va=inp["train"],inp["validation"];assert not ({tuple(x[:2]) for x in tr}&{tuple(x[:2]) for x in va})
    out={}
    for method in METHODS:
        start=time.monotonic();anchor=fit(tr,method);rr=[]
        for shape in ("box","ellipsoid"):
            recipe={"axes":anchor["axes"],"bounds":anchor["bounds"],"shape":shape}
            w=raster(recipe);ds=d.depths(w)
            rr.append({"recipe":recipe,"fit":d.loss(ds,tr),"validation":d.loss(ds,va)})
        winner=min(range(2),key=lambda j:(rr[j]["fit"],rr[j]["validation"],j))
        out[method]={"anchor":anchor,"candidates":rr,"selected":winner,"seconds":time.monotonic()-start}
    f={"observations_sha":d.digest(inp),"methods":out}
    return {"frozen":f,"frozen_sha":d.digest(f)}
def controls():
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==PIN
    c=d.controls();axes=rot_frame(37,23,17)
    # Known unequal principal axes from symmetric corners.
    ps=[tuple(sum(axes[j][k]*q[j] for j in range(3)) for k in range(3)) for q in itertools.product((-6,6),(-4,4),(-2,2))]
    est=frame(ps);alignment=[abs(dot(a,b)) for a,b in zip(est,axes)]
    assert min(alignment)>1-1e-8
    # Independent ray scan on original oblique source.
    v,_=source(SEEDS[0],"box","oblique");ds=d.depths(v);checks=0
    for k in d.DIRS:
        for i,t in enumerate(ds[k]):
            assert t==next((z for z in range(N) if d.point(k,i,z) in v),N);checks+=1
    return {"donor":c,"known_pca_alignment":alignment,"direct_ray_checks":checks}
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic();d.save(root/"controls.json",controls());rows=[];case=0
    for seed,f,pose in itertools.product(SEEDS,FAMILIES,POSES):
        v,truth=source(seed,f,pose);ds=d.depths(v);rt=d.topo(v);masked=None
        for regime in REGIMES:
            dst=root/f"cell-{case:02d}";dst.mkdir()
            tr,va,he,missing,changed,off=observe(ds,seed+503*FAMILIES.index(f)+37*POSES.index(pose),regime)
            ids=([x[:2] for x in tr],[x[:2] for x in va],he,missing,off)
            if regime=="stripe":masked=ids
            if regime=="stripe_outlier":assert masked==ids
            inp={"train":tr,"validation":va};d.save(dst/"observed.json",inp)
            with tempfile.TemporaryDirectory() as td:
                ip=pathlib.Path(td)/"obs.json";op=pathlib.Path(td)/"frozen.json";d.save(ip,inp)
                subprocess.run([sys.executable,__file__,"--solve",str(ip),str(op)],check=True,timeout=60)
                fr=json.loads(op.read_text())
            assert fr["frozen_sha"]==d.digest(fr["frozen"]) and fr["frozen"]["observations_sha"]==d.digest(inp)
            d.save(dst/"selection.json",fr);d.save(dst/"reference.json",{"truth":truth,"held":he,"missing":missing,"changed":changed,"topology":rt})
            d.write_obj(dst/"reference.obj",v);models=[("Reference",v)]
            for method in METHODS:
                ar=fr["frozen"]["methods"][method];rr=ar["candidates"];assert len(rr)==2
                for candidate in rr:
                    w=raster(candidate["recipe"]);wd=d.depths(w)
                    assert candidate["fit"]==d.loss(wd,tr) and candidate["validation"]==d.loss(wd,va)
                j=ar["selected"];assert j==min(range(2),key=lambda i:(rr[i]["fit"],rr[i]["validation"],i))
                recipe=rr[j]["recipe"];w=raster(recipe);wd=d.depths(w);wt=d.topo(w);m=d.write_obj(dst/(method+".obj"),w)
                row={"cell":case,"seed":seed,"family":f,"pose":pose,"regime":regime,"method":method,"selected":recipe,"changed":changed,
                     "held_l1":d.loss(wd,he)/len(he),"fit":rr[j]["fit"],"validation":rr[j]["validation"],"choice_sha":fr["frozen_sha"],
                     "topology_equal":wt==rt,"reference_topology":rt,"selected_topology":wt,"bad_edges":m["bad_oriented_edges"],"seconds":ar["seconds"],
                     **d.geometry(v,w)}
                rows.append(row)
                if method in ("directional_median","pca","robust_pca"):models.append((method,w))
            d.review(dst/"comparison.svg",models);d.save(dst/"results.json",rows[-4:]);case+=1
    assert case==36 and len(rows)==144
    summary={}
    for method in METHODS:
        for pose in ("all",*POSES):
            for regime in ("all",*REGIMES):
                a=[r for r in rows if r["method"]==method and (pose=="all" or r["pose"]==pose) and (regime=="all" or r["regime"]==regime)]
                summary[f"{method}/{pose}/{regime}"]={"n":len(a),"mean_iou":st.mean(r["iou"] for r in a),"mean_held_l1":st.mean(r["held_l1"] for r in a),"topology_equal":sum(r["topology_equal"] for r in a),"bad_edges":sum(r["bad_edges"] for r in a),"seconds":sum(r["seconds"] for r in a)}
    report={"scope":"original finite voxel anchor ablation, arbitrary oblique Euler source orientations, one box/ellipsoid model cannot express compound source, no native or real sensor claim",
            "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
            "donor_sha256":PIN,"seeds":SEEDS,"groups":12,"cells":case,"candidates":case*4*2,"selected":len(rows),"summary":summary,"wall_seconds":time.monotonic()-start,
            "child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,"results":rows}
    d.save(root/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--solve":d.save(sys.argv[3],solve(json.loads(pathlib.Path(sys.argv[2]).read_text())))
    else:main(pathlib.Path(sys.argv[1]))
