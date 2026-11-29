"""Build a self-contained owner review viewer from immutable public experiment ZIPs.
No private Foundry dependency; common-frame approximate volume and surface diagnostics.
"""
import argparse,base64,gzip,hashlib,io,json,re,sys,time,zipfile
from pathlib import Path
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from skimage.measure import marching_cubes
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-r201"))
from fit import read_glb
PINS={
15229628907:"18466d8357a5eaae05032efa54aa55cad5cb651b0623cbb5e1663c6c6cf1c237",
15255097477:"c219be2221d8c739ce2d1a6842d4010830b83b13079b11643ab11441609b73f6",
15302009823:"c9943a8d9c3f548c10e3e2f0575d35ed40aef153689068b8c99cb82d9b20671c",
15304310849:"b726dec64c424473c26ea5316b49eadc8d27550e2a9257f7cec021c42971dd32",
15304858339:"b52781fe13dbbbe070b33320fa3fbe3d11b3f337dc83d386ca5bec86f1dbe05f",
15305846098:"50cc5e4bb40edbf8e23c6bc719ba0c43334d4e47ccbe8bfc7746e3f1adda0e0d",
15230145946:"15b542bda221007112de470f7bbd306e7fdac83e9efa7417907b16ec6d422ff3",
15229781019:"5f687d3862302193e12daf972721f7fa4279eccc4cfa12339585be932f50bcb2",
15228548803:"bb8e0bce2fd12dbc606548794f78d37f55b5d856ea3fbb92b840212f100475ae",
15228334677:"7d8a844afe99bea0ff217b5047c827be8aab809672df0c0808fd34e359c2a114"}
NAMES={15229628907:"R203 / CSG sequencing",15255097477:"R226 / spatial holdout",15302009823:"PR143 / spatial CV",15304310849:"PR147 / containment",15304858339:"PR148 / components",15305846098:"PR149 / event graph",15230145946:"R201 / external mesh fit"}
GRID=48
OCC_CACHE={}
def openzip(root,i):
    p=root/f"{i}.zip"
    assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[i],f"archive digest {i}"
    z=zipfile.ZipFile(p);assert z.testzip() is None
    return z
def obj(raw):
    v=[];f=[]
    for line in raw.decode().splitlines():
        s=line.split()
        if s and s[0]=="v":v.append([float(x) for x in s[1:4]])
        if s and s[0]=="f":
            ids=[int(x.split("/")[0]) for x in s[1:]]
            ids=[i-1 if i>0 else len(v)+i for i in ids]
            f.extend([[ids[0],ids[j],ids[j+1]] for j in range(1,len(ids)-1)])
    a=np.asarray(v,float);b=np.asarray(f,int)
    assert a.ndim==b.ndim==2 and a.shape[1]==b.shape[1]==3 and len(a)>0 and len(b)>0
    assert b.min()>=0 and b.max()<len(a) and np.isfinite(a).all()
    return a,b
def merged(m):
    return trimesh.Trimesh(vertices=m[0],faces=m[1],process=True)
def encode(raw):return base64.b64encode(raw).decode()
def mesh_entry(store,m):
    if m is None:return None
    v,f=m;v=np.asarray(v,dtype="<f4");vr=v.tobytes()
    fr=np.asarray(f,dtype="<u4").tobytes() if f is not None else b""
    h=hashlib.sha256(vr+fr).hexdigest()[:32]
    if h not in store:store[h]={"v":encode(vr),"f":encode(fr) if fr else None,"count":int(np.size(f) if f is not None else len(v))}
    return h
def occ(m,lo,step,n):
    # Triangle ray parity along x; fixed irrational-like offset avoids shared-edge hits.
    # Closed, non-self-intersecting meshes only. Does not prove Boolean solidity.
    q=lo[None,:]+(np.arange(n)[:,None]+np.array([.50317,.49731,.50911]))*step
    diff=np.zeros((n+1,n,n),bool)
    v,f=m
    for tri in v[f]:
        yz=tri[:,1:];a=yz[1]-yz[0];b=yz[2]-yz[0];det=a[0]*b[1]-a[1]*b[0]
        if abs(det)<1e-15:continue
        ij0=np.maximum(0,np.ceil((yz.min(0)-q[0,1:])/step).astype(int))
        ij1=np.minimum(n-1,np.floor((yz.max(0)-q[0,1:])/step).astype(int))
        if np.any(ij0>ij1):continue
        iy,iz=np.meshgrid(np.arange(ij0[0],ij1[0]+1),np.arange(ij0[1],ij1[1]+1),indexing="ij")
        y=q[iy,1]-yz[0,0];z=q[iz,2]-yz[0,1]
        u=(y*b[1]-z*b[0])/det;w=(a[0]*z-a[1]*y)/det
        hit=(u>=0)&(w>=0)&(u+w<1)
        if not hit.any():continue
        x=tri[0,0]+u[hit]*(tri[1,0]-tri[0,0])+w[hit]*(tri[2,0]-tri[0,0])
        ix=np.searchsorted(q[:,0],x,side="right")
        np.logical_xor.at(diff,(ix,iy[hit],iz[hit]),True)
    # Each ray must exit all closed surfaces.
    parity=np.logical_xor.accumulate(diff,axis=0)
    if np.any(parity[-1]):raise ValueError("odd ray crossings; solid comparison held")
    return parity[:-1]
