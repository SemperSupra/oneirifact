#!/usr/bin/env python3
"""Observation-only, bounded procedural search on frozen realistic RGB-D fixtures.
Old held views are regression evidence, not fresh population validation.
"""
import argparse,hashlib,heapq,io,json,math,sys,time,zipfile
from pathlib import Path
import numpy as np
from numba import njit
from scipy.ndimage import minimum_filter
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"realistic-observation-v1"))
import observe_fit as o

PINS={"museum":(15692581317,732929,"34d4f05bef1dd77fa1d770fe6c0e7ed2f48c6066a81f7c4886a837a5dec5145b",("mammoth","triceratops")),
"character":(15692965616,691107,"c12c0466e110a99edcfd1e75d430b3d858b1edf9333ca1b49b57b5d9b5f0bc99",("r245-male185flat","r245-female155flat"))}
BUDGETS=(16,32,64,128)
CAP=1020
N=o.N
def sha(x):return hashlib.sha256(x).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def load_views(z,name,tag,angles):
    out=[]
    for i,ang in enumerate(angles):
        root=f"{name}/{tag}-{i}"
        m=np.asarray(Image.open(io.BytesIO(z.read(root+"-mask.png"))).convert("L"))>127
        d=np.load(io.BytesIO(z.read(root+"-depth.npy")),allow_pickle=False)
        assert m.shape==d.shape==(N,N) and np.isfinite(d).all() and (d[m]>0).all() and (d[~m]==0).all()
        out.append({"mask":m,"depth":d,"camera":o.camera(*ang),"rgb":np.asarray(Image.open(io.BytesIO(z.read(root+"-rgb.png"))).convert("RGB"))})
    return out
def primitive(center,radii,R,p=2.,kind="superellipsoid"):
    return {"kind":kind,"center":np.asarray(center,float).tolist(),"radii":np.asarray(radii,float).tolist(),
            "basis":np.asarray(R,float).tolist(),"power":float(p)}
def mesh_part(part):
    center=np.array(part["center"]);r=np.array(part["radii"]);R=np.array(part["basis"]);p=part["power"]
    if center.shape!=(3,) or r.shape!=(3,) or R.shape!=(3,3) or not np.isfinite(np.r_[center,r,R.ravel(),p]).all() or (r<=0).any() or not np.allclose(R.T@R,np.eye(3),atol=1e-6) or np.linalg.det(R)<.999:raise ValueError("invalid primitive")
    if part["kind"]=="box":
        v=np.array([[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]],float)
        f=np.array([[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]],np.int64)
    elif part["kind"]=="superellipsoid" and 2<=p<=4:
        # Radial parameterization of an Lp-ball, with explicit orientation.
        v=[];f=[];lat=12;lon=16
        for row in range(lat+1):
            t=math.pi*row/lat
            for col in range(lon):
                a=2*math.pi*col/lon
                u=np.array([math.sin(t)*math.cos(a),math.cos(t),math.sin(t)*math.sin(a)])
                v.append(u/(np.abs(u)**p).sum()**(1/p))
        for row in range(lat):
            for col in range(lon):
                j=(col+1)%lon;a=row*lon+col;b=row*lon+j;c=(row+1)*lon+col;d=(row+1)*lon+j
                f.extend(((a,b,c),(b,d,c)))
        v=np.array(v);f=np.array(f,np.int64)
    else:raise ValueError("unsupported family")
    return ((v*r)@R.T+center).astype("<f4").astype(float),f
def compile_parts(parts):
    vs=[];fs=[];offset=0
    for part in parts:
        v,f=mesh_part(part);vs.append(v);fs.append(f+offset);offset+=len(v)
    if not vs:raise ValueError("empty candidate")
    return np.concatenate(vs),np.concatenate(fs)
def glb(parts):
    v,f=compile_parts(parts);w=o.rig.Writer()
    pi=w.add(v.astype("<f4").tobytes(),5126,"VEC3",len(v));fi=w.add(f.astype("<u4").tobytes(),5125,"SCALAR",f.size)
    doc={"asset":{"version":"2.0","generator":"Oneirifact original bounded search witness"},"scene":0,"scenes":[{"nodes":[0]}],
         "nodes":[{"mesh":0}],"meshes":[{"primitives":[{"attributes":{"POSITION":pi},"indices":fi,"mode":4}]}],"_views":w.views,"_accessors":w.accessors}
    return o.rig.serialize_glb(doc,w.binary)
