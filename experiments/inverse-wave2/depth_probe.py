"""Relative monocular depth: real pinned safetensors donor and calibrated rendered
controls. Known masks and sparse reference depth anchors, never infer hidden truth.
Original geometric fixtures and previously admitted CC0 normalized mesh only.
"""
import argparse,hashlib,json,os,platform,resource,time,zipfile
from pathlib import Path
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from PIL import Image,ImageDraw
W=256;FOCAL=285.
PIN="3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70"
REV="5426e4f0f36572d16453bbda7a8389317b1bef99"
ARCHIVE="48353f3ef9a9d1dcca811d508c7bcfbee84e198d733d31b687b3ef522ae70413"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def norm(x):return x/max(np.linalg.norm(x),1e-12)
def camera(eye,center):
    eye=np.asarray(eye,float);z=norm(center-eye);x=norm(np.cross(z,[0,0,1.]));y=-np.cross(x,z);R=np.stack([x,y,z])
    return R,-R@eye
def render(mesh,eye,center,colors):
    R,t=camera(eye,center);v=mesh.vertices@R.T+t
    uv=v[:,:2]/v[:,2,None]*FOCAL+W/2
    dep=np.full((W,W),np.inf)
    yy,xx=np.mgrid[:W,:W]
    bg=np.clip(np.stack([30+xx*.17,45+yy*.12,62+xx*.10],-1),0,255).astype(np.uint8);rgb=bg.copy()
    light=norm(np.array([-.4,-.7,-1.]))
    for i,f in enumerate(mesh.faces):
        xyz=v[f]
        if np.any(xyz[:,2]<=.1):continue
        a,b,c=uv[f];lo=np.maximum(0,np.floor(np.minimum.reduce([a,b,c])).astype(int));hi=np.minimum(W-1,np.ceil(np.maximum.reduce([a,b,c])).astype(int))
        if np.any(hi<lo):continue
        xx_,yy_=np.meshgrid(np.arange(lo[0],hi[0]+1)+.5,np.arange(lo[1],hi[1]+1)+.5)
        u=b-a;w=c-a;det=u[0]*w[1]-u[1]*w[0]
        if abs(det)<1e-12:continue
        px=xx_-a[0];py=yy_-a[1]
        beta=(px*w[1]-py*w[0])/det;gamma=(u[0]*py-u[1]*px)/det;alpha=1-beta-gamma
        inv=alpha/xyz[0,2]+beta/xyz[1,2]+gamma/xyz[2,2]
        z=np.where(inv>0,1/np.maximum(inv,1e-10),np.inf)
        s=(slice(lo[1],hi[1]+1),slice(lo[0],hi[0]+1))
        update=(alpha>=-1e-8)&(beta>=-1e-8)&(gamma>=-1e-8)&(z<dep[s])
        if not update.any():continue
        n=norm(np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0]));shade=.48+.52*abs(n@light)
        dep[s][update]=z[update];rgb[s][update]=np.clip(colors[i]*shade,0,255).astype(np.uint8)
    mask=np.isfinite(dep);dep[~mask]=0
    return rgb,dep,mask,R,t
def pointcloud(path,depth,mask,R,t):
    y,x=np.where(mask);z=depth[y,x]
    q=np.column_stack([(x+.5-W/2)*z/FOCAL,(y+.5-W/2)*z/FOCAL,z]);world=(q-t)@R
    trimesh.PointCloud(world).export(path)
def metric(d,gt,mask):
    e=d[mask]-gt[mask];g=gt[mask]
    return {"mae":float(np.mean(abs(e))),"rmse":float(np.sqrt(np.mean(e*e))),"absrel":float(np.mean(abs(e)/g)),"p95":float(np.quantile(abs(e),.95)),"delta_1_25":float(np.mean(np.maximum(d[mask]/g,g/d[mask])<1.25))}
