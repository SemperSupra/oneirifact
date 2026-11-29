"""Calibrated multi-view, shared morphology/control recovery on four original
kinematic proxies. Color-coded joints are a correspondence control, not a
real image detector or identity model. No private inputs.
"""
import argparse,hashlib,json,math,platform,resource,time
from pathlib import Path
import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.interpolate import PchipInterpolator
import trimesh
from PIL import Image,ImageDraw
W=256;F=12;FOCAL=290.
# Parent indices and rest coordinates; known grammar but unknown segment lengths
# and per-frame poses. Parents topologically ordered; root is -1.
PROFILES={
"human":([-1,0,1,2,2,4,5,2,7,8,0,10,11,0,13,14],
 [[0,0,.02],[0,0,.33],[0,0,.53],[0,0,.79],[-.22,0,.50],[-.38,0,.25],[-.43,0,.03],[.22,0,.50],[.38,0,.25],[.43,0,.03],[-.12,0,-.10],[-.14,0,-.48],[-.14,.10,-.86],[.12,0,-.10],[.14,0,-.48],[.14,.10,-.86]]),
"quadruped":([-1,0,1,0,0,4,0,6,1,8,1,10,0,12],
 [[-.32,0,.20],[.35,0,.20],[.55,0,.40],[-.65,0,.35],[-.30,-.16,.05],[-.36,-.16,-.52],[-.30,.16,.05],[-.36,.16,-.52],[.33,-.16,.05],[.39,-.16,-.52],[.33,.16,.05],[.39,.16,-.52],[-.62,0,.18],[-.82,.05,.30]]),
"plant":([-1,0,1,2,1,4,2,6,3,8,3,10],
 [[0,0,-.80],[0,0,-.30],[0,0,.17],[0,0,.65],[-.30,.02,-.05],[-.57,.05,.17],[.29,.04,.34],[.53,.10,.58],[-.18,-.07,.74],[-.34,-.16,.85],[.18,.12,.78],[.33,.20,.92]]),
"machine":([-1,0,1,2,3,4,4],
 [[-.50,0,-.62],[-.50,0,-.30],[-.27,0,.16],[.12,0,.43],[.52,0,.30],[.73,-.11,.30],[.73,.11,.30]])}
COLORS=np.array([[245,73,73],[74,224,110],[83,126,242],[243,199,60],[224,92,205],[53,205,217],[240,133,60],[131,78,229],[144,224,62],[245,157,203],[72,153,150],[190,145,72],[136,180,242],[190,237,150],[220,110,143],[239,244,93]],np.uint8)
def dump(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False))
def norm(v):return v/np.maximum(np.linalg.norm(v),1e-12)
def camera(eye):
    eye=np.asarray(eye,float);z=norm(-eye);x=norm(np.cross(z,[0,0,1]));y=-np.cross(x,z)
    # y coordinate down
    R=np.stack([x,y,z]);K=np.array([[FOCAL,0,W/2],[0,FOCAL,W/2],[0,0,1.]])
    return K@np.column_stack([R,-R@eye])
CAMS=[camera(x) for x in [[3.2,-2.7,1.1],[-2.8,-3.1,1.4],[.4,3.8,1.6],[3.4,2.7,.8]]]
def project(P,xyz):
    q=np.c_[xyz,np.ones(len(xyz))]@P.T
    return q[:,:2]/q[:,2,None],q[:,2]
def pose(name,k):
    par,rest=PROFILES[name];rest=np.asarray(rest,float);p=np.zeros_like(rest);a=2*np.pi*k/F
    p[0]=rest[0]+np.array([.12*np.sin(a),.07*np.cos(a),.025*np.sin(2*a)])
    for i,j in enumerate(par[1:],1):
        v=rest[i]-rest[j];theta=(.12 if name=="plant" else .28)*np.sin(a+.67*i);phi=(.10 if name=="plant" else .21)*np.cos(a-.41*i)
        c,s=np.cos(theta),np.sin(theta);R=np.array([[c,0,s],[0,1,0],[-s,0,c]])
        c,s=np.cos(phi),np.sin(phi);S=np.array([[c,-s,0],[s,c,0],[0,0,1]])
        p[i]=p[j]+S@R@v
    return p
