#!/usr/bin/env python3
"""Captured CC0 object image/video observations. No metric camera or 3D truth."""
import argparse,hashlib,io,json,subprocess,tarfile,time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageOps,ImageDraw

def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def bundle(root):
    m=json.loads((root/"bundle-manifest.json").read_text())
    r=json.loads((root/"candidate.json").read_text())
    assert r["state"]=="candidate-unapproved" and r["catalog_promotion"]=="NOT_RUN" and m["license"]["observed_spdx_id"]=="CC0-1.0"
    raw=(root/"model.tar.gz").read_bytes()
    assert len(raw)<=10000000 and sha(raw)==m["archive"]["sha256"]==r["archive_sha256"]
    assert len(m["files"])==1
    d=m["files"][0]
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as t:
        members=t.getmembers();assert len(members)==1 and members[0].isfile() and members[0].name==d["path"]
        assert members[0].size==d["size_bytes"]<=8000000
        data=t.extractfile(members[0]).read()
    assert sha(data)==d["sha256"]==r["file_sha256"]
    return m,r,data
def resize(im,edge=384):
    w,h=im.size;s=edge/max(w,h)
    return np.asarray(im.resize((max(1,round(w*s)),max(1,round(h*s))),Image.Resampling.LANCZOS).convert("RGB"))
def masks(rgb):
    h,w=rgb.shape[:2];outs=[]
    # Two predeclared center rectangle prompts; do not tune on individual pixels.
    for margin in (.08,.18):
        x,y=max(1,int(w*margin)),max(1,int(h*margin));rect=(x,y,w-2*x,h-2*y)
        seg=np.zeros((h,w),np.uint8)
        cv2.setRNGSeed(123)
        cv2.grabCut(rgb,seg,rect,np.zeros((1,65),np.float64),np.zeros((1,65),np.float64),5,cv2.GC_INIT_WITH_RECT)
        fg=np.isin(seg,[cv2.GC_FGD,cv2.GC_PR_FGD]).astype(np.uint8)
        n,labels,stats,_=cv2.connectedComponentsWithStats(fg,8)
        if n>1:fg=(labels==1+np.argmax(stats[1:,cv2.CC_STAT_AREA])).astype(np.uint8)
        outs.append(fg.astype(bool))
    return outs
def iou(a,b):return float((a&b).sum()/max(1,(a|b).sum()))
def fit_profile(mask,out):
    ys=np.flatnonzero(mask.any(axis=1))
    if len(ys)<20:return None
    h,w=mask.shape;left=np.array([np.flatnonzero(mask[y])[0] for y in ys],float)
    right=np.array([np.flatnonzero(mask[y])[-1] for y in ys],float)
    # The outer profile is a conditional axisymmetric hypothesis. Hold rows out
    # of profile parameter estimation; these are not independent captured views.
    train=np.arange(len(ys))%5!=0;held=~train
    center=float(np.median((left[train]+right[train])/2))
    t=(ys-ys[0])/max(1,ys[-1]-ys[0]);radius=np.maximum((right-left)/2,.5)
    knots=np.linspace(0,1,16);radii=np.interp(knots,t[train],radius[train])
    fitted=np.interp(t,knots,radii);render=np.zeros_like(mask);xx=np.arange(w)
    for y,r in zip(ys,fitted):render[y]=abs(xx-center)<=r
    err=float(np.mean(abs(fitted[held]-radius[held]))) if held.any() else None
    recipe={"schema":"oneirifact.public-rdte.axisymmetric-profile/v1","assumption":"upright axisymmetric exterior, camera/scale unknown; not measured depth",
            "axis_center_pixels":center,"image_height_pixels":h,"profile_y_pixels":[float(ys[0]+x*(ys[-1]-ys[0])) for x in knots],
            "radii_pixels":radii.tolist(),"units":"image pixels / normalized candidate only","interior":"UNKNOWN"}
    write(out/"profile-recipe.json",recipe)
    # New OBJ from the profile, not donor geometry. Normalize height to one unit.
    def mesh(rs):
        vertices=[];faces=[];n=48;height=max(1,ys[-1]-ys[0])
        for y,r in zip(knots,rs):
            for j in range(n):
                theta=2*np.pi*j/n;vertices.append((r*np.cos(theta)/height,1-y,r*np.sin(theta)/height))
        for i in range(len(knots)-1):
            for j in range(n):
                k=i*n+j;l=i*n+(j+1)%n;faces.extend([(k,l,l+n),(k,l+n,k+n)])
        return vertices,faces
    def obj(rs,path):
        v,f=mesh(rs);path.write_text("".join(f"v {x:.8f} {y:.8f} {z:.8f}\n" for x,y,z in v)+"".join(f"f {a+1} {b+1} {c+1}\n" for a,b,c in f))
    obj(radii,out/"profile-candidate.obj")
    edited=radii.copy();edited[6:10]*=1.15;obj(edited,out/"profile-edited.obj")
    assert sha((out/"profile-candidate.obj").read_bytes())!=sha((out/"profile-edited.obj").read_bytes())
    # independent edit alters only the specified radial control points
    return render,{"held_rows":int(held.sum()),"held_radius_mae_pixels":err,"estimated_mask_projection_iou":iou(mask,render),
        "edited_radius_control_range":[6,9],"edit_scale":1.15,"unique_inverse_proven":False,"metric_3d":"NOT_RUN"}

