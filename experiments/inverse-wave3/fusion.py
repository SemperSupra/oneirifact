"""Fresh original multiview geometry controls. RGB-derived masks and relative
depth calibrated with sparse observed depth; no reference hidden volume used
to fit. Known camera calibration, geometry-only synthetic evaluation."""
import argparse,hashlib,json,math,resource,sys,time
from pathlib import Path
import numpy as np
import cv2
from PIL import Image,ImageDraw
import trimesh
from scipy.ndimage import label
from skimage.measure import marching_cubes
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"inverse-wave2"),str(ROOT/"inverse-r203"),str(ROOT/"inverse-r201"),str(ROOT/"inverse-r226")]
import depth_probe as prior
import sequence_bakeoff as csg
Q=np.linspace(-1.15,1.15,48);STEP=float(Q[1]-Q[0]);XYZ=np.stack(np.meshgrid(Q,Q,Q,indexing="ij"),-1).reshape(-1,3)
W=prior.W
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def iou(a,b):return float((a&b).sum()/max(1,(a|b).sum()))
def fixtures():
    a=trimesh.creation.icosphere(subdivisions=3,radius=.53);a.apply_translation([-.29,.06,0])
    b=trimesh.creation.box(extents=[.66,.72,.80]);b.apply_translation([.42,-.09,.10])
    m=trimesh.util.concatenate([a,b]);c=np.vstack([np.tile([211,146,97],(len(a.faces),1)),np.tile([91,170,216],(len(b.faces),1))])
    # Evaluation truth analytic, not used in fitting.
    p,e=csg.primitive,csg.entry
    prog=[e(p("sphere",(-.29,.06,0),(.53,))),e(p("box",(.42,-.09,.10),(.66,.72,.80)),"union")]
    t=trimesh.creation.torus(major_radius=.55,minor_radius=.22,major_sections=64,minor_sections=32)
    color=np.tile([105,189,144],(len(t.faces),1))
    def torus(x):return (np.sqrt(x[:,0]**2+x[:,1]**2)-.55)**2+x[:,2]**2<=.22**2
    return [("offset-compound",m,c,lambda x:csg.eval_program(prog,x)<0),("ring",t,color,torus)]
def cams():
    return [np.array([3.6*np.cos(a),3.6*np.sin(a),z]) for a,z in [(0,1.4),(math.pi/2,1.8),(math.pi,1.4),(3*math.pi/2,1.8),(.38,-2.6),(.72,2.6)]]
def project_mask(pts,view,method):
    R,t=view["R"],view["t"];p=pts@R.T+t;uv=p[:,:2]/p[:,2,None]*prior.FOCAL+W/2
    xx=np.clip(np.floor(uv[:,0]).astype(int),0,W-1);yy=np.clip(np.floor(uv[:,1]).astype(int),0,W-1)
    in_frame=(uv[:,0]>=0)&(uv[:,0]<W)&(uv[:,1]>=0)&(uv[:,1]<W)&(p[:,2]>0)
    mask=view["grab"] if method.startswith("grab") else view["mask"]
    hit=in_frame&mask[yy,xx]
    if method=="hull":return hit
    depth=view["ref"] if method=="ideal-depth" else view["pred"]
    dz=depth[yy,xx]
    # Unknown nonpositive samples do not claim free space.
    return hit&((dz<=0)|(p[:,2]>=dz-.07))
def mesh(mask):
    if not mask.any():return None
    v,f,_,_=marching_cubes(np.pad(mask.astype(np.float32),1),.5,spacing=(STEP,)*3,allow_degenerate=False);v+=Q[0]-STEP
    return trimesh.Trimesh(vertices=v,faces=f,process=False)