def render(name,P,p,frame,view,occlude=True,noise=False):
    par,_=PROFILES[name];uv,depth=project(P,p)
    im=np.full((W,W,3),[20,33,43],np.uint8)
    for i in sorted(range(1,len(par)),key=lambda i:-(depth[i]+depth[par[i]])):
        cv2.line(im,tuple(np.round(uv[i]).astype(int)),tuple(np.round(uv[par[i]]).astype(int)),(102,122,139),6,cv2.LINE_AA)
    for i in np.argsort(-depth):
        cv2.circle(im,tuple(np.round(uv[i]).astype(int)),5,tuple(int(x) for x in COLORS[i]),-1)
    # Actual raster occluder, not oracle deletion of point coordinates.
    if occlude and view==1 and frame in (2,5,8,11):
        cv2.rectangle(im,(101,85),(142,170),(68,78,89),-1)
    if noise:
        rng=np.random.default_rng(7200+frame*11+view)
        im=np.clip(im.astype(float)+rng.normal(0,3.,im.shape),0,255).astype(np.uint8)
    return im
def detect(im,n):
    p=im.astype(np.int16);out=np.full((n,2),np.nan)
    for i,c in enumerate(COLORS[:n]):
        d=np.sum((p-c.astype(np.int16)).astype(np.int32)**2,axis=-1)
        yy,xx=np.where(d<16**2)
        if len(xx)>=9:out[i]=[xx.mean(),yy.mean()]
    return out
def dlt(obs):
    A=[]
    for P,v in zip(CAMS[:3],obs):
        if np.isfinite(v).all():A.extend([v[0]*P[2]-P[0],v[1]*P[2]-P[1]])
    if len(A)<4:return np.full(3,np.nan)
    _,_,V=np.linalg.svd(A);h=V[-1]
    if abs(h[3])<1e-10:return np.full(3,np.nan)
    return h[:3]/h[3]
def fill(x):
    result=x.copy()
    for i in range(x.shape[1]):
        good=np.flatnonzero(np.isfinite(x[:,i]).all(1))
        if len(good)<2:raise RuntimeError("underobserved joint")
        for a in range(3):result[:,i,a]=np.interp(np.arange(F),good,x[good,i,a])
    return result
def fit(initial,obs,par,lengths):
    n=len(par)
    def residual(q):
        x=q.reshape(n,3);r=[]
        for P,o in zip(CAMS[:3],obs):
            pred,z=project(P,x);valid=np.isfinite(o).all(1)
            r.extend((pred[valid]-o[valid]).ravel()/1.5)
        # Strong but not exact shared morphology prior; no true lengths.
        for i,j in enumerate(par[1:],1):r.append((np.linalg.norm(x[i]-x[j])-lengths[i-1])/.012)
        r.extend(((x-initial)/.15).ravel())
        return np.asarray(r)
    res=least_squares(residual,initial.ravel(),max_nfev=70,loss="soft_l1",f_scale=2.)
    return res.x.reshape(n,3),int(res.nfev)
def lengths(par,p):
    return np.array([np.linalg.norm(p[i]-p[j]) for i,j in enumerate(par[1:],1)])
def glb(path,name,p):
    par,_=PROFILES[name];s=trimesh.Scene()
    for i,q in enumerate(p):
        m=trimesh.creation.icosphere(subdivisions=1,radius=.045);m.apply_translation(q);m.visual.face_colors=np.r_[COLORS[i],255];s.add_geometry(m,node_name=f"joint-{i}",geom_name=f"joint-{i}")
        if i:
            j=par[i];m=trimesh.creation.cylinder(radius=.025,segment=np.stack([p[j],q]),sections=12);m.visual.face_colors=[135,155,175,255];s.add_geometry(m,node_name=f"bone-{i}",geom_name=f"bone-{i}")
    s.export(path)
def stats(name,ref,p,held,obs):
    par,_=PROFILES[name];delta=p[held]-ref[held];rms=float(np.sqrt(np.mean(np.sum(delta*delta,axis=-1))))
    ls=np.stack([lengths(par,x) for x in p]);target=np.stack([lengths(par,x) for x in ref])
    pix=[]
    for k in held:
        uv,_=project(CAMS[3],p[k]);gt,_=project(CAMS[3],ref[k]);pix.extend(np.linalg.norm(uv-gt,axis=1))
    return {"held_pose_joint_rmse_world":rms,"held_view_projection_mean_px":float(np.mean(pix)),"held_view_projection_p95_px":float(np.quantile(pix,.95)),"length_relative_mae":float(np.mean(np.abs(ls-target)/np.maximum(target,1e-12))),"length_temporal_std_mean":float(np.mean(np.std(ls,axis=0)))}
def overlay(a,b):
    x=np.asarray(a);y=np.asarray(b);bg=np.array([20,33,43])
    m=(np.abs(x.astype(int)-bg).max(-1)>25);n=(np.abs(y.astype(int)-bg).max(-1)>25)
    q=(.5*x+.5*y).astype(np.uint8);q[m&~n]=[69,200,245];q[n&~m]=[255,137,80]
    return q
