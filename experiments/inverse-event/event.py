"""Original synthetic event-graph reconstruction, not private Foundry.
Observed slices only; no complete topology or blind slab labels until selection frozen.
Graph interpolation is geometry research, not a proven procedural topology program.
"""
import sys,json,time,resource,hashlib
from pathlib import Path
import numpy as np
from scipy.ndimage import label,binary_fill_holes,distance_transform_edt,map_coordinates
from scipy.spatial import cKDTree
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-component"))
import component as prev
old=prev.old;base=prev.base
Q=prev.Q;OBS=prev.OBS;XY=prev.XY;STEP=prev.STEP
FINE=np.linspace(-1.,1.,97)
NAMES=["branching-neck","cavity-opening","rotating-lobes"]
PIN="b52781fe13dbbbe070b33320fa3fbe3d11b3f337dc83d386ca5bec86f1dbe05f"
def ellipse(x,y,cx,cy,a,b,angle=0):
    u=x-cx;v=y-cy;c=np.cos(angle);s=np.sin(angle)
    return (np.sqrt(((c*u+s*v)/a)**2+((-s*u+c*v)/b)**2)-1)*np.minimum(a,b)
def truth(name,p):
    x,y,z=p.T
    if name=="branching-neck":
        # Two circular profiles overlap at low z, separate at high z.
        d=.16+.26*(z+.8)/1.6
        a=ellipse(x,y,-d,.03+.08*z,.295,.35)
        b=ellipse(x,y,d,-.03-.03*z,.31,.30)
        f=np.minimum(a,b);lo,hi=-.79,.79
    elif name=="cavity-opening":
        outer=ellipse(x,y,.02,.015,.73,.59,.12)
        hole=ellipse(x,y,.26+.56*z,.07-.13*z,.24,.19,.2)
        f=np.maximum(outer,-hole);lo,hi=-.79,.79
    elif name=="rotating-lobes":
        theta=1.65*z+.30;d=.49
        a=ellipse(x,y,-d*np.cos(theta),-d*np.sin(theta),.26,.18,theta+.42)
        b=ellipse(x,y,d*np.cos(theta),d*np.sin(theta),.24,.29,theta-.22)
        f=np.minimum(a,b);lo,hi=-.79,.79
    else:raise ValueError(name)
    return np.maximum(f,np.maximum(lo-z,z-hi))
def signed(m):
    if not m.any():return np.full(m.shape,.20)
    f=(distance_transform_edt(~m)-distance_transform_edt(m))*STEP
    return f-np.sign(f)*STEP/2
def nodes(m):
    labs,n=label(m);out=[]
    for i in range(1,n+1):
        region=labs==i
        if region.sum()<4:continue
        ij=np.argwhere(region);coords=Q[ij];c=coords.mean(axis=0)
        cov=(coords-c).T@(coords-c)/len(coords)
        vals,vec=np.linalg.eigh(cov);axis=vec[:,1]
        out.append({"mask":region,"center":c,"area":int(region.sum()),"angle":float(np.arctan2(axis[1],axis[0])),"anisotropy":float(vals[1]/max(vals[0],1e-8))})
    return out
def voids(m):
    return binary_fill_holes(m)&~m
def groups(a,b):
    # Build overlap graph first, then reciprocal nearest-centroid matches for
    # isolated nodes. Ambiguous many-many groups remain explicitly held.
    edges=[]
    for i,u in enumerate(a):
        for j,v in enumerate(b):
            overlap=int((u["mask"]&v["mask"]).sum())
            ratio=overlap/min(u["area"],v["area"])
            if ratio>=.08:edges.append((i,j,"overlap",float(ratio)))
    ia=set(i for i,j,_,_ in edges);ib=set(j for i,j,_,_ in edges)
    aa=[i for i in range(len(a)) if i not in ia];bb=[j for j in range(len(b)) if j not in ib]
    if aa and bb:
        D=np.array([[np.linalg.norm(a[i]["center"]-b[j]["center"]) for j in bb] for i in aa])
        for row,i in enumerate(aa):
            col=int(D[row].argmin());j=bb[col]
            if int(D[:,col].argmin())==row and D[row,col]<=.48:edges.append((i,j,"reciprocal-nearest",float(D[row,col])))
    links={("a",i):set() for i in range(len(a))};links.update({("b",j):set() for j in range(len(b))})
    for i,j,_,_ in edges:links["a",i].add(("b",j));links["b",j].add(("a",i))
    seen=set();out=[]
    for key in links:
        if key in seen:continue
        stack=[key];g=set()
        while stack:
            k=stack.pop()
            if k in g:continue
            g.add(k);stack.extend(links[k]-g)
        seen|=g
        left=sorted(i for side,i in g if side=="a");right=sorted(i for side,i in g if side=="b")
        m,n=len(left),len(right)
        event="continue" if (m,n)==(1,1) else "birth" if m==0 else "disappear" if n==0 else "split" if m==1 else "merge" if n==1 else "ambiguous-many-many"
        out.append({"left":left,"right":right,"event":event})
    return out,edges
