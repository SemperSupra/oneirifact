"""T: original coded synthetic articulated video controls. Observed encoded pixels
only for tracking; no natural-human/animal detection or biometric identity claim."""
import sys,json,time,resource,hashlib,subprocess,itertools
from pathlib import Path
import numpy as np
import cv2
import trimesh
from scipy.signal import savgol_filter,find_peaks
from PIL import Image,ImageDraw
import imageio_ffmpeg
W=320;S=145.;FPS=15;FRAMES=60
NAMES=["pelvis","chest","neck","head","shoulder-L","elbow-L","wrist-L","shoulder-R","elbow-R","wrist-R","hip-L","knee-L","ankle-L","hip-R","knee-R","ankle-R","mouth-up","mouth-down","eye-L","eye-R","animal-body","animal-head","animal-front-L","animal-front-R","animal-back-L","animal-back-R","object"]
ID={n:i for i,n in enumerate(NAMES)}
BONES=[("pelvis","chest"),("chest","neck"),("neck","head"),("chest","shoulder-L"),("shoulder-L","elbow-L"),("elbow-L","wrist-L"),("chest","shoulder-R"),("shoulder-R","elbow-R"),("elbow-R","wrist-R"),("pelvis","hip-L"),("hip-L","knee-L"),("knee-L","ankle-L"),("pelvis","hip-R"),("hip-R","knee-R"),("knee-R","ankle-R"),("animal-body","animal-head"),("animal-body","animal-front-L"),("animal-body","animal-front-R"),("animal-body","animal-back-L"),("animal-body","animal-back-R")]
palette=np.array([c for c in itertools.product([38,112,230],repeat=3)],np.uint8)
BG=(27,32,39); OCC=(117,117,117)
def write(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def cam(i):
    if i==0:return np.array([[1,0,0],[0,0,1],[0,-1,0]],float)
    if i==1:return np.array([[0,1,0],[0,0,1],[1,0,0]],float)
    a=.65;b=.32
    return np.array([[np.cos(a),-np.sin(a),0],[-np.sin(a)*np.sin(b),-np.cos(a)*np.sin(b),np.cos(b)],[np.sin(a)*np.cos(b),np.cos(a)*np.cos(b),np.sin(b)]])
def project(p,i):
    r=np.asarray(p)@cam(i).T
    return np.column_stack([W/2+S*r[:,0],W/2-S*r[:,1]]),r[:,2]
def scene(k):
    t=2*np.pi*k/20.;x=-.43+.13*np.sin(t*.3);y=-.30+.06*np.cos(t*.5)
    q={};q["pelvis"]=np.array([x,y,.15+.025*np.cos(2*t)])
    q["chest"]=q["pelvis"]+[0,0,.25];q["neck"]=q["chest"]+[0,0,.14];q["head"]=q["neck"]+[0,0,.13]
    for sign,side,phase in [(-1,"L",t),(1,"R",t+np.pi)]:
        q["hip-"+side]=q["pelvis"]+[0,sign*.10,-.04]
        q["knee-"+side]=q["hip-"+side]+[.28*np.sin(.5*np.sin(phase)),0,-.28*np.cos(.5*np.sin(phase))]
        a=.5*np.sin(phase)-.55*max(0,np.sin(phase))
        q["ankle-"+side]=q["knee-"+side]+[.29*np.sin(a),0,-.29*np.cos(a)]
        q["shoulder-"+side]=q["chest"]+[0,sign*.17,.05]
        q["elbow-"+side]=q["shoulder-"+side]+[-.22*np.sin(.65*np.sin(phase)),0,-.22*np.cos(.65*np.sin(phase))]
        q["wrist-"+side]=q["elbow-"+side]+[-.21*np.sin(.55*np.sin(phase)+.25),0,-.21*np.cos(.55*np.sin(phase)+.25)]
    q["mouth-up"]=q["head"]+[.065,0,-.026]
    q["mouth-down"]=q["head"]+[.065,0,-.050-.022*(1+np.sin(t*.55))]
    q["eye-L"]=q["head"]+[.065,-.045,.035];q["eye-R"]=q["head"]+[.065,.045,.035]
    q["animal-body"]=np.array([.47+.11*np.sin(t*.45),.37,-.16+.018*np.cos(t)])
    q["animal-head"]=q["animal-body"]+[.23,0,.10]
    for dx,dy,name,phase in [(.17,-.10,"front-L",t),(.17,.10,"front-R",t+np.pi),(-.17,-.10,"back-L",t+np.pi),(-.17,.10,"back-R",t)]:
        q["animal-"+name]=q["animal-body"]+[dx+.065*np.sin(phase),dy,-.30+.07*max(0,np.sin(phase))]
    q["object"]=np.array([.18*np.sin(t*.42),.02+.14*np.cos(t*.5),-.28+.10*np.sin(t*.8)])
    return np.array([q[n] for n in NAMES])
def background(view):
    im=np.zeros((W,W,3),np.uint8);im[:]=BG
    for k in range(0,W,32):
        cv2.line(im,(0,k),(W-1,k),(34,39,44),1);cv2.line(im,(k,0),(k,W-1),(34,39,44),1)
    return im
def occ_mask(view,k):
    m=np.zeros((W,W),np.uint8);x=124+int(19*np.sin(k*.10+view));y=135+view*7
    cv2.rectangle(m,(x,y),(x+19,y+96),255,-1);return m>0
def render(p,view,k,variant=False,marks=True,occlude=True,blank=False):
    im=np.zeros((W,W,3),np.uint8) if blank else background(view);mask=np.zeros((W,W),np.uint8)
    xy,z=project(p,view);xy=np.rint(xy).astype(int);primitives=[]
    for a,b in BONES:
        u,v=ID[a],ID[b];animal=a.startswith("animal")
        col=(198,130,75) if animal else (70,160,211)
        if variant:col=(75,201,156) if animal else (213,116,192)
        width=(9 if animal else 12) if variant else (8 if animal else 10)
        primitives.append((float((z[u]+z[v])/2),"line",u,v,col,width))
    for n,rad,col in [("pelvis",12,(70,160,211)),("chest",15,(70,160,211)),("head",13,(70,160,211)),("animal-body",17,(198,130,75)),("animal-head",10,(198,130,75)),("object",15,(218,177,66))]:
        j=ID[n]
        if variant:col=(75,201,156) if n.startswith("animal") else (213,116,192) if n!="object" else (90,210,220);rad=int(rad*.85+3)
        primitives.append((float(z[j]),"rect" if variant and n=="object" else "circle",j,j,col,rad))
    for _,kind,i,j,c,r in sorted(primitives,key=lambda a:a[0]):
        a=tuple(xy[i]);b=tuple(xy[j])
        if kind=="line":cv2.line(im,a,b,c,r);cv2.line(mask,a,b,255,r)
        elif kind=="rect":cv2.rectangle(im,(a[0]-r,a[1]-r),(a[0]+r,a[1]+r),c,-1);cv2.rectangle(mask,(a[0]-r,a[1]-r),(a[0]+r,a[1]+r),255,-1)
        else:cv2.circle(im,a,r,c,-1);cv2.circle(mask,a,r,255,-1)
    if marks:
        for i in np.argsort(z):
            r=2 if NAMES[i].startswith(("mouth","eye")) else 4
            cv2.circle(im,tuple(xy[i]),r,tuple(int(x) for x in palette[i]),-1);cv2.circle(mask,tuple(xy[i]),r,255,-1)
    if occlude:
        o=occ_mask(view,k);im[o]=OCC;mask[o]=0
    return im,mask>0
def encode(path,frames):
    a=np.ascontiguousarray(np.stack(frames),dtype=np.uint8);h,w=a.shape[1:3]
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r",str(FPS),"-i","-","-an","-c:v","libx264","-pix_fmt","yuv420p","-crf","13","-movflags","+faststart",str(path)],input=a.tobytes(),check=True)
def decode(path):
    p=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-hide_banner","-loglevel","error","-i",str(path),"-f","rawvideo","-pix_fmt","rgb24","-"],stdout=subprocess.PIPE,check=True)
    a=np.frombuffer(p.stdout,np.uint8).reshape(-1,W,W,3);assert len(a)==FRAMES;return a
def detect(im,last,enhanced):
    # Coded fiducial extraction only. No learned identity/person detector.
    a=im.astype(np.int16);pal=palette.astype(np.int16);lab=np.zeros((W,W),np.int16);best=np.full((W,W),1e9)
    for i,c in enumerate(pal):
        dist=np.sum((a.astype(float)-c)**2,axis=2);take=dist<best;lab[take]=i;best[take]=dist[take]
    out=np.full((len(NAMES),2),np.nan);weights=np.zeros(len(NAMES))
    for i in range(len(NAMES)):
        m=((lab==i)&(best<48**2)).astype(np.uint8);y,x=np.where(m)
        if len(x)<3:continue
        if not enhanced:out[i]=[x.mean(),y.mean()];weights[i]=1.;continue
        n,l,stats,cents=cv2.connectedComponentsWithStats(m,8)
        ids=[j for j in range(1,n) if 3<=stats[j,cv2.CC_STAT_AREA]<=95]
        if not ids:continue
        # Larger compact marker favored; track proximity resolves multiple blobs.
        def rank(j):
            area=stats[j,cv2.CC_STAT_AREA];dist=np.linalg.norm(cents[j]-last[i]) if np.isfinite(last[i]).all() else 0.
            return area-.42*dist
        j=max(ids,key=rank);out[i]=cents[j];weights[i]=min(1.,stats[j,cv2.CC_STAT_AREA]/18.)
    return out,weights
def interp(x,inds):
    y=x.copy();t=np.arange(FRAMES)
    for j in range(x.shape[1]):
        for a in range(x.shape[2]):
            good=inds[np.isfinite(x[inds,j,a])]
            if len(good)>=2:y[:,j,a]=np.interp(t,good,x[good,j,a])
            elif len(good)==1:y[:,j,a]=x[good[0],j,a]
    return y
def track(decoded,train,enhanced,temporal,kinematic):
    obs=[];confidence=[]
    for view in range(2):
        xy=np.full((FRAMES,len(NAMES),2),np.nan);w=np.zeros((FRAMES,len(NAMES)));last=np.full((len(NAMES),2),np.nan)
        for k in train:
            xy[k],w[k]=detect(decoded[view][k],last,enhanced)
            ok=np.isfinite(xy[k]).all(1);last[ok]=xy[k,ok]
        obs.append(xy);confidence.append(w)
    # Calibrated orthographic x/y and shared z, with missing-coordinate handling.
    a,b=obs;wa,wb=confidence;raw=np.full((FRAMES,len(NAMES),3),np.nan)
    raw[:,:,0]=(a[:,:,0]-W/2)/S;raw[:,:,1]=(b[:,:,0]-W/2)/S
    za=(W/2-a[:,:,1])/S;zb=(W/2-b[:,:,1])/S
    for k in train:
        for j in range(len(NAMES)):
            z=np.array([za[k,j],zb[k,j]]);w=np.array([wa[k,j],wb[k,j]]);ok=np.isfinite(z)
            if ok.any():raw[k,j,2]=np.average(z[ok],weights=np.maximum(.01,w[ok]) if enhanced else None)
    p=interp(raw,train);missing=~np.isfinite(p).all(2)
    if missing.any():
        # Missing landmarks remain explicitly unobserved, nearest rig neighbor is a hypothesis.
        for j in np.flatnonzero(missing.any(0)):
            parent=next((ID[a] for a,b in BONES if ID[b]==j),ID["head"] if NAMES[j].startswith(("eye","mouth")) else ID["pelvis"])
            for a in range(3):
                if not np.isfinite(p[:,j,a]).all():
                    values=p[:,parent,a];p[:,j,a]=np.where(np.isfinite(p[:,j,a]),p[:,j,a],np.nan_to_num(values,nan=0.))
    if temporal:p=savgol_filter(p,7,2,axis=0,mode="interp")
    lengths={}
    if kinematic:
        for a,b in BONES:
            i,j=ID[a],ID[b];valid=train[np.isfinite(raw[train,i]).all(1)&np.isfinite(raw[train,j]).all(1)]
            if len(valid)>=3:length=float(np.median(np.linalg.norm(raw[valid,j]-raw[valid,i],axis=1)))
            else:length=float(np.median(np.linalg.norm(p[train,j]-p[train,i],axis=1)))
            lengths[a+"->"+b]=length
            # Fixed learned length, no source lengths or test observations.
            if length<.015:continue
            delta=p[:,j]-p[:,i];norm=np.linalg.norm(delta,axis=1);ok=norm>1e-6
            corrected=p[:,i]+delta*length/np.maximum(norm[:,None],1e-6)
            p[ok,j]=.25*p[ok,j]+.75*corrected[ok]
    return p,raw,confidence,lengths
def tri_metrics(a,b):
    return float(np.count_nonzero(a&b)/max(1,np.count_nonzero(a|b)))
def angle(p,a,b,c):
    u=p[:,ID[a]]-p[:,ID[b]];v=p[:,ID[c]]-p[:,ID[b]]
    return np.rad2deg(np.arccos(np.clip((u*v).sum(1)/np.maximum(1e-8,np.linalg.norm(u,axis=1)*np.linalg.norm(v,axis=1)),-1,1)))
def motion_stats(p,ref,held):
    g=[]
    for side in ("L","R"):
        a=angle(p,"hip-"+side,"knee-"+side,"ankle-"+side);b=angle(ref,"hip-"+side,"knee-"+side,"ankle-"+side)
        g.extend(abs(a[held]-b[held]).tolist())
    ap=np.linalg.norm(p[:,ID["mouth-up"]]-p[:,ID["mouth-down"]],axis=1);at=np.linalg.norm(ref[:,ID["mouth-up"]]-ref[:,ID["mouth-down"]],axis=1)
    # Temporal event proxy, not clinical gait measurement.
    def cadence(q):
        counts=0
        for s in ("L","R"):counts+=len(find_peaks(q[:,ID["ankle-"+s],2],distance=9,prominence=.012)[0])
        return float(counts/(FRAMES/FPS)*60)
    return {"held_joint_rmse":float(np.sqrt(np.mean(np.sum((p[held]-ref[held])**2,axis=-1)))),"human_knee_angle_mae_deg":float(np.mean(g)),"mouth_aperture_mae":float(np.mean(abs(ap[held]-at[held]))),"ankle_peak_events_per_min":cadence(p),"reference_ankle_peak_events_per_min":cadence(ref),"animal_landmark_rmse":float(np.sqrt(np.mean(np.sum((p[held,20:26]-ref[held,20:26])**2,axis=-1)))),"object_position_rmse":float(np.sqrt(np.mean(np.sum((p[held,-1]-ref[held,-1])**2,axis=-1))))}
def model(path,p,sub=False):
    ms=[]
    for a,b in BONES:
        i,j=ID[a],ID[b];u,v=p[i],p[j];delta=v-u;length=float(np.linalg.norm(delta))
        if length<1e-6:continue
        m=trimesh.creation.cylinder(radius=.033 if sub else .027,height=length,sections=12)
        T=trimesh.geometry.align_vectors([0,0,1],delta/length);m.apply_transform(T);m.apply_translation((u+v)/2);ms.append(m)
    for n in ("head","animal-body","animal-head","object"):
        r=.105 if n=="object" else .085
        m=trimesh.creation.box(extents=[r*1.6]*3) if sub and n=="object" else trimesh.creation.icosphere(subdivisions=2,radius=r);m.apply_translation(p[ID[n]]);ms.append(m)
    trimesh.util.concatenate(ms).export(path)
def board(panels,labels,k,footer):
    h,w=panels[0].shape[:2];im=Image.new("RGB",(w*len(panels),h+53),"#17232d");d=ImageDraw.Draw(im)
    for j,(x,l) in enumerate(zip(panels,labels)):im.paste(Image.fromarray(x),(w*j,24));d.text((w*j+6,5),l,fill="white")
    d.text((6,h+30),f"Frame {k:02d} | "+footer,fill="white");return np.asarray(im)
def run(inp,out):
    t=time.monotonic();out.mkdir(parents=True,exist_ok=True);rng=np.random.default_rng(291138);ref=np.stack([scene(k) for k in range(FRAMES)])
    np.save(out/"reference-positions.npy",ref)
    for v in range(3):
        frames=[]
        for k,p in enumerate(ref):
            im,_=render(p,v,k)
            if v<2:
                # Sensor-like clutter and repeated coded false marker detections.
                for j in rng.choice(len(NAMES),3,replace=False):
                    xy=tuple(int(x) for x in rng.integers(15,W-15,2));cv2.circle(im,xy,2,tuple(int(x) for x in palette[j]),-1)
                im=np.clip(im.astype(float)+rng.normal(0,3,im.shape),0,255).astype(np.uint8)
            frames.append(im)
        encode(out/f"original-view-{v}.mp4",frames)
    decoded=[decode(out/f"original-view-{v}.mp4") for v in (0,1)]
    held=np.array([k for k in range(FRAMES) if k%5==2 or 24<=k<=28]);train=np.array([k for k in range(FRAMES) if k not in held])
    methods={"raw-centroids":(False,False,False),"association":(True,False,False),"temporal":(True,True,False),"kinematic":(True,True,True)}
    tracks={};frozen={}
    for meth,(e,s,k) in methods.items():
        p,raw,conf,lengths=track(decoded,train,e,s,k);tracks[meth]=p
        np.savez_compressed(out/(meth+".npz"),positions=p,observations=raw,confidence=np.stack(conf),train=train,held=held)
        frozen[meth]={"method":meth,"observed_3d_coordinate_fraction":float(np.isfinite(raw[train]).mean()),"estimated_bone_lengths":lengths,"track_file":meth+".npz","native_admission":False}
    # All ablations and primary full variant predeclared. No test-driven selection.
    write(out/"frozen.json",{"schema":"oneirifact.research-preprocess-temporal/v1","names":NAMES,"bones":BONES,"camera_matrices":[cam(i).tolist() for i in range(3)],"fps":FPS,"train":train.tolist(),"held":held.tolist(),"primary":"kinematic","methods":frozen,"scope":"coded synthetic 3D joint tracking; no person recognition or learned pose model"})
    metrics={}
    held_video=decode(out/"original-view-2.mp4")
    for meth,p in tracks.items():
        vals=motion_stats(p,ref,held);scores=[]
        for k in held:
            _,a=render(ref[k],2,k);_,b=render(p[k],2,k);scores.append(tri_metrics(a,b))
        vals["held_view_silhouette_iou"]=float(np.mean(scores));metrics[meth]=vals
        model(out/(meth+"-frame27.glb"),p[27])
    model(out/"original-frame27.glb",ref[27]);model(out/"replacement-frame27.glb",tracks["kinematic"][27],True)
    compare=[];subcompare=[];replayed=[];substituted=[];submetrics=[]
    for k,p in enumerate(tracks["kinematic"]):
        original=held_video[k].copy();replay,b=render(p,2,k);_,a=render(ref[k],2,k)
        middle=(original.astype(float)*.5+replay.astype(float)*.5).astype(np.uint8);middle[a&~b]=[69,200,245];middle[b&~a]=[255,137,80]
        compare.append(board([original,middle,replay],["ORIGINAL / held camera","DIFFERENCE","RECOVERED 3D"],k,"cyan missing / orange extra; coded synthetic control"));replayed.append(replay)
        layer,lmask=render(p,2,k,True,False,False,True)
        # Extract source matte from actual decoded RGB (synthetic saturated colors).
        pix=original.astype(int);matte=((pix.max(2)-pix.min(2))>54)&(pix.max(2)>95)
        matte=cv2.dilate(matte.astype(np.uint8),np.ones((3,3),np.uint8))>0
        occ=occ_mask(2,k) # calibrated original occluder; explicit known control, not inferred depth
        matte&=~occ
        clean=cv2.inpaint(original,matte.astype(np.uint8)*255,3,cv2.INPAINT_TELEA)
        naive=original.copy();naive[lmask]=layer[lmask]
        sub=clean.copy();sub[lmask&~occ]=layer[lmask&~occ];sub[occ]=original[occ]
        oracle,om=render(ref[k],2,k,True,False)
        domain=a|om|lmask
        err=lambda x:float(np.mean(np.abs(x.astype(float)-oracle.astype(float))))
        submetrics.append({"frame":k,"naive_mae":err(naive),"matte_occlusion_mae":err(sub),"naive_unchanged_background_mae":float(np.mean(abs(naive[~domain].astype(float)-original[~domain].astype(float)))),"matte_unchanged_background_mae":float(np.mean(abs(sub[~domain].astype(float)-original[~domain].astype(float)))),"matte_iou":tri_metrics(matte,a)})
        subcompare.append(board([original,naive,sub],["ORIGINAL","NAIVE SUBSTITUTE","MATTE + OCCLUSION"],k,"alternate 3D proxy; foreground occluder retained"));substituted.append(sub)
    encode(out/"recovery-comparison.mp4",compare);encode(out/"recreated.mp4",replayed);encode(out/"substitution-comparison.mp4",subcompare);encode(out/"substituted.mp4",substituted)
    Image.fromarray(compare[27]).save(out/"comparison.png");Image.fromarray(subcompare[27]).save(out/"substitution.png")
    hm=[m for m in submetrics if m["frame"] in held];keys=[k for k in hm[0] if k!="frame"]
    write(out/"receipt.json",{"schema":"oneirifact.preprocess-t/v1","scope":"original coded synthetic human and quadruped joints, object trajectory; calibrated two-view observations, third view and time gaps held; no natural recognition, facial-expression inference or clinical gait claim","held_frames":held.tolist(),"results":metrics,"predeclared_primary":"kinematic","substitution":{"held_frame_mean":{k:float(np.mean([m[k] for m in hm])) for k in keys},"frames":submetrics,"known_calibration":"foreground occluder geometry supplied, source matte extracted from encoded pixels; no learned inpainting"},"frozen_sha256":sha(out/"frozen.json"),"elapsed_s":time.monotonic()-t,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"native_admission":False})
if __name__=="__main__":run(Path(sys.argv[1]),Path(sys.argv[2]))
