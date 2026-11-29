"""Topology-aware proposals from calibrated partial views, not native Foundry.
Original held-view synthetic fixtures; full topology used only after selection."""
import argparse,hashlib,json,math,resource,sys,time
from pathlib import Path
import numpy as np
import trimesh
from scipy.optimize import minimize
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"inverse-wave3"),str(ROOT/"inverse-wave2")]
import fusion as old
from offline_kit import verify_model
csg=old.csg;Q=old.Q;XYZ=old.XYZ;W=old.W
def axis(a,b):return np.array([np.sin(a)*np.cos(b),np.sin(a)*np.sin(b),np.cos(a)])
def field(kind,p,x):
    q=x-np.asarray(p[:3]);v=axis(p[3],p[4]);z=q@v
    rr=np.sqrt(np.maximum(0,np.sum(q*q,axis=1)-z*z))
    R,r=p[5:7]
    if kind=="torus":return np.hypot(rr-R,z)-r
    return np.maximum.reduce([rr-R,R*r-rr,np.abs(z)-p[7]/2])
def make_sources():
    truth={"tilted-ring":("torus",[.08,-.12,.06,.48,.82,.55,.19]),"hollow-sleeve":("sleeve",[-.09,.10,.02,.67,-.45,.55,.63,1.16])}
    for name,(kind,p) in truth.items():
        q=np.linspace(-1.15,1.15,112);x=np.stack(np.meshgrid(q,q,q,indexing="ij"),-1).reshape(-1,3);a=(field(kind,p,x)<0).reshape((len(q),)*3)
        from skimage.measure import marching_cubes
        step=q[1]-q[0];v,f,_,_=marching_cubes(np.pad(a.astype(np.float32),1),.5,spacing=(step,)*3);v+=q[0]-step
        m=trimesh.Trimesh(vertices=v,faces=f,process=False)
        yield name,m,np.tile([112,183,159],(len(m.faces),1)),kind,p
def optimize(kind,x,y):
    pos=x[y]
    center=pos.mean(0);_,vec=np.linalg.eigh(np.cov(pos.T))
    options=[]
    for j in range(3):
        a=vec[:,j];a=a if a[2]>=0 else -a
        theta=np.arccos(np.clip(a[2],-1,1));phi=np.arctan2(a[1],a[0])
        q=pos-center;z=q@a;rr=np.sqrt(np.maximum(0,np.sum(q*q,axis=1)-z*z))
        R=float(np.quantile(rr,.9));r=float(np.clip(np.std(rr),.10,.32))
        if kind=="torus":
            guess=np.r_[center,theta,phi,np.clip(np.median(rr),.15,.9),r]
            bounds=[(-.5,.5)]*3+[(0,math.pi),(-math.pi,math.pi),(.12,.95),(.07,.45)]
        else:
            guess=np.r_[center,theta,phi,np.clip(R,.16,.9),.6,np.clip(np.ptp(z),.2,1.9)]
            bounds=[(-.5,.5)]*3+[(0,math.pi),(-math.pi,math.pi),(.16,.95),(.12,.90),(.2,1.9)]
        guess=np.clip(guess,[b[0] for b in bounds],[b[1] for b in bounds])
        sign=np.where(y,-1.,1.)
        def loss(p):return float(np.mean(np.logaddexp(0,-sign*field(kind,p,x)/.035)))
        opt=minimize(loss,guess,method="Powell",bounds=bounds,options={"maxfev":850,"ftol":1e-5})
        options.append((float(opt.fun),opt.x.tolist()))
    return min(options,key=lambda x:x[0])[1]
def occ(name,p,x):
    return (csg.eval_program(p,x) if name=="csg" else field(name,p,x))<0
def topology(name,p,n):
    q=np.linspace(-1.15,1.15,n);x=np.stack(np.meshgrid(q,q,q,indexing="ij"),-1).reshape(-1,3)
    return csg.topo(occ(name,p,x).reshape((n,n,n)))