def render_depth(v,f,views):
    ans=[]
    for obs in views:
        q=v@obs["camera"].T
        p=np.column_stack((o.MID+o.PIX*q[:,0],o.MID-o.PIX*q[:,1],o.DIST-q[:,2]))
        d,_=o.raster(p,f,N);ans.append(d.ravel())
    return np.concatenate(ans).astype(np.float32)
def targets(views):
    return np.concatenate([np.where(a["mask"],a["depth"],np.inf).ravel() for a in views]).astype(np.float32)
@njit
def px_loss(pred,target):
    if np.isinf(target):return 0. if np.isinf(pred) else 1.25
    if np.isinf(pred):return 1.
    e=pred-target
    return min(1.5,(-6.*e if e<0 else 3.*e))
@njit
def total_loss(pred,target):
    s=0.
    for j in range(len(target)):s+=px_loss(pred[j],target[j])
    return s
@njit
def gain(cur,target,ix,z):
    s=0.
    for j in range(len(ix)):
        k=ix[j]
        if z[j]<cur[k]:s+=px_loss(cur[k],target[k])-px_loss(z[j],target[k])
    return s
def combine(cur,rec):
    ix,z=rec;cur[ix]=np.minimum(cur[ix],z)
def pca(q):
    _,v=np.linalg.eigh((q-q.mean(0)).T@(q-q.mean(0)))
    R=v[:,::-1].copy()
    for i in range(3):
        j=np.argmax(abs(R[:,i]))
        if R[j,i]<0:R[:,i]*=-1
    if np.linalg.det(R)<0:R[:,-1]*=-1
    return R
def hierarchy(points):
    # Allocate subdivision by weighted scatter, not a uniform equal-part grid.
    nodes=[points];leaves={0};splits=0
    def spread(q):return float(((q-q.mean(0))**2).sum())
    scores={0:spread(points)}
    while len(leaves)<128:
        valid=[i for i in leaves if len(nodes[i])>=40]
        if not valid:break
        i=max(valid,key=lambda j:(scores[j],-j));q=nodes[i];R=pca(q)
        order=np.argsort(q@R[:,0],kind="stable");a,b=np.array_split(q[order],2)
        leaves.remove(i);scores.pop(i);j=len(nodes);nodes.extend([a,b]);leaves.update((j,j+1));scores[j]=spread(a);scores[j+1]=spread(b);splits+=1
    assert len(nodes)<=255
    return nodes,splits
def fit_local(q,R,p,s):
    u=q@R;lo,hi=np.quantile(u,[.025,.975],axis=0);center=(lo+hi)/2
    r=np.maximum((hi-lo)/2,.009)
    norm=(np.abs((u-center)/r)**p).sum(1)**(1/p)
    r*=np.clip(np.quantile(norm,.85),.80,1.40)*s
    return primitive(center@R.T,r,R,p)
def candidate_pool(nodes,mode):
    pool=[]
    for q in nodes:
        R=pca(q)
        options=[(np.eye(3),2.,s) for s in (.80,.95,1.10,1.25)] if mode=="axis" else [(np.eye(3),2.,.95),(R,2.,.95),(R,4.,.95),(R,2.,1.15)]
        for r,p,s in options:pool.append(fit_local(q,r,p,s))
    assert len(pool)<=CAP
    return pool