def heat(x,valid,lo,hi):
    q=np.clip((x-lo)/max(hi-lo,1e-9),0,1);im=np.zeros((W,W,3),np.uint8)
    im[valid]=np.stack([45+210*q[valid],180-110*q[valid],230-180*q[valid]],-1).astype(np.uint8);return Image.fromarray(im)
def fixtures(archive,out):
    a=trimesh.creation.icosphere(subdivisions=3,radius=.57);a.apply_translation([-.33,0,0]);b=trimesh.creation.box(extents=[.55,.68,.87]);b.apply_translation([.52,.09,-.03])
    m=trimesh.util.concatenate([a,b]);c=np.vstack([np.tile([211,145,89],(len(a.faces),1)),np.tile([93,175,212],(len(b.faces),1))])
    cylinder=trimesh.creation.cylinder(radius=.43,height=1.22,sections=64);q=trimesh.creation.icosphere(subdivisions=2,radius=.30);q.apply_translation([.05,.17,.66])
    n=trimesh.util.concatenate([cylinder,q]);nc=np.vstack([np.tile([100,186,126],(len(cylinder.faces),1)),np.tile([224,174,101],(len(q.faces),1))])
    fs=[("compound",m,c,np.array([3.,-3.5,2.])),("rounded-column",n,nc,np.array([-3.,-3.3,1.8]))]
    assert sha(archive)==ARCHIVE
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        raw=z.read("original.glb");sr=json.loads(z.read("source-receipt.json"))
    assert hashlib.sha256(raw).hexdigest()==sr["files"]["normalized.glb"]
    p=out/"cc0-avocado-original.glb";p.write_bytes(raw)
    mesh=trimesh.load(p,force="mesh",process=False)
    # Previously admitted mesh; geometry-only matte render, not original photo.
    center=(mesh.bounds[0]+mesh.bounds[1])/2;span=max(mesh.extents);mesh=mesh.copy();mesh.vertices=(mesh.vertices-center)/span*1.6
    color=np.tile([137,182,104],(len(mesh.faces),1))
    fs.append(("cc0-avocado-render",mesh,color,np.array([2.8,-3.5,2.1])))
    dump(out/"source.json",{"prior_archive_sha256":ARCHIVE,"source_receipt":sr,"normalized_glb_sha256":hashlib.sha256(raw).hexdigest(),"scope":"existing admitted CC0 model; not a raw scan or photograph"})
    return fs