def main(model_dir,out):
    import cv2,torch
    from transformers import AutoImageProcessor,AutoModelForDepthEstimation
    verify_model(model_dir);torch.set_num_threads(2);torch.manual_seed(29);cv2.setNumThreads(1);cv2.setRNGSeed(29)
    out.mkdir(parents=True,exist_ok=True);start=time.monotonic()
    processor=AutoImageProcessor.from_pretrained(model_dir,local_files_only=True);model=AutoModelForDepthEstimation.from_pretrained(model_dir,local_files_only=True,use_safetensors=True).eval()
    rng=np.random.default_rng(412);rows=[]
    tags=["Original","Fused","CSG","Toroidal","Annular sleeve","Selected"]
    board=Image.new("RGB",(6*(W+6),2*(W+40)+36),"#17232d");d=ImageDraw.Draw(board)
    for j,s in enumerate(tags):d.text((4+j*(W+6),10),s,fill="white")
    for i,(name,source,colors,tk,tp) in enumerate(make_sources()):
        dr=out/name;dr.mkdir();eyes=old.cams();views=[]
        for k,eye in enumerate(eyes[:5]):
            rgb,dep,m,R,t=old.prior.render(source,eye,np.zeros(3),colors)
            rel,p,anchors,cf=old.get_depth(model,processor,rgb,dep,m);g=old.grab(rgb,m)
            views.append({"R":R,"t":t,"mask":m,"grab":g,"pred":p,"ref":dep})
            Image.fromarray(rgb).save(dr/f"input-{k}.png")
            np.savez_compressed(dr/f"view-{k}.npz",mask=m,grab=g,reference=dep,relative=rel,calibrated=p,anchors=anchors,R=R,t=t,affine=cf)
        fused=np.logical_and.reduce([old.project_mask(XYZ,v,"grab-depth") for v in views]).reshape((len(Q),)*3)
        y=fused.ravel();assert y.sum()>20
        tr=rng.choice(len(XYZ),10000,replace=False);va=rng.choice(np.setdiff1d(np.arange(len(XYZ)),tr),14000,replace=False)
        # Candidate grammar selected solely by observed fused occupancy fit.
        prog=csg.refine(csg.search(XYZ[tr],y[tr],csg.library(),8,3),XYZ[tr],y[tr])
        candidates={"csg":prog,"torus":optimize("torus",XYZ[tr],y[tr]),"sleeve":optimize("sleeve",XYZ[tr],y[tr])}
        scores={k:old.iou(occ(k,p,XYZ[va]),y[va]) for k,p in candidates.items()}
        choice=max(scores,key=lambda k:(scores[k],k))
        frozen={"candidate_parameters":candidates,"validation_iou":scores,"choice":choice,"input":"five observed RGB-D calibrated views; reference-derived box and sparse depth anchors","held_view":5}
        old.dump(dr/"frozen.json",frozen)
        # Independent evaluation after freeze.
        ref=occ(tk,tp,XYZ).reshape((len(Q),)*3);rgb,dep,m,R,t=old.prior.render(source,eyes[5],np.zeros(3),colors);held={"ref":dep,"mask":m}
        source.export(dr/"original.obj");Image.fromarray(rgb).save(dr/"held-reference.png")
        np.savez_compressed(dr/"held-reference.npz",depth=dep,mask=m,R=R,t=t)
        masks={"fused":fused,**{k:occ(k,p,XYZ).reshape(fused.shape) for k,p in candidates.items()}}
        stats={k:old.stats(a,ref,held,source,colors,eyes[5]) for k,a in masks.items()}
        tops={k:[topology(k,p,n) for n in (48,96)] for k,p in candidates.items()}
        reference_top=[topology(tk,tp,n) for n in (48,96)]
        for k,a in masks.items():old.export(dr/f"{k}.obj",old.mesh(a))
        selected=masks[choice];old.export(dr/"missing.obj",old.mesh(ref&~selected));old.export(dr/"extra.obj",old.mesh(selected&~ref))
        np.savez_compressed(dr/"occupancy.npz",reference=ref,**masks)
        y0=36+i*(W+40);board.paste(Image.fromarray(rgb),(4,y0));d.text((4,y0+W+4),name,fill="white")
        for j,k in enumerate(["fused","csg","torus","sleeve",choice],1):
            mm=old.mesh(masks[k])
            if mm is None:continue
            rr,dd,ma,_,_=old.prior.render(mm,eyes[5],np.zeros(3),np.tile([125,195,214],(len(mm.faces),1)))
            rr[m&~ma]=[69,200,245];rr[ma&~m]=[255,137,80]
            board.paste(Image.fromarray(rr),(4+j*(W+6),y0));d.text((4+j*(W+6),y0+W+4),"IoU %.3f"%stats[k]["volume_iou"],fill="white")
        s=stats[choice];qual=bool(s["volume_iou"]>=.95 and s["held_silhouette_iou"]>=.95 and s["watertight"] and tops[choice]==reference_top)
        rows.append({"fixture":name,"choice":choice,"validation":scores,"results":stats,"topology":tops,"reference_topology":reference_top,"screen":qual,"source_fallback":not qual,"frozen_sha256":old.sha(dr/"frozen.json")})
    board.save(out/"comparison.png")
    old.dump(out/"receipt.json",{"scope":"original calibrated synthetic render controls, known cameras and sparse depth anchors; no raw photo/scan or native source admission","results":rows,"elapsed_s":time.monotonic()-start,"peak_rss_kib":int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),"native_admission":False})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("model",type=Path);p.add_argument("out",type=Path);a=p.parse_args();main(a.model,a.out)