def public_nodes(ns):
    return [{k:(v.tolist() if isinstance(v,np.ndarray) else v) for k,v in n.items() if k!="mask"} for n in ns]
def graph(masks):
    solid=[nodes(m) for m in masks];holes=[nodes(voids(m)) for m in masks]
    intervals=[]
    for k in range(len(OBS)-1):
        sg,se=groups(solid[k],solid[k+1]);hg,he=groups(holes[k],holes[k+1])
        for g in hg:
            if g["event"]=="disappear":
                oldmask=np.logical_or.reduce([holes[k][i]["mask"] for i in g["left"]])
                ext=~binary_fill_holes(masks[k+1])
                g["exterior_overlap_fraction"]=float((oldmask&ext).sum()/max(oldmask.sum(),1))
                g["interpretation"]="possible-opening-to-exterior" if g["exterior_overlap_fraction"]>.15 else "disappearance-or-unresolved"
            elif g["event"]=="birth":
                newmask=np.logical_or.reduce([holes[k+1][i]["mask"] for i in g["right"]])
                ext=~binary_fill_holes(masks[k]);g["exterior_overlap_fraction"]=float((newmask&ext).sum()/max(newmask.sum(),1))
                g["interpretation"]="possible-closure-from-exterior" if g["exterior_overlap_fraction"]>.15 else "birth-or-unresolved"
        gap=float(OBS[k+1]-OBS[k])
        intervals.append({"z":[float(OBS[k]),float(OBS[k+1])],"blind_gap":gap>.10,"solid_groups":sg,"solid_edges":se,"cavity_groups":hg,"cavity_edges":he,"certainty":"interval-only; no exact transition time or hidden topology claimed"})
    return solid,holes,intervals
def combine(ns,ids):
    return np.logical_or.reduce([ns[i]["mask"] for i in ids]) if ids else np.zeros(XY.shape[:2],bool)
def transform(f,center,target,delta):
    # Inverse rigid in-plane mapping, for a stable one-to-one component.
    u=XY-target;c=np.cos(delta);s=np.sin(delta)
    x=c*u[:,:,0]+s*u[:,:,1]+center[0];y=-s*u[:,:,0]+c*u[:,:,1]+center[1]
    return map_coordinates(f,np.stack([(x-Q[0])/STEP,(y-Q[0])/STEP]),order=1,mode="constant",cval=.20)
def event_volume(masks,solid,intervals,rotate):
    fields=[]
    for z in FINE:
        if z<=OBS[0]:fields.append(signed(masks[0]));continue
        if z>=OBS[-1]:fields.append(signed(masks[-1]));continue
        k=int(np.searchsorted(OBS,z,side="right")-1)
        t=float((z-OBS[k])/(OBS[k+1]-OBS[k]));a,b=solid[k],solid[k+1]
        result=np.full(XY.shape[:2],.20)
        for g in intervals[k]["solid_groups"]:
            left,right=g["left"],g["right"]
            f=signed(combine(a,left));h=signed(combine(b,right))
            if g["event"]=="continue":
                u,v=a[left[0]],b[right[0]];c=(1-t)*u["center"]+t*v["center"];delta=0.
                if rotate and min(u["anisotropy"],v["anisotropy"])>=1.35:
                    delta=(v["angle"]-u["angle"]+np.pi/2)%np.pi-np.pi/2
                f=transform(f,u["center"],c,t*delta)
                h=transform(h,v["center"],c,-(1-t)*delta)
            # Non-1:1 events are interval-level implicit blends, not invented
            # stable IDs or exact CSG/loft transitions.
            result=np.minimum(result,(1-t)*f+t*h)
        fields.append(result)
    return np.stack(fields)
def volume_eval(vol,pts):
    x,y,z=pts.T
    ind=np.vstack([(z-FINE[0])/(FINE[1]-FINE[0]),(x-Q[0])/STEP,(y-Q[0])/STEP])
    f=map_coordinates(vol,ind,order=1,mode="constant",cval=.20)
    return np.maximum(f,np.abs(z)-1.)