def grab(rgb,m):
    ys,xs=np.where(m);x0=max(0,int(xs.min())-10);y0=max(0,int(ys.min())-10);x1=min(W-1,int(xs.max())+10);y1=min(W-1,int(ys.max())+10)
    x=np.zeros(m.shape,np.uint8);b=np.zeros((1,65));f=b.copy()
    cv2.grabCut(cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR),x,(x0,y0,x1-x0+1,y1-y0+1),b,f,5,cv2.GC_INIT_WITH_RECT)
    return (x==1)|(x==3)
def get_depth(model,processor,rgb,gt,mask):
    import torch
    with torch.inference_mode():
        p=model(**processor(images=Image.fromarray(rgb),return_tensors="pt")).predicted_depth
        rel=torch.nn.functional.interpolate(p[:,None],size=(W,W),mode="bicubic",align_corners=False)[0,0].cpu().numpy()
    yy,xx=np.mgrid[:W,:W];anchors=mask&(xx%12==5)&(yy%12==5)
    assert anchors.sum()>=4 and np.isfinite(rel).all()
    cf=np.linalg.lstsq(np.column_stack([rel[anchors],np.ones(anchors.sum())]),1/gt[anchors],rcond=None)[0]
    inv=cf[0]*rel+cf[1];valid=inv>1e-6
    p=np.zeros_like(gt);p[valid]=1/inv[valid]
    # No claim that calibrated output outside observed foreground is valid.
    return rel,p,anchors,cf
def export(path,m):
    if m is not None:m.export(path)
def stats(mask,ref,held,source,colors,eye):
    m=mesh(mask)
    if m is None:return {"volume_iou":0.,"held_silhouette_iou":0.,"held_depth_absrel":None,"held_depth_coverage":0.,"components":0,"watertight":False}
    rgb,dep,mm,R,t=prior.render(m,eye,np.zeros(3),np.tile([125,195,214],(len(m.faces),1)))
    both=mm&held["mask"];error=float(np.mean(abs(dep[both]-held["ref"][both])/held["ref"][both])) if both.any() else None
    return {"volume_iou":iou(mask,ref),"held_silhouette_iou":iou(mm,held["mask"]),"held_depth_absrel":error,"held_depth_coverage":float(both.sum()/max(1,held["mask"].sum())),"components":int(label(mask)[1]),"watertight":bool(m.is_watertight),"mesh_euler":int(m.euler_number)}