def photo(data,key,out):
    with Image.open(io.BytesIO(data)) as im:
        rgb=resize(ImageOps.exif_transpose(im))
    m0,m1=masks(rgb);ratio=float(m0.mean());agreement=iou(m0,m1)
    Image.fromarray(rgb).save(out/"observed.png");Image.fromarray((m0*255).astype(np.uint8)).save(out/"mask-estimate.png")
    overlay=rgb.copy();overlay[m0]=(overlay[m0].astype(np.float32)*.65+np.array([40,220,80])*.35).astype(np.uint8)
    result={"input_shape":list(rgb.shape),"foreground_fraction":ratio,"prompt_agreement_iou":agreement,
        "estimated_mask":"GrabCut, center rectangle; no truth mask","segmentation_state":"CANDIDATE" if .03<=ratio<=.85 and agreement>=.70 else "HELD"}
    panels=[rgb,overlay,np.repeat((m1*255).astype(np.uint8)[:,:,None],3,axis=2)]
    labels=["Captured photograph","Estimated foreground","Alternate prompt"]
    if key=="vase":
        f=fit_profile(m0,out)
        if f:
            render,score=f;result["profile_hypothesis"]=score
            panels.append(np.repeat((render*255).astype(np.uint8)[:,:,None],3,axis=2));labels.append("Axisymmetric projection")
    w,h=rgb.shape[1],rgb.shape[0];canvas=Image.new("RGB",(len(panels)*w,h+28),"white");dr=ImageDraw.Draw(canvas)
    for i,(p,label) in enumerate(zip(panels,labels)):canvas.paste(Image.fromarray(p),(i*w,28));dr.text((i*w+4,7),label,fill="black")
    canvas.save(out/"review.png")
    return result