def main(archive,model_dir,out):
    import torch
    from transformers import AutoImageProcessor,AutoModelForDepthEstimation
    out.mkdir(parents=True,exist_ok=True);t0=time.monotonic()
    p=model_dir/"model.safetensors";assert p.stat().st_size==99173660 and sha(p)==PIN
    torch.set_num_threads(2);torch.manual_seed(29)
    # No network access from inference; pinned local config and weights.
    processor=AutoImageProcessor.from_pretrained(model_dir,local_files_only=True)
    t=time.monotonic();model=AutoModelForDepthEstimation.from_pretrained(model_dir,local_files_only=True,use_safetensors=True).eval()
    load=time.monotonic()-t
    fs=fixtures(archive,out);rows=[];board=Image.new("RGB",(W*4+24,len(fs)*(W+34)+38),"#17232d");draw=ImageDraw.Draw(board)
    for j,title in enumerate(["Source RGB","Measured depth","Calibrated donor","Absolute error"]):draw.text((8+j*(W+4),10),title,fill="white")
    for i,(name,mesh,colors,eye) in enumerate(fs):
        dr=out/name;dr.mkdir();center=(mesh.bounds[0]+mesh.bounds[1])/2
        rgb,gt,mask,R,t=render(mesh,eye,center,colors)
        assert mask.sum()>150
        Image.fromarray(rgb).save(dr/"input.png")
        Image.fromarray(mask.astype(np.uint8)*255).save(dr/"visible.png")
        inputs=processor(images=Image.open(dr/"input.png").convert("RGB"),return_tensors="pt")
        start=time.monotonic()
        with torch.inference_mode():
            pred=model(**inputs).predicted_depth
            pred=torch.nn.functional.interpolate(pred[:,None],size=(W,W),mode="bicubic",align_corners=False)[0,0].cpu().numpy()
        secs=time.monotonic()-start
        assert np.isfinite(pred).all()
        # Fixed grid anchors are the only metric depth supplied to calibration.
        yy,xx=np.mgrid[:W,:W];anchor=mask&(xx%16==7)&(yy%16==7);held=mask&~anchor
        assert anchor.sum()>=4
        a=np.column_stack([pred[anchor],np.ones(anchor.sum())]);coef=np.linalg.lstsq(a,1/gt[anchor],rcond=None)[0]
        # Fail closed on wrong relative ordering or negative inverse depth.
        inv=coef[0]*pred+coef[1];valid=mask&(inv>1e-6)
        depth=np.zeros_like(gt)
        depth[valid]=1/inv[valid]
        constant=np.full_like(gt,np.median(gt[anchor]))
        ay,ax=np.where(anchor);ys,xs=np.where(mask);nearest=constant.copy()
        nearest[ys,xs]=gt[ay,ax][cKDTree(np.c_[ay,ax]).query(np.c_[ys,xs])[1]]
        test=held&valid
        frozen={"anchor_count":int(anchor.sum()),"held_count":int(held.sum()),"inverse_depth_affine":coef.tolist(),"positive_slope":bool(coef[0]>0),"calibration":"observed sparse sensor depth anchors only; visible remainder held","camera":{"R":R.tolist(),"t":t.tolist(),"focal_px":FOCAL,"width":W},"input_sha256":sha(dr/"input.png")}
        dump(dr/"frozen.json",frozen)
        np.savez_compressed(dr/"depth.npz",reference=gt,relative=pred,calibrated=depth,mask=mask,anchor=anchor,valid=valid,nearest=nearest,constant=constant)
        pointcloud(dr/"reference-visible.ply",gt,mask,R,t);pointcloud(dr/"donor-visible.ply",depth,valid,R,t);pointcloud(dr/"nearest-anchor-visible.ply",nearest,mask,R,t)
        m={"constant":metric(constant,gt,held),"nearest_anchor":metric(nearest,gt,held),"donor":metric(depth,gt,test) if test.any() else None}
        valid_fraction=float(test.sum()/held.sum())
        row={"fixture":name,"metrics":m,"held_valid_coverage":valid_fraction,"positive_slope":bool(coef[0]>0),"quality_screen":bool(coef[0]>0 and valid_fraction>=.99 and m["donor"] is not None and m["donor"]["absrel"]<=.05),"elapsed_s":secs,"frozen_sha256":sha(dr/"frozen.json")}
        rows.append(row)
        lo,hi=float(gt[mask].min()),float(gt[mask].max());y=38+i*(W+34)
        err=np.abs(depth-gt)
        for j,tile in enumerate([Image.fromarray(rgb),heat(gt,mask,lo,hi),heat(depth,valid,lo,hi),heat(err,valid,0,max(.1,hi-lo))]):board.paste(tile,(8+j*(W+4),y))
        draw.text((8,y+W+4),name+" | anchors "+str(anchor.sum())+" | held AbsRel "+(format(m["donor"]["absrel"],".4f") if m["donor"] else "HELD"),fill="white")
    board.save(out/"comparison.png")
    rec={"scope":"original and previously admitted CC0 mesh rendered calibrated depth; not real photographs, no hidden surface or metric monocular claim","model_revision":REV,"weight_sha256":PIN,"model_files":{p.name:sha(p) for p in sorted(model_dir.iterdir()) if p.is_file()},"device":"cpu","torch":torch.__version__,"model_load_s":load,"elapsed_s":time.monotonic()-t0,"peak_rss_kib":int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),"results":rows,"native_admission":False}
    dump(out/"receipt.json",rec);print("DEPTH",json.dumps(rec),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path);p.add_argument("model",type=Path);p.add_argument("out",type=Path);a=p.parse_args();main(a.archive,a.model,a.out)