def main(out):
    out.mkdir(parents=True,exist_ok=True);start=time.monotonic();allrows=[];hold=[2,5,8,11];train=[k for k in range(F) if k not in hold]
    board=Image.new("RGB",(3*W+24,4*(W+40)+38),"#101820");d=ImageDraw.Draw(board)
    for j,txt in enumerate(["Original held camera","Difference overlay","Shared morphology replay"]):d.text((8+j*(W+4),10),txt,fill="white")
    for row,name in enumerate(PROFILES):
        folder=out/name;folder.mkdir(exist_ok=True);par,_=PROFILES[name];ref=np.stack([pose(name,k) for k in range(F)])
        observed=[]
        for k in range(F):
            ims=[]
            for v,P in enumerate(CAMS[:3]):
                im=render(name,P,ref[k],k,v,True,True)
                fn=folder/f"input-{k:02d}-{v}.png";Image.fromarray(im).save(fn);ims.append(detect(np.asarray(Image.open(fn)),len(par)))
            observed.append(ims)
        observed=np.asarray(observed);raw=np.stack([np.stack([dlt(observed[k,:,i]) for i in range(len(par))]) for k in range(F)])
        base=fill(raw);valid=np.isfinite(raw).all(-1)
        # Freeze pooled lengths exclusively from discovery poses, no held truth.
        ls=np.array([np.where(valid[k,1:]&valid[k,np.array(par[1:])],lengths(par,base[k]),np.nan) for k in train])
        shared=np.nanmedian(ls,axis=0)
        assert np.isfinite(shared).all() and np.all(shared>.01)
        frozen={"parents":par,"pooled_discovery_lengths":shared.tolist(),"train_frames":train,"held_pose_frames":hold,"camera_matrices":np.asarray(CAMS[:3]).tolist(),"known_correspondence":"RGB joint markers; not automatic detection"}
        dump(folder/"frozen.json",frozen)
        fits=[];calls=[]
        for k in range(F):
            q,n=fit(base[k],observed[k],par,shared);fits.append(q);calls.append(n)
        fits=np.array(fits)
        # Strict time-gap case: fit only discovery poses, interpolate those;
        # held input images are NOT consumed by this temporal prediction.
        temporal=PchipInterpolator(train,fits[train],axis=0,extrapolate=False)(np.clip(np.arange(F),min(train),max(train)))
        result={"independent":stats(name,ref,base,hold,observed),"shared":stats(name,ref,fits,hold,observed),"no_held_frame_inputs":stats(name,ref,temporal,hold,observed)}
        result["raw_triangulated_fraction"]=float(valid.mean());result["observation_visibility_fraction"]=float(np.isfinite(observed).all(-1).mean());result["fit_nfev"]=calls
        k=5;gt=render(name,CAMS[3],ref[k],k,3,False);pred=render(name,CAMS[3],fits[k],k,3,False)
        y=38+row*(W+40)
        for j,im in enumerate([gt,overlay(gt,pred),pred]):board.paste(Image.fromarray(im),(8+j*(W+4),y))
        d.text((8,y+W+3),name+" | 3D RMSE "+format(result["shared"]["held_pose_joint_rmse_world"],".4f")+" | held camera",fill="white")
        glb(folder/"original-pose5.glb",name,ref[k]);glb(folder/"independent-pose5.glb",name,base[k]);glb(folder/"shared-pose5.glb",name,fits[k])
        np.savez_compressed(folder/"tracks.npz",reference=ref,observations=observed,independent=base,shared=fits,temporal=temporal,valid=valid)
        dump(folder/"parameters.json",{"parents":par,"lengths":shared.tolist(),"frames":fits.tolist(),"camera_matrices":np.asarray(CAMS).tolist(),"native_admission":False})
        for k in hold:Image.fromarray(render(name,CAMS[3],ref[k],k,3,False)).save(folder/f"held-original-{k:02d}.png");Image.fromarray(render(name,CAMS[3],fits[k],k,3,False)).save(folder/f"held-replay-{k:02d}.png")
        allrows.append({"profile":name,**result,"frozen_sha256":hashlib.sha256((folder/"frozen.json").read_bytes()).hexdigest()})
    board.save(out/"comparison.png")
    receipt={"scope":"original calibrated skeletal proxies with coded correspondence; no real-human recognition, skin, biological or physical machine qualification","held_poses":hold,"held_camera":3,"temporal_method":"PCHIP on discovery-only fitted tracks; terminal gap clamped","results":allrows,"elapsed_s":time.monotonic()-start,"peak_rss_kib":int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),"opencv":cv2.__version__,"native_admission":False}
    dump(out/"receipt.json",receipt);print("SPECIALISTS",json.dumps(receipt),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);a=p.parse_args();main(a.out)