def video(data,out):
    p=out/"input-temporary.webm";p.write_bytes(data)
    try:
        # Decode actual presentation-ordered frames with the pinned PyAV wheel,
        # not host-dependent ffprobe/ffmpeg executables or a guessed frame rate.
        import av
        from fractions import Fraction
        times=[];decoded=[];tb=None
        with av.open(str(p),mode="r") as container:
            if len(container.streams.video)!=1:raise ValueError("ambiguous video stream")
            stream=container.streams.video[0];w,h=stream.width,stream.height
            if not 1<=w*h<=10000000:raise ValueError("video resolution cap")
            scale=320/max(w,h);ww,hh=max(1,round(w*scale)),max(1,round(h*scale))
            for frame in container.decode(video=0):
                if len(times)>=300:raise ValueError("frame cap")
                if frame.pts is None or frame.time_base is None:raise ValueError("missing PTS")
                t=Fraction(frame.time_base)
                if tb is None:tb=t
                if t!=tb:raise ValueError("varying timestamp timebase")
                pts=int(frame.pts)
                if times and pts<=times[-1]:raise ValueError("nonincreasing decoded PTS")
                times.append(pts)
                decoded.append(frame.reformat(width=ww,height=hh,format="rgb24").to_ndarray())
        if len(times)<12:raise ValueError("insufficient decoded video frames")
        frames=np.stack(decoded);s={"time_base":str(tb)}
        gray=[cv2.cvtColor(f,cv2.COLOR_RGB2GRAY) for f in frames]
        pts=cv2.goodFeaturesToTrack(gray[0],maxCorners=240,qualityLevel=.015,minDistance=6)
        if pts is None:raise ValueError("no image feature points")
        ids=np.arange(len(pts));tracks=[{"id":int(i),"points":[{"frame":0,"xy":[float(x),float(y)]}]} for i,(x,y) in enumerate(pts[:,0,:])]
        active=pts;fb=[];snapshots={0:(ids.copy(),active.copy())}
        selected=set(np.linspace(0,len(times)-1,12,dtype=int).tolist())
        for i in range(1,len(frames)):
            if len(active)==0:break
            nxt,ok,_=cv2.calcOpticalFlowPyrLK(gray[i-1],gray[i],active,None,winSize=(19,19),maxLevel=3)
            if nxt is None:break
            back,rok,_=cv2.calcOpticalFlowPyrLK(gray[i],gray[i-1],nxt,None,winSize=(19,19),maxLevel=3)
            if back is None:break
            err=np.linalg.norm(back-active,axis=2).reshape(-1);xy=nxt[:,0,:]
            keep=(ok.reshape(-1)>0)&(rok.reshape(-1)>0)&np.isfinite(xy).all(1)&(err<=1.5)&(xy[:,0]>=0)&(xy[:,0]<ww)&(xy[:,1]>=0)&(xy[:,1]<hh)
            fb.extend(float(v) for v in err[keep]);ids=ids[keep];active=nxt[keep]
            for j,(x,y) in zip(ids,active[:,0,:]):tracks[int(j)]["points"].append({"frame":i,"xy":[float(x),float(y)]})
            if i in selected:snapshots[i]=(ids.copy(),active.copy())
        # Preserve frame timing as integer PTS with rational time base, not fps assumptions.
        write(out/"observation-track-receipt.json",{"time_base":s["time_base"],"pts":times,"coordinate_shape":[hh,ww],
            "feature_tracks":tracks,"track_kind":"image keypoints only; not object identities or metric 3D","depth":"UNKNOWN"})
        panel=Image.new("RGB",(ww*4,(hh+22)*3),"white");d=ImageDraw.Draw(panel)
        for j,i in enumerate(sorted(selected)):
            rgb=frames[i].copy()
            if i in snapshots:
                _,points=snapshots[i]
                for x,y in points[:,0,:]:cv2.circle(rgb,(round(float(x)),round(float(y))),2,(255,70,30),-1)
            x=(j%4)*ww;y=(j//4)*(hh+22);panel.paste(Image.fromarray(rgb),(x,y+20));d.text((x+3,y+3),f"Frame {i}, PTS {times[i]}",fill="black")
        panel.save(out/"review.png")
        return {"frames_decoded":len(frames),"pts_observation_count":len(times),"decoder":"PyAV 15.1.0","time_base":s["time_base"],"strictly_increasing_pts":True,
            "initial_features":len(tracks),"tracks_surviving_last_frame":sum(len(r["points"])==len(frames) for r in tracks),
            "tracks_with_10_or_more_observations":sum(len(r["points"])>=10 for r in tracks),
            "median_forward_backward_error_pixels":float(np.median(fb)) if fb else None,
            "tracked_frame_shape":[hh,ww],"metric_depth":"NOT_RUN","camera_calibration":"UNKNOWN","native_inverse":"NOT_RUN"}
    finally:p.unlink(missing_ok=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--asset",choices=("vase","instrument_photo","instrument_video"),required=True);p.add_argument("--candidate",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    cv2.setNumThreads(2);start=time.monotonic();a.out.mkdir(parents=True,exist_ok=False)
    m,r,data=bundle(a.candidate)
    assert r["logical_id"]=="oneirifact/cc0-media/"+a.asset
    metrics=video(data,a.out) if a.asset=="instrument_video" else photo(data,a.asset,a.out)
    result={"scope":"actual captured object media, uncalibrated; observation adapter diagnostic, no native or scientific reconstruction acceptance",
        "asset":a.asset,"source":r["source_metadata"],"source_sha256":r["file_sha256"],"metrics":metrics,"seconds":time.monotonic()-start,
        "quality_state":"DIAGNOSTIC_ONLY","source_code_sha256":sha(Path(__file__).read_bytes())}
    write(a.out/"report.json",result);print(json.dumps(result,indent=2),flush=True)
if __name__=="__main__":main()