def library_search(views,mode):
    pts=np.concatenate([o.lift(v) for v in views]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),24000),dtype=int)]
    nodes,splits=hierarchy(pts);pool=candidate_pool(nodes,mode)
    t=targets(views);den=int(np.isfinite(t).sum());cache=[]
    for part in pool:
        v,f=mesh_part(part);d=render_depth(v,f,views);idx=np.flatnonzero(np.isfinite(d)).astype(np.int32);cache.append((idx,d[idx]))
    cur=np.full_like(t,np.inf);chosen=[];remaining=set(range(len(pool)));snap={};trace=[];evaluations=0
    for budget in BUDGETS:
        while len(chosen)<budget and remaining:
            g,i=max(((gain(cur,t,*cache[i]),-i) for i in remaining));i=-i;evaluations+=len(remaining)
            if g<=1e-8:break
            old=total_loss(cur,t);chosen.append(i);remaining.remove(i);combine(cur,cache[i]);new=total_loss(cur,t)
            assert new<=old+1e-6
            trace.append({"parts":len(chosen),"objective":new/den,"gain":g/den})
        snap[str(budget)]=[pool[i] for i in chosen]
    assert chosen
    info={"pool_candidates":len(pool),"cached_candidate_rasters":len(pool)*len(views),"hierarchy_splits":splits,"objective_candidate_evaluations":evaluations,"greedy_trace":trace}
    if mode=="mixed":
        # Separate one-sweep local rewrite at the matched 32-part budget.
        # Evaluate replacing each existing part against cached ray evidence.
        ids=chosen[:min(32,len(chosen))];before=ids.copy();base=np.full_like(t,np.inf)
        for i in ids:combine(base,cache[i])
        startloss=total_loss(base,t);calls=0;edits=0
        for slot in range(len(ids)):
            oldid=ids[slot];other=set(ids)-{oldid};rest=np.full_like(t,np.inf)
            for i in other:combine(rest,cache[i])
            g,neg=max((gain(rest,t,*cache[i]),-i) for i in range(len(pool)) if i not in other);calls+=len(pool)-len(other);best=-neg
            if g>gain(rest,t,*cache[oldid])+1e-8:ids[slot]=best;edits+=1
        finish=np.full_like(t,np.inf)
        for i in ids:combine(finish,cache[i])
        end=total_loss(finish,t);assert end<=startloss+1e-6
        snap["32-rewrite"]=[pool[i] for i in ids]
        info["rewrite"]={"objective_before":startloss/den,"objective_after":end/den,"accepted_replacements":edits,"objective_candidate_evaluations":calls,"parts":len(ids)}
    return snap,info

def possible_grid(views,n=64):
    origin=-.95;step=1.90/n
    grid=np.stack(np.meshgrid(*[origin+(np.arange(n)+.5)*step]*3,indexing="ij"),axis=-1).reshape(-1,3)
    ok=np.ones(len(grid),bool)
    # Conservative 1-pixel dilation and half-cell-diagonal depth margin.
    for obs in views:
        q=grid@obs["camera"].T
        x=np.floor(o.MID+o.PIX*q[:,0]).astype(int);y=np.floor(o.MID-o.PIX*q[:,1]).astype(int)
        inside=(x>=0)&(x<N)&(y>=0)&(y<N)
        d=minimum_filter(np.where(obs["mask"],obs["depth"],np.inf),size=3,mode="constant",cval=np.inf)
        z=np.full(len(grid),np.inf);z[inside]=d[y[inside],x[inside]]
        ok&=inside&np.isfinite(z)&(o.DIST-q[:,2]>=z-math.sqrt(3)*step/2)
    return np.argwhere(ok.reshape(n,n,n)),origin,step
def bounds(q):return q.min(0),q.max(0)
def vol(lo,hi):return int(np.prod(hi-lo+1))
def best_cut(q):
    lo,hi=bounds(q);whole=vol(lo,hi);best=None;tests=0
    if len(q)<2:return None,tests
    for axis in range(3):
        order=np.argsort(q[:,axis],kind="stable");r=q[order];cuts=np.flatnonzero(r[1:,axis]!=r[:-1,axis])
        if not len(cuts):continue
        lmin=np.minimum.accumulate(r,axis=0);lmax=np.maximum.accumulate(r,axis=0)
        rmin=np.minimum.accumulate(r[::-1],axis=0)[::-1];rmax=np.maximum.accumulate(r[::-1],axis=0)[::-1]
        lv=np.prod(lmax[cuts]-lmin[cuts]+1,axis=1);rv=np.prod(rmax[cuts+1]-rmin[cuts+1]+1,axis=1)
        gains=whole-lv-rv;tests+=len(cuts)
        # Deterministic tie break favors a balanced split.
        j=max(range(len(cuts)),key=lambda i:(int(gains[i]),-abs(2*(int(cuts[i])+1)-len(q)),-int(cuts[i])))
        gainv=int(gains[j]);cut=int(cuts[j])+1;rank=(gainv,-abs(2*cut-len(q)),-axis)
        if best is None or rank>best[0]:best=(rank,r[:cut].copy(),r[cut:].copy())
    return best,tests