def surface(mask,lo,step):
    if not mask.any():return None
    a=np.pad(mask.astype(np.float32),1)
    v,f,_,_=marching_cubes(a,.5,spacing=(step,)*3,allow_degenerate=False)
    v+=lo+step*(np.array([.50317,.49731,.50911])-1)
    return v,f
def sample(m,n,seed):
    v,f=m;t=v[f];a=np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)
    if a.sum()<=0:raise ValueError("empty area")
    r=np.random.default_rng(seed);s=t[r.choice(len(t),n,p=a/a.sum())];u=r.random((n,2));u[u.sum(1)>1]=1-u[u.sum(1)>1]
    return s[:,0]+u[:,0,None]*(s[:,1]-s[:,0])+u[:,1,None]*(s[:,2]-s[:,0])
def compare(store,original,inferred,center,span):
    if inferred is None:return {"kind":"held","diff":{},"note":"No archived inferred mesh for this candidate."}
    a=merged(original);b=merged(inferred)
    lo=center-span/2;step=span/GRID
    ap=sample(original,12000,140);bp=sample(inferred,12000,141)
    da=cKDTree(bp).query(ap)[0];db=cKDTree(ap).query(bp)[0]
    base={"surfaceP95":float(np.percentile(np.r_[da,db],95))}
    try:
        if not a.is_watertight or not b.is_watertight:raise ValueError("open/non-manifold mesh")
        def cached(m):
            key=hashlib.sha256(np.asarray(m.vertices,dtype="<f8").tobytes()+np.asarray(m.faces,dtype="<i8").tobytes()+np.asarray(np.r_[lo,step],dtype="<f8").tobytes()).hexdigest()
            if key not in OCC_CACHE:OCC_CACHE[key]=occ((m.vertices,m.faces),lo,step,GRID)
            return OCC_CACHE[key]
        av=cached(a);bv=cached(b)
        missing=av&~bv;extra=bv&~av;overlap=av&bv;union=av|bv
        if not union.any():raise ValueError("empty occupancy")
        assert int(missing.sum()+extra.sum()+overlap.sum())==int(union.sum())
        return dict(base,kind="voxel",grid=GRID,diff={k:mesh_entry(store,surface(x,lo,step)) for k,x in [("missing",missing),("extra",extra),("overlap",overlap)]},iou=float(overlap.sum()/union.sum()),missingFraction=float(missing.sum()/max(av.sum(),1)),extraFraction=float(extra.sum()/max(av.sum(),1)),note="Approximate ray-parity occupancy; volume fractions relative to original. Sampling is not an exact CAD Boolean or self-intersection certificate.")
    except ValueError as exc:
        threshold=.02*span
        def points(p):return mesh_entry(store,(p,None)) if len(p) else None
        return dict(base,kind="surface",diff={"missing":points(ap[da>threshold]),"extra":points(bp[db>threshold])},note=f"Solid XOR unavailable ({exc}); points show directed sampled surface distances >2% of common span. No invented volume or overlap.")
def result_score(i,r,method):
    try:
        if i==15229628907:return next(x["heldout_iou"] for x in r["metrics"] if x["pipeline"]==r["chosen"])
        if i==15255097477:return r["meshes"][method]["heldout"]["iou"]
        if i==15302009823:return r["candidate_test"][r["selected"][method]]["iou"]
        if i==15304310849:return r["test"][r["choices"][method]]["iou"]
        return r["heldout"][method]["iou"]
    except (KeyError,TypeError,StopIteration):return None
def qualification(r,method):
    for k in ("procedural_admission","qualification","geometry_screen"):
        if isinstance(r.get(k),dict) and method in r[k]:return ("screen PASS" if r[k][method] else "HELD")
    if r.get("admitted") is not None:return "screen PASS" if r["admitted"] else "HELD"
    return "diagnostic"