def event_summary(intervals):
    out={}
    for a in intervals:
        for kind in ("solid_groups","cavity_groups"):
            for g in a[kind]:
                if g["event"]=="continue":continue
                key=kind+":"+g["event"];out[key]=out.get(key,0)+1
    return out
def test_sections(field,target):
    zs=np.linspace(-.23,.23,11)
    results=[]
    for z in zs:
        pts=prev.plane_points(z);a=field(pts).reshape(XY.shape[:2])<0;b=target(pts).reshape(XY.shape[:2])<0
        results.append({"z":float(z),"candidate":prev.signature(a),"reference":prev.signature(b),"iou":old.score(a,b)})
    return {"agreement":float(np.mean([r["candidate"]==r["reference"] for r in results])),"sections":results}
def surface(ref,v):
    a=cKDTree(ref).query(v,k=1)[0];b=cKDTree(v).query(ref,k=1)[0]
    return {"candidate_to_reference_mean":float(a.mean()),"reference_to_candidate_mean":float(b.mean()),"symmetric_mean":float((a.mean()+b.mean())/2),"symmetric_p95":float(np.percentile(np.r_[a,b],95)),"vertex_hausdorff":float(max(a.max(),b.max()))}
def main(out):
    t=time.monotonic();out.mkdir(parents=True,exist_ok=False)
    rng=np.random.default_rng(291131);va=prev.random_points(rng,18000,False);te=prev.random_points(rng,50000,True)
    coords=np.concatenate([prev.plane_points(z) for z in OBS]);pool=prev.prior.prev.library()
    tags=["reference","csg","stable-loft","sampled","graph-transport","graph-rotation"]
    canvas=Image.new("RGB",(175+180*len(tags),40+550*len(NAMES)),"#17232f");d=ImageDraw.Draw(canvas)
    d.text((8,8),"Observed event graph | actual two-view meshes, central hidden slice: cyan overlap / orange excess / yellow missing",fill="white")
    rows=[]
    for idx,name in enumerate(NAMES):
        target=lambda p:truth(name,p)
        masks=np.stack([target(prev.plane_points(z)).reshape(XY.shape[:2])<0 for z in OBS])
        y=masks.ravel();yv=target(va)<0
        a=old.search(coords,y,pool,1,1);b=old.search(coords,y,pool,8,2);c=old.search(coords,y,pool,8,3)
        csg={"single":a,"two":b,"beam":c,"single-refine":old.refine(a,coords,y),"two-refine":old.refine(b,coords,y),"beam-refine":old.refine(c,coords,y)}
        fs={k:(lambda p,v=v:old.eval_program(v,p)) for k,v in csg.items()}
        cv={k:prev.metrics(f,va,yv) for k,f in fs.items()};pick=max(csg,key=lambda k:(cv[k]["iou"],-len(csg[k]),k))
        solid,holes,intervals=graph(masks)
        vol=event_volume(masks,solid,intervals,False);rot=event_volume(masks,solid,intervals,True)
        sampled=prev.sampled_residual_grid(masks)
        fields={"csg":fs[pick],"sampled":lambda p:prev.sampled_residual_eval(sampled,p),"graph-transport":lambda p:volume_eval(vol,p),"graph-rotation":lambda p:volume_eval(rot,p)}
        profile=None;profile_status="TRACKED"
        try:
            tracks,seg=prev.discover(masks)
            profile=prev.prepare(tracks,"linear-loft")
            fields["stable-loft"]=lambda p:prev.profile_eval(profile,p)
        except ValueError as exc:profile_status="HELD: "+str(exc)
        validation={k:prev.metrics(f,va,yv) for k,f in fields.items()}
        agree={k:prev.agreement(f,masks) for k,f in fields.items()}
        eligible=[k for k in fields if agree[k]>=.85]
        choice=max(eligible,key=lambda k:(validation[k]["iou"],k)) if eligible else None
        np.savez_compressed(out/f"{name}-fields.npz",q=Q,observed_z=OBS,fine_z=FINE,observed_masks=masks,sampled=sampled,transport=vol,rotation=rot)
        frozen={"fixture":name,"csg_candidates":csg,"csg_validation":cv,"selected_csg":pick,"stable_loft":profile,"stable_loft_status":profile_status,"observed_solid_nodes":[public_nodes(n) for n in solid],"observed_cavity_nodes":[public_nodes(n) for n in holes],"intervals":intervals,"event_summary":event_summary(intervals),"validation":validation,"observed_signature_agreement":agree,"chosen_before_test":choice,"field_file":f"{name}-fields.npz"}
        fp=out/f"{name}-frozen.json";fp.write_text(json.dumps(frozen,indent=2))
        # First test-label and full-reference topology access follows freeze.
        yt=target(te)<0
        test={k:prev.metrics(f,te,yt) for k,f in fields.items()}
        sections={k:test_sections(f,target) for k,f in fields.items()}
        allf={"reference":target,**fields};topos={};meshes={};dist={}
        ref128=None
        for j,tag in enumerate(tags):
            left=175+180*j;top=40+550*idx
            if tag not in allf:
                d.text((left+7,top+70),"HELD: stable loft",fill="white");continue
            f=allf[tag];topos[tag]=[old.topo(prev.grid(f,n)<0) for n in (32,64,128)]
            meshes[tag]={}
            for n in (32,64,128):
                try:
                    v,tri,m=prev.mesh(f,n);meshes[tag][str(n)]=m
                    # Preserve all comparisons at 64; full three-resolution
                    # models for reference and pre-test selection.
                    if n==64 or tag in ("reference",choice):base.export(out/f"{name}-{tag}-{n}.obj",v,tri)
                    if n==64:
                        canvas.paste(base.render(v,tri,(.56,.34)),(left,top));canvas.paste(base.render(v,tri,(2.1,.70)),(left,top+171))
                    if n==128:
                        if tag=="reference":ref128=v
                        elif ref128 is not None:dist[tag]=surface(ref128,v)
                except ValueError as exc:meshes[tag][str(n)]={"status":"HELD_MESH","reason":str(exc)}
            canvas.paste(prev.section_tile(f,target),(left+10,top+343))
            d.text((left+4,top+505),tag+"\nIoU "+format(1. if tag=="reference" else test[tag]["iou"],".4f"),fill="white")
        d.text((5,top+25),name+"\nchoice: "+str(choice)+"\nblind z slab",fill="white")
        quals={}
        for k in fields:
            clean=all(meshes[k].get(str(n),{}).get("boundary_edges")==0 and meshes[k].get(str(n),{}).get("nonmanifold_edges")==0 and meshes[k].get(str(n),{}).get("max_abs_vertex",99)<=1. for n in (32,64,128))
            quals[k]=bool(agree[k]>=.85 and test[k]["iou"]>=.95 and topos[k]==topos["reference"] and clean and sections[k]["agreement"]>=.85)
        row={"fixture":name,"chosen":choice,"stable_loft_status":profile_status,"event_summary":event_summary(intervals),"blind_intervals":[a for a in intervals if a["blind_gap"]],"validation":validation,"observed_agreement":agree,"heldout":test,"hidden_section_test":sections,"topology":topos,"mesh":meshes,"surface_vertex_distances_128":dist,"geometry_screen":quals,"procedural_admission":{k:False for k in fields},"frozen_sha256":hashlib.sha256(fp.read_bytes()).hexdigest()}
        rows.append(row);(out/f"{name}-result.json").write_text(json.dumps(row,indent=2))
    canvas.save(out/"comparison.png")
    receipt={"schema":"oneirifact.inverse-event/v1","scope":"original synthetic geometry-only; no private/native/anatomy/scan claims","prior_archive_sha256":PIN,"prior_notched_held_regression":"immutable archived PR148 result; not rerun or tuned","seed":291131,"observed_z":OBS.tolist(),"train":len(coords),"validation":len(va),"heldout":len(te),"holdout":"abs(z)<.25","candidate_selection":"observed signatures >=.85 then observed validation IoU","graph":"overlap + reciprocal nearest; group split/merge; rotation modulo pi when anisotropy>=1.35; cavity transition labels are uncertain observations, not causal proof","surface_metric":"bidirectional nearest 128-grid mesh vertices; approximate sampled distances, not exact triangle surface distance","budget_s":240,"budget_rss_kib":1048576,"results":rows,"elapsed_s":time.monotonic()-t,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    receipt["budget_pass"]=bool(receipt["elapsed_s"]<=240 and receipt["peak_rss_kib"]<=1048576)
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2))
    print("EVENT_RESULT",json.dumps({"elapsed_s":receipt["elapsed_s"],"peak_rss_kib":receipt["peak_rss_kib"],"budget_pass":receipt["budget_pass"],"results":[{"fixture":r["fixture"],"choice":r["chosen"],"heldout":{k:round(v["iou"],6) for k,v in r["heldout"].items()},"geometry_screen":r["geometry_screen"],"events":r["event_summary"]} for r in rows]}))
    if not receipt["budget_pass"]:raise RuntimeError("budget exceeded")
if __name__=="__main__":main(Path(sys.argv[1]))