def carve_search(views):
    q,origin,step=possible_grid(views);assert len(q)>0
    leaves={0:q};heap=[];seq=1;checks=0
    def enqueue(i,rows):
        nonlocal checks
        b,n=best_cut(rows);checks+=n
        if b is not None:heapq.heappush(heap,(-b[0][0],b[0][1]*-1,i,b[1],b[2]))
    enqueue(0,q);snap={};trace=[]
    for budget in BUDGETS:
        while len(leaves)<budget and heap:
            negg,_,i,a,b=heapq.heappop(heap)
            if -negg<=0:break
            del leaves[i]
            for r in (a,b):leaves[seq]=r;enqueue(seq,r);seq+=1
        parts=[];cover=0
        for _,rows in sorted(leaves.items()):
            lo,hi=bounds(rows);cover+=vol(lo,hi)
            center=origin+(lo+hi+1)*step/2;radii=(hi-lo+1)*step/2
            parts.append(primitive(center,radii,np.eye(3),2.,"box"))
        assert cover>=len(q)
        snap[str(budget)]=parts;trace.append({"budget":budget,"parts":len(parts),"compatible_cells_covered":len(q),"box_cells":cover,"compatibility_proxy_iou":len(q)/cover})
    return snap,{"grid":64,"possible_cells":len(q),"cell_width":step,"cut_candidates_evaluated":checks,"trace":trace,
        "interpretation":"outer compatibility hypothesis; unseen cells NOT proven occupied, no metric or watertight solid claim"}

def summarize(views,parts):
    v,f=compile_parts(parts);t=targets(views);pred=render_depth(v,f,views);fg=np.isfinite(t);pf=np.isfinite(pred);both=fg&pf;union=fg|pf
    n=int(fg.sum());early=both&(pred<t-.025)
    return {"parts":len(parts),"triangles":len(f),"objective":float(total_loss(pred,t)/max(1,n)),"silhouette_iou":float(both.sum()/max(1,union.sum())),
        "missing_fraction":float((fg&~pf).sum()/max(1,n)),"false_positive_fraction":float((~fg&pf).sum()/max(1,n)),
        "early_surface_fraction":float(early.sum()/max(1,n)),
        "overlap_depth_mae":float(np.abs(t[both]-pred[both]).mean()) if both.any() else None}
def held_score(views,v,f):
    rr=[o.render(v,f,a["camera"]) for a in views];rows=[o.compare(a,b) for a,b in zip(views,rr)]
    return {"mean_held_silhouette_iou":float(np.mean([r["silhouette_iou"] for r in rows])),
      "mean_overlap_depth_mae_normalized_units":float(np.mean([r["overlap_depth_mae_normalized_units"] for r in rows if r["overlap_depth_mae_normalized_units"] is not None])) if any(r["overlap_depth_mae_normalized_units"] is not None for r in rows) else None,"views":rows},rr
def review(out,held,baseline,rows):
    cols=[("Held reference",held),("Original 32",baseline)]+rows
    canvas=Image.new("RGB",(N*len(cols),28+N*len(held)),"white");d=ImageDraw.Draw(canvas)
    for i,(label,rr) in enumerate(cols):
        d.text((i*N+3,7),label,fill="black")
        for j,r in enumerate(rr):canvas.paste(Image.fromarray(r["rgb"]),(N*i,28+N*j))
    canvas.save(out/"review.png")
