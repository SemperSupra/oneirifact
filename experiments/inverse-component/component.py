"""Original synthetic observed-slice inverse synthesis; not native Foundry.
Complete target topology is consulted only after all choices are frozen.
All methods use the same observed binary lattice; no hidden slices used to fit.
"""
import sys,json,time,resource,hashlib
from pathlib import Path
import numpy as np
from scipy.ndimage import label,binary_fill_holes,distance_transform_edt,map_coordinates
from scipy.optimize import least_squares
from PIL import Image,ImageDraw
from skimage.measure import find_contours,marching_cubes
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-domain"))
import domain as prior
old=prior.old;base=prior.base
Q=np.linspace(-1.05,1.05,42); STEP=Q[1]-Q[0]
Z=np.linspace(-1,1,25); OBS=Z[np.abs(Z)>=.25-1e-9]
XY=np.stack(np.meshgrid(Q,Q,indexing="ij"),-1)
PIN="b726dec64c424473c26ea5316b49eadc8d27550e2a9257f7cec021c42971dd32"
REG={
"shifted-bore":{"reference":[{"combine":"root","primitive":{"op":"box","center":[.03,.14,.02],"dims":[1.46,1.58,1.16]}},{"combine":"difference","primitive":{"op":"cylinder","center":[.19,-.17,0.],"dims":[.28,2.15]}}],"selected":[{"combine":"root","primitive":{"op":"box","center":[0.,0.,0.],"dims":[1.4,1.1,1.]}},{"combine":"union","primitive":{"op":"cylinder","center":[0.,0.,0.],"dims":[.75,1.2]}},{"combine":"union","primitive":{"op":"box","center":[0.,0.,0.],"dims":[1.2,1.2,1.2]}}]},
"clipped-round":{"reference":[{"combine":"root","primitive":{"op":"sphere","center":[0.,.09,0.],"dims":[.91]}},{"combine":"intersection","primitive":{"op":"box","center":[.06,.08,.15],"dims":[1.52,1.75,.99]}}],"selected":[{"combine":"root","primitive":{"op":"box","center":[-.01505216747855926,.0561725739976565,.15088280246403757],"dims":[1.3623208565689795,1.1526765793737193,.9534876183208361]}},{"combine":"union","primitive":{"op":"cylinder","center":[.0521426451420962,-.022634140847354645,.06676844770243061],"dims":[.7693784887393336,.8104335195635246]}}]}}
def superfield(x,y,cx,cy,a,b,p):
    return ((np.abs((x-cx)/a)**p+np.abs((y-cy)/b)**p)**(1/p)-1)*np.minimum(a,b)
def truth(name,pts):
    x,y,z=pts.T
    if name=="tapered-bore":
        f=superfield(x,y,.07+.13*z,-.07+.10*z,.65-.12*z,.53+.10*z,4.6)
        h=superfield(x,y,.12+.09*z,-.09-.08*z,.19+.045*z,.23,2.)
        return np.maximum(np.maximum(f,-h),np.maximum(-.71-z,z-.79))
    if name=="separate-variable-lobes":
        a=superfield(x,y,-.48+.05*z,-.03,.30+.05*z,.39-.075*z,2.5)
        b=superfield(x,y,.46+.07*z,.11-.13*z,.31-.075*z,.27+.08*z,3.2)
        return np.maximum(np.minimum(a,b),np.maximum(-.79-z,z-.71))
    if name=="notched-profile":
        a=superfield(x,y,-.09+.09*z,.04,.59-.08*z,.45+.11*z,2.4)
        b=superfield(x,y,.37+.06*z,.28-.06*z,.24,.19+.035*z,2.)
        c=superfield(x,y,-.51,.04+.09*z,.19,.17,2.)
        return np.maximum(np.maximum(np.minimum(a,b),-c),np.maximum(-.71-z,z-.79))
    raise ValueError(name)