def build(root,out,subset=False):
    store={};rows=[];t=time.monotonic()
    def add(i,fixture,method,res,original,inferred,center,span,r,ref_file,cand_file,yup=False):
        row={"experiment":NAMES[i],"fixture":fixture,"method":method,"resolution":str(res),"center":center.tolist(),"scale":float(1.75/span),"yup":yup,"original":mesh_entry(store,original),"inferred":mesh_entry(store,inferred),"heldout":result_score(i,r,method),"qualification":qualification(r,method) if inferred is not None else "HELD","source":{"artifact":i,"archive_sha256":PINS[i],"original":ref_file,"inferred":cand_file},"metrics":r}
        row.update(compare(store,original,inferred,center,span));rows.append(row)
    for i in (15305846098,15304858339,15304310849,15302009823,15255097477,15229628907):
        with openzip(root,i) as z:
            names=set(z.namelist());r=json.loads(z.read("receipt.json"))
            for item in r["results"]:
                fix=item["fixture"];pat=re.compile(re.escape(fix)+r"-reference(?:-(\d+))?\.obj$")
                refs={int(m.group(1) or 40):n for n in names if (m:=pat.fullmatch(n))}
                parsed={n:obj(z.read(n)) for n in names if n.startswith(fix+"-") and n.endswith(".obj")}
                if not refs:continue
                ref=parsed[refs[max(refs)]];center=(ref[0].min(0)+ref[0].max(0))/2
                span=max(float(np.abs(m[0]-center).max())*2 for m in parsed.values())*1.12
                methods={}
                for n in parsed:
                    if n in refs.values():continue
                    m=re.fullmatch(re.escape(fix)+r"-(.+?)(?:-(\d+))?\.obj",n)
                    if m:methods.setdefault(m.group(1),{})[int(m.group(2) or 40)]=n
                held=set()
                for key in ("choices","selected","mesh"):
                    if isinstance(item.get(key),dict):
                        held|={k for k,v in item[key].items() if v is None or (isinstance(v,dict) and str(v.get("status","")).startswith("HELD"))}
                for k in sorted(held-set(methods)):
                    if k!="reference":methods[k]={max(refs):None}
                for meth,byres in sorted(methods.items()):
                    for res,n in sorted(byres.items()):
                        rn=refs.get(res)
                        if not rn:continue
                        add(i,fix,meth,res,parsed[rn],parsed.get(n),center,span,item,rn,n)
                if subset:break
        if subset:break
    if not subset:
        # Explicitly retained rejected model from PR147, paired with its PR143 original.
        with openzip(root,15302009823) as z, openzip(root,15304310849) as w:
            rn="offset-bore-reference-64.obj";cn="immutable-offset-bore-rejected-64.obj"
            a=obj(z.read(rn));b=obj(w.read(cn));center=(a[0].max(0)+a[0].min(0))/2
            span=max(float(np.abs(m[0]-center).max())*2 for m in (a,b))*1.12
            add(15304310849,"offset-bore regression","rejected-domain",64,a,b,center,span,{"qualification":{"rejected-domain":False}},f"15302009823:{rn}",cn)
            rows[-1]["source"]["original_archive_sha256"]=PINS[15302009823]
        with openzip(root,15230145946) as z:
            diag=json.loads(z.read("diagnostics.json"))
            for name,aid in [("Avocado",15229781019),("Lantern",15228548803),("WaterBottle",15228334677)]:
                with openzip(root,aid) as source:
                    raw=source.read("normalized.glb");receipt=json.loads(source.read("receipt.json"))
                    assert hashlib.sha256(raw).hexdigest()==receipt["files"]["normalized.glb"]
                    parts=read_glb(raw);v=[];f=[];o=0
                    for a,b in parts.values():v.append(a);f.append(b+o);o+=len(a)
                    original=np.concatenate(v),np.concatenate(f)
                models={k:obj(z.read(name+"-"+k+".obj")) for k in ("candidate","hybrid")}
                center=(original[0].min(0)+original[0].max(0))/2
                span=max(float(np.abs(m[0]-center).max())*2 for m in [original,*models.values()])*1.12
                for meth,m in models.items():
                    add(15230145946,name,meth,"source",original,m,center,span,diag[name],f"{aid}:normalized.glb",name+"-"+meth+".obj",True)
                    rows[-1]["source"]["original_archive_sha256"]=PINS[aid]
    assert rows and all(r["original"] for r in rows)
    payload={"schema":"oneirifact.inverse-comparison/v1","rows":rows,"meshes":store}
    html=Path(__file__).with_name("viewer.html").read_text()
    packed=encode(gzip.compress(json.dumps(payload,separators=(",",":"),allow_nan=False).encode(),compresslevel=6,mtime=0))
    out.mkdir(parents=True,exist_ok=True)
    (out/"viewer.html").write_text(html.replace("__PAYLOAD__",packed))
    # Lightweight machine-readable manifest without geometry bytes.
    (out/"manifest.json").write_text(json.dumps({"schema":payload["schema"],"rows":rows,"mesh_count":len(store),"elapsed_s":time.monotonic()-t},indent=2,allow_nan=False))
    print("VIEWER",len(rows),"slots",len(store),"unique geometry buffers",time.monotonic()-t,flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("inputs",type=Path);p.add_argument("out",type=Path);p.add_argument("--subset",action="store_true");a=p.parse_args();build(a.inputs,a.out,a.subset)