def run_case(z,name,algorithm,out):
    out.mkdir();start=time.monotonic();prior=json.loads(z.read(name+"/report.json"));cam=prior["camera"]
    assert cam["pixels"]==N and cam["distance"]==o.DIST and cam["pixels_per_normalized_unit"]==o.PIX
    obs=load_views(z,name,"observed",cam["train"]);solutions={};infos={}
    modes=("axis","mixed") if algorithm=="library" else ("carve",)
    for mode in modes:
        t=time.monotonic();s,info=library_search(obs,mode) if mode!="carve" else carve_search(obs);info["seconds"]=time.monotonic()-t
        infos[mode]=info
        for budget,parts in s.items():solutions[mode+"-"+budget]=parts
    # Freeze all outputs before reading held images or previous baseline scores.
    frozen={};observed={}
    for tag,parts in solutions.items():
        rec={"schema":"oneirifact.public-rdte.parametric-search/v1","parts":parts,"unknown_hidden_geometry":True,"not_native_graph":True,"surface_union":"opaque proxy; no exact Boolean solid claim"}
        write(out/(tag+"-recipe.json"),rec);b=glb(parts);(out/(tag+"-candidate.glb")).write_bytes(b)
        reload=json.loads((out/(tag+"-recipe.json")).read_text())["parts"];assert b==glb(reload)
        frozen[tag]={"recipe_sha256":sha((out/(tag+"-recipe.json")).read_bytes()),"candidate_sha256":sha(b),"recipe_bytes":(out/(tag+"-recipe.json")).stat().st_size,"parts":len(parts)}
        observed[tag]=summarize(obs,parts)
    write(out/"frozen-candidates.json",frozen)
    held=load_views(z,name,"held",cam["held"])
    b=z.read(name+"/four-candidate.glb");doc,raw=o.static.parse_glb(b);bv,bf=o.static.mesh_arrays(doc,raw)
    baseline,br=held_score(held,np.array(bv,float),np.array(bf,np.int64).reshape(-1,3))
    assert abs(baseline["mean_held_silhouette_iou"]-prior["metrics"]["four"]["mean_held_silhouette_iou"])<1e-9
    scores={};panels=[]
    for tag,parts in solutions.items():
        v,f=compile_parts(parts);s,r=held_score(held,v,f);scores[tag]={"observed":observed[tag],"held":s,**frozen[tag]}
        if tag.endswith("-32") or tag.endswith("-128") or tag.endswith("-rewrite"):panels.append((tag,r))
    review(out,held,br,panels)
    # Independent parametric edit; not a new selected candidate or test tuning.
    tag="mixed-32-rewrite" if algorithm=="library" else "carve-32";parts=json.loads(json.dumps(solutions[tag]));parts[0]["radii"][0]*=1.1
    edited=glb(parts);assert sha(edited)!=frozen[tag]["candidate_sha256"];(out/"edited-example.glb").write_bytes(edited)
    report={"scope":"historical realistic reference regression; known synthetic cameras/depth, not real-image inference or anatomical fidelity",
        "subject":name,"algorithm":algorithm,"original_baseline":baseline,"solver_stats":infos,"results":scores,"identity":prior["identity"],
        "freeze_sha256":sha((out/"frozen-candidates.json").read_bytes()),"gates":{"baseline_exact_replay":True,"source_not_copied":True,"frozen_before_held_view_read":True,"recipe_replay":True,"edit_changes_geometry":True},
        "seconds":time.monotonic()-start,"source_sha256":sha(Path(__file__).read_bytes())}
    write(out/"report.json",report)
    print(json.dumps({"subject":name,"algorithm":algorithm,"baseline":baseline["mean_held_silhouette_iou"],"results":{k:{"parts":v["parts"],"held_iou":v["held"]["mean_held_silhouette_iou"],"observed_objective":v["observed"]["objective"]} for k,v in scores.items()},"solver_seconds":{k:v["seconds"] for k,v in infos.items()}},sort_keys=True),flush=True)

def controls():
    o.control()
    assert px_loss(np.inf,1.)==1 and px_loss(1.,np.inf)==1.25 and px_loss(1.,1.)==0
    assert px_loss(.9,1.)>px_loss(1.1,1.)
    # Exact disjoint boxes and non-overlap cut accounting.
    q=np.array([[0,0,0],[1,0,0],[4,0,0],[5,0,0]])
    b,n=best_cut(q);assert b[0][0]==2 and len(b[1])+len(b[2])==4 and n>0
    p=primitive([0,0,0],[.2,.3,.1],np.eye(3),2.,"box")
    v,f=mesh_part(p);assert len(v)==8 and len(f)==12
    t=np.array([1.,np.inf],np.float32);cur=np.full_like(t,np.inf);ix=np.array([0],np.int32);z=np.array([1.],np.float32)
    assert gain(cur,t,ix,z)==1
    return {"raster_depth_controls":True,"free_space_loss":True,"cut_gain":True,"cached_gain":True}
def main():
    p=argparse.ArgumentParser();p.add_argument("--archive",required=True,type=Path);p.add_argument("--group",choices=list(PINS),required=True);p.add_argument("--algorithm",choices=("library","carve"),required=True);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    aid,size,digest,names=PINS[a.group];raw=a.archive.read_bytes()
    assert len(raw)==size and sha(raw)==digest
    assert sha(Path(o.__file__).read_bytes())=="61803437865ad3978404d5d1edc710329d05673af361acca79d932f98c8cb48b"
    a.out.mkdir(parents=True,exist_ok=False);write(a.out/"controls.json",controls())
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
        assert z.read("source-commit.txt").decode().strip()=="b288ba897598e175c75354f636cc8a366f0f86f2"
        for name in names:run_case(z,name,a.algorithm,a.out/name)
    write(a.out/"source-archive.json",{"artifact":aid,"sha256":digest,"bytes":size,"algorithm":a.algorithm,"group":a.group,"scope":"prior held views reused for regression; no new model training or native promotion"})
if __name__=="__main__":main()