NAMES=["tapered-bore","separate-variable-lobes","notched-profile"]
def plane_points(z):
    return np.column_stack([XY.reshape(-1,2),np.full(XY.size//2,z)])
def components(mask):
    labs,n=label(mask)
    result=[]
    for j in range(1,n+1):
        m=labs==j
        if m.sum()<6:continue
        fill=binary_fill_holes(m);holes,h=label(fill&~m)
        neg=[holes==k for k in range(1,h+1) if (holes==k).sum()>=4]
        result.append((m,fill,neg))
    return sorted(result,key=lambda a:float(np.mean(np.where(a[0])[0])))
def signature(mask):
    parts=components(mask)
    return [len(parts),sorted(len(c[2]) for c in parts)]
def fit_mask(m):
    contours=find_contours(m.astype(float),.5)
    c=max(contours,key=len);xy=np.interp(c,np.arange(len(Q)),Q)
    lo,hi=xy.min(axis=0),xy.max(axis=0)
    guess=np.r_[(lo+hi)/2,np.maximum((hi-lo)/2,.06),2.5]
    def loss(v):
        return superfield(xy[:,0],xy[:,1],*v)
    opt=least_squares(loss,guess,bounds=([-.95,-.95,.025,.025,1.4],[.95,.95,1.1,1.1,8.]),max_nfev=80)
    return opt.x.tolist()
def discover(masks):
    sections=[components(m) for m in masks];counts=[len(s) for s in sections]
    k=max(counts);tracks=[]
    # This bounded experiment covers non-crossing, consistently ordered tracks.
    # Reject branching/partial disappearance rather than silently associate.
    active=[i for i,s in enumerate(sections) if s]
    if not active or any(counts[i]!=k for i in active):raise ValueError("ambiguous component association")
    for j in range(k):
        holes=[len(sections[i][j][2]) for i in active]
        if len(set(holes))!=1:raise ValueError("ambiguous cavity association")
        frames=[]
        for i in active:
            _,outer,neg=sections[i][j]
            frames.append({"z":float(OBS[i]),"outer":fit_mask(outer),"holes":[fit_mask(h) for h in sorted(neg,key=lambda h:np.mean(np.where(h)[0]))]})
        start,end=active[0],active[-1]
        caplo=float((OBS[start-1]+OBS[start])/2) if start else float(OBS[start])
        caphi=float((OBS[end+1]+OBS[end])/2) if end+1<len(OBS) else float(OBS[end])
        tracks.append({"caps":[caplo,caphi],"frames":frames})
    return tracks,{"observed_section_signatures":[signature(m) for m in masks],"tracks":k,"association":"ordered x; no observed births, crossings or cavity count changes supported"}
def profile_params(frames,kind,key,hole=None):
    zz=np.array([f["z"] for f in frames]);aa=np.array([f[key] if hole is None else f[key][hole] for f in frames])
    if kind=="sweep":return zz,np.repeat(np.median(aa,axis=0)[None,:],len(zz),axis=0)
    if kind=="linear-loft":
        vals=np.column_stack([np.polyval(np.polyfit(zz,aa[:,i],1),zz) for i in range(5)])
        vals[:,2:4]=np.clip(vals[:,2:4],.025,1.1);vals[:,4]=np.clip(vals[:,4],1.4,8.)
        return zz,vals
    return zz,aa
def prepare(tracks,kind):
    out=[]
    for tr in tracks:
        zz,a=profile_params(tr["frames"],kind,"outer")
        holes=[profile_params(tr["frames"],kind,"holes",i)[1].tolist() for i in range(len(tr["frames"][0]["holes"]))]
        out.append({"z":zz.tolist(),"outer":a.tolist(),"holes":holes,"caps":tr["caps"]})
    return out
def profile_eval(program,pts,caps=True):
    x,y,z=pts.T;f=np.full(len(pts),np.inf)
    for tr in program:
        def param(a):
            a=np.asarray(a)
            return [np.interp(z,tr["z"],a[:,i]) for i in range(5)]
        g=superfield(x,y,*param(tr["outer"]))
        for h in tr["holes"]:g=np.maximum(g,-superfield(x,y,*param(h)))
        if caps:g=np.maximum(g,np.maximum(tr["caps"][0]-z,z-tr["caps"][1]))
        f=np.minimum(f,g)
    return f
def residual_grid(program,masks):
    planes=[]
    for z,m in zip(OBS,masks):
        if not m.any():planes.append(np.zeros_like(m,dtype=float));continue
        signed=(distance_transform_edt(~m)-distance_transform_edt(m))*STEP
        signed-=np.sign(signed)*STEP/2
        f=profile_eval(program,plane_points(z),False).reshape(m.shape)
        correction=np.clip(signed-f,-.14,.14)*np.clip(1-np.abs(f)/.20,0,1)
        planes.append(correction)
    return np.stack(planes)
def hybrid_eval(program,res,pts):
    x,y,z=pts.T
    ind=np.vstack([np.interp(z,OBS,np.arange(len(OBS))),(x-Q[0])/STEP,(y-Q[0])/STEP])
    f=profile_eval(program,pts,False)+map_coordinates(res,ind,order=1,mode="constant",cval=0.)
    cap=np.min(np.stack([np.maximum(t["caps"][0]-z,z-t["caps"][1]) for t in program]),axis=0)
    return np.maximum(f,cap)
def sampled_residual_grid(masks):
    # Explicit geometry-only fallback when section associations are ambiguous.
    # Retain measured binary samples and a reproducible approximate signed field.
    planes=[]
    for m in masks:
        if not m.any():planes.append(np.full(m.shape,.15));continue
        signed=(distance_transform_edt(~m)-distance_transform_edt(m))*STEP
        signed-=np.sign(signed)*STEP/2
        planes.append(signed)
    return np.stack(planes)
def sampled_residual_eval(res,pts):
    x,y,z=pts.T
    ind=np.vstack([np.interp(z,OBS,np.arange(len(OBS))),(x-Q[0])/STEP,(y-Q[0])/STEP])
    f=map_coordinates(res,ind,order=1,mode="constant",cval=.15)
    return np.maximum(f,np.abs(z)-1.)
def metrics(field,pts,y):
    q=field(pts)<0
    return {"iou":old.score(q,y),"precision":float((q&y).sum()/max(q.sum(),1)),"recall":float((q&y).sum()/max(y.sum(),1))}
def grid(field,n):
    q=np.linspace(-1.15,1.15,n)
    pts=np.stack(np.meshgrid(q,q,q,indexing="ij"),-1).reshape(-1,3)
    return field(pts).reshape((n,n,n))
def topo(field):return [old.topo(grid(field,n)<0) for n in (32,64)]
def mesh(field,n):
    a=grid(field,n)
    if not a.min()<0<a.max():raise ValueError("empty")
    if min(a[0].min(),a[-1].min(),a[:,0].min(),a[:,-1].min(),a[:,:,0].min(),a[:,:,-1].min())<=0:raise ValueError("boundary occupied")
    v,f,_,_=marching_cubes(a,0,spacing=(2.3/(n-1),)*3,allow_degenerate=False);v-=1.15
    ed=np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1);_,c=np.unique(ed,axis=0,return_counts=True)
    return v,f,{"vertices":len(v),"triangles":len(f),"boundary_edges":int((c==1).sum()),"nonmanifold_edges":int((c>2).sum()),"euler":len(v)-len(c)+len(f),"max_abs_vertex":float(np.max(np.abs(v)))}
def agreement(field,masks):
    return float(np.mean([signature(field(plane_points(z)).reshape(m.shape)<0)==signature(m) for z,m in zip(OBS,masks)]))
def random_points(rng,n,held):
    p=rng.uniform(-1.05,1.05,(n,3))
    p[:,2]=rng.uniform(-.25,.25,n) if held else rng.choice([-1.,1.],n)*rng.uniform(.25,1.05,n)
    return p
def section_tile(field,target):
    q=np.linspace(-1.05,1.05,160);x,y=np.meshgrid(q,q);pts=np.column_stack([x.ravel(),y.ravel(),np.zeros(x.size)])
    a=(field(pts)<0).reshape(x.shape);b=(target(pts)<0).reshape(x.shape)
    rgb=np.zeros((160,160,3),np.uint8);rgb[:]=[23,35,47];rgb[a&b]=[145,205,218];rgb[a&~b]=[230,111,75];rgb[b&~a]=[244,210,106]
    return Image.fromarray(rgb)
def run(out):
    t=time.monotonic();out.mkdir(parents=True,exist_ok=False);rng=np.random.default_rng(291130)
    va=random_points(rng,18000,False);te=random_points(rng,50000,True)
    coords=np.concatenate([plane_points(z) for z in OBS]);pool=prior.prev.library()
    regs={k:{**v,"reference_topology":base.topology(v["reference"]),"selected_topology":base.topology(v["selected"])} for k,v in REG.items()}
    (out/"immutable-regressions.json").write_text(json.dumps({"archive_sha256":PIN,"cases":regs},indent=2))
    tags=["reference","csg","sweep","linear-loft","piecewise-loft","hybrid"]
    canvas=Image.new("RGB",(155+180*len(tags),40+535*len(NAMES)),"#17232f");d=ImageDraw.Draw(canvas)
    d.text((8,8),"Observed sections only | actual meshes (two views), hidden z=0 mismatch (cyan overlap / orange excess / yellow missing)",fill="white")
    rows=[]
    for idx,name in enumerate(NAMES):
        target=lambda p:truth(name,p)
        masks=np.stack([target(plane_points(z)).reshape(XY.shape[:2])<0 for z in OBS])
        y=masks.ravel();yv=target(va)<0
        # Same labeled lattice for all families. CSG grammar and refinement are unchanged.
        a=old.search(coords,y,pool,1,1);b=old.search(coords,y,pool,8,2);c=old.search(coords,y,pool,8,3)
        csg={"single":a,"two":b,"beam":c,"single-refine":old.refine(a,coords,y),"two-refine":old.refine(b,coords,y),"beam-refine":old.refine(c,coords,y)}
        fields={k:(lambda p,v=v:old.eval_program(v,p)) for k,v in csg.items()}
        csgval={k:metrics(f,va,yv) for k,f in fields.items()}
        csgpick=max(csg,key=lambda k:(csgval[k]["iou"],-len(csg[k]),k))
        try:
            tracks,seg=discover(masks)
        except ValueError as exc:
            tracks=[]
            seg={"status":"HELD_AMBIGUOUS_ASSOCIATION","reason":str(exc),"observed_section_signatures":[signature(m) for m in masks],"tracks":None}
        profiles={k:prepare(tracks,k) for k in ("sweep","linear-loft","piecewise-loft")} if tracks else {}
        if tracks:
            res=residual_grid(profiles["piecewise-loft"],masks)
            mode="localized_profile_correction"
            candidates={"csg":fields[csgpick],**{k:(lambda p,v=v:profile_eval(v,p)) for k,v in profiles.items()},"hybrid":lambda p:hybrid_eval(profiles["piecewise-loft"],res,p)}
        else:
            res=sampled_residual_grid(masks)
            mode="sampled_signed_field_geometry_only"
            candidates={"csg":fields[csgpick],"sampled-residual":lambda p:sampled_residual_eval(res,p)}
        np.savez_compressed(out/f"{name}-residual.npz",z=OBS,q=Q,correction=res,observed_masks=masks)
        validation={k:metrics(f,va,yv) for k,f in candidates.items()}
        observed={k:agreement(f,masks) for k,f in candidates.items()}
        eligible=[k for k in candidates if observed[k]>=.85]
        chosen=max(eligible,key=lambda k:(validation[k]["iou"],k)) if eligible else None
        frozen={"fixture":name,"segmentation":seg,"tracks":tracks,"profiles":profiles,"csg_candidates":csg,"csg_validation":csgval,"selected_csg":csgpick,"validation":validation,"observed_topology_agreement":observed,"chosen_before_test":chosen,"residual_file":f"{name}-residual.npz","residual_mode":mode}
        fp=out/f"{name}-frozen.json";fp.write_text(json.dumps(frozen,indent=2))
        # First use of complete-object topology and unseen central slab labels.
        yt=target(te)<0;reference_topology=topo(target)
        test={k:metrics(f,te,yt) for k,f in candidates.items()}
        candidate_topology={k:topo(f) for k,f in candidates.items()}
        meshrows={};allf={"reference":target,**candidates}
        for j,tag in enumerate(tags):
            left=155+180*j;top=40+535*idx
            if tag=="hybrid" and "sampled-residual" in allf:tag="sampled-residual"
            if tag not in allf:
                d.text((left+8,top+80),"HELD: ambiguous\\nsection association",fill="white");continue
            f=allf[tag]
            try:
                v,tri,m=mesh(f,64);v32,tri32,m32=mesh(f,32)
                base.export(out/f"{name}-{tag}-64.obj",v,tri);base.export(out/f"{name}-{tag}-32.obj",v32,tri32)
                canvas.paste(base.render(v,tri,(.56,.34)),(left,top));canvas.paste(base.render(v,tri,(2.1,.70)),(left,top+171))
                meshrows[tag]={"grid64":m,"grid32":m32}
            except ValueError as exc:meshrows[tag]={"status":"HELD_MESH","reason":str(exc)}
            canvas.paste(section_tile(f,target),(left+10,top+343))
            score=1. if tag=="reference" else test[tag]["iou"]
            d.text((left+3,top+506),tag+" IoU "+format(score,".4f"),fill="white")
        d.text((5,top+25),name+"\nobserved tracks "+str(seg["tracks"])+"\nselected "+str(chosen),fill="white")
        qualification={}
        for k,f in candidates.items():
            m=meshrows[k];clean=all(m.get("grid"+str(n),{}).get("boundary_edges")==0 and m.get("grid"+str(n),{}).get("nonmanifold_edges")==0 and m.get("grid"+str(n),{}).get("max_abs_vertex",99)<=1. for n in (32,64))
            qualification[k]=bool(candidate_topology[k]==reference_topology and observed[k]>=.85 and clean and test[k]["iou"]>=.95)
        row={"fixture":name,"chosen":chosen,"csg_selected":csgpick,"observed_topology_agreement":observed,"validation":validation,"heldout":test,"reference_topology":reference_topology,"candidate_topology":candidate_topology,"qualification":qualification,"procedural_admission":{k:bool(v and k!="sampled-residual") for k,v in qualification.items()},"segmentation_status":seg.get("status","TRACKED"),"mesh":meshrows,"frozen_sha256":hashlib.sha256(fp.read_bytes()).hexdigest()}
        rows.append(row);(out/f"{name}-result.json").write_text(json.dumps(row,indent=2))
    canvas.save(out/"comparison.png")
    receipt={"schema":"oneirifact.inverse-component/v1","scope":"original synthetic axis-aligned slice observations, no target topology until after selection; not real scans or native Foundry","seed":291130,"observed_z":OBS.tolist(),"train_points":len(coords),"validation":len(va),"heldout":len(te),"holdout":"abs(z)<.25; training endpoints at +/- .25 if present","selection":"observed section agreement >=.85 then validation IoU; ties by name; CSG best observed-validation","baseline_artifact_sha256":PIN,"regression":"exact frozen PR147 programs; topology diagnostic only","residual":"sampled EDT discrepancy clipped +/- .14 with .20 band and trilinear interpolation, no hidden samples; approximate field not exact signed distance","ambiguous_association_fallback":"direct observed signed-field interpolation, geometry-only even if geometry gate passes; no invented stable cavity IDs","mesh_containment":"finite mesh vertex check only, not proof for nonlinear loft","results":rows,"elapsed_s":time.monotonic()-t,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2))
    print("COMPONENT_RESULT",json.dumps({"elapsed_s":receipt["elapsed_s"],"peak_rss_kib":receipt["peak_rss_kib"],"results":[{"fixture":r["fixture"],"chosen":r["chosen"],"heldout":{k:round(v["iou"],5) for k,v in r["heldout"].items()},"qualification":r["qualification"]} for r in rows]}))
if __name__=="__main__":run(Path(sys.argv[1]))