def main(model_dir,out):
    import torch
    from transformers import AutoImageProcessor,AutoModelForDepthEstimation
    from offline_kit import verify_model
    verify_model(model_dir);torch.set_num_threads(2);torch.manual_seed(29);cv2.setNumThreads(1);cv2.setRNGSeed(29)
    out.mkdir(parents=True,exist_ok=True);start=time.monotonic();processor=AutoImageProcessor.from_pretrained(model_dir,local_files_only=True);model=AutoModelForDepthEstimation.from_pretrained(model_dir,local_files_only=True,use_safetensors=True).eval()
    results=[];methods=["hull","ideal-depth","learned-depth","grab-depth","procedural"]
    board=Image.new("RGB",(W*6+36,2*(W+44)+40),"#17232d");d=ImageDraw.Draw(board)
    for j,n in enumerate(["Original held view"]+methods):d.text((4+j*(W+6),10),n,fill="white")
    rng=np.random.default_rng(20261130)
    for row,(name,source,colors,truth) in enumerate(fixtures()):
        dr=out/name;dr.mkdir();views=[];eyes=cams()
        for k,eye in enumerate(eyes[:5]):
            rgb,dep,m,R,t=prior.render(source,eye,np.zeros(3),colors)
            rel,p,anchors,cf=get_depth(model,processor,rgb,dep,m)
            g=grab(rgb,m)
            views.append({"R":R,"t":t,"mask":m,"grab":g,"pred":p,"ref":dep})
            Image.fromarray(rgb).save(dr/f"input-{k}.png");np.savez_compressed(dr/f"view-{k}.npz",reference=dep,mask=m,grab=g,relative=rel,calibrated=p,anchors=anchors,R=R,t=t,affine=cf)
        masks={}
        for method in methods[:4]:
            masks[method]=np.logical_and.reduce([project_mask(XYZ,v,method) for v in views]).reshape((len(Q),)*3)
        # Fit CSG to fused proposal only, never to original true volume.
        obs=masks["grab-depth"].ravel()
        train=rng.choice(len(XYZ),6500,replace=False)
        val=rng.choice(np.setdiff1d(np.arange(len(XYZ)),train),10000,replace=False)
        pool=csg.library()
        candidates={"single":csg.search(XYZ[train],obs[train],pool,1,1)}
        for k,n in [("two",2),("three",3)]:
            a=csg.search(XYZ[train],obs[train],pool,8,n);candidates[k]=csg.refine(a,XYZ[train],obs[train])
        scores={k:iou(csg.eval_program(p,XYZ[val])<0,obs[val]) for k,p in candidates.items()}
        choice=max(scores,key=lambda k:(scores[k],-len(candidates[k]),k))
        masks["procedural"]=(csg.eval_program(candidates[choice],XYZ)<0).reshape((len(Q),)*3)
        frozen={"observed_views":list(range(5)),"held_view":5,"fit_input":"grab-depth fused proposal only","candidates":candidates,"proxy_validation":scores,"choice":choice,"depth_tolerance":.07,"camera_eyes":[e.tolist() for e in eyes],"reference_anchors_per_view":[int(np.load(dr/f"view-{k}.npz")["anchors"].sum()) for k in range(5)]}
        dump(dr/"frozen.json",frozen)
        # Full reference occupancy and held camera only evaluated after freeze.
        ref=truth(XYZ).reshape((len(Q),)*3);rgb,dep,m,R,t=prior.render(source,eyes[5],np.zeros(3),colors);held={"ref":dep,"mask":m}
        export(dr/"original.obj",source);Image.fromarray(rgb).save(dr/"held-reference.png");np.savez_compressed(dr/"held-reference.npz",depth=dep,mask=m,R=R,t=t)
        result={};y=40+row*(W+44);board.paste(Image.fromarray(rgb),(4,y))
        d.text((4,y+W+5),name,fill="white")
        for j,(method,b) in enumerate(masks.items(),1):
            result[method]=stats(b,ref,held,source,colors,eyes[5]);mm=mesh(b);export(dr/f"{method}.obj",mm)
            if mm is not None:
                rr,dd,ma,_,_=prior.render(mm,eyes[5],np.zeros(3),np.tile([125,195,214],(len(mm.faces),1)))
                # show actual missing and extra projected silhouette regions
                rr[m&~ma]=[69,200,245];rr[ma&~m]=[255,137,80]
                board.paste(Image.fromarray(rr),(4+j*(W+6),y))
            d.text((4+j*(W+6),y+W+5),"Volume IoU %.3f"%result[method]["volume_iou"],fill="white")
        np.savez_compressed(dr/"occupancy.npz",reference=ref,**{k.replace("-","_"):v for k,v in masks.items()})
        quality=bool(result["procedural"]["volume_iou"]>=.95 and result["procedural"]["held_silhouette_iou"]>=.95 and result["procedural"]["watertight"] and result["procedural"]["components"]==int(label(ref)[1]))
        results.append({"fixture":name,"results":result,"reference_components":int(label(ref)[1]),"pretest_choice":choice,"procedural_screen":quality,"source_fallback":not quality,"frozen_sha256":sha(dr/"frozen.json")})
    board.save(out/"comparison.png")
    rec={"scope":"fresh original calibrated matte renders; reference-derived prompt boxes and sparse reference depth anchors, known calibration; no real-photo or native admission","grid":48,"depth_model":prior.PIN,"results":results,"elapsed_s":time.monotonic()-start,"peak_rss_kib":int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),"native_admission":False}
    dump(out/"receipt.json",rec);print("FUSION",json.dumps(rec),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("model",type=Path);p.add_argument("out",type=Path);a=p.parse_args();main(a.model,a.out)
