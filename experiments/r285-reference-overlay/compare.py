"""R285: real reference video -> body-only pose/mask -> fixed-camera GLB overlay.
No identity estimation, original pixels/audio, clinical ROM, or per-frame fit.
"""
import argparse, hashlib, json, math, os, pathlib, sys
import numpy as np
import cv2
import mediapipe as mp
from scipy.optimize import minimize

IDS=np.array([11,12,13,14,15,16,23,24,25,26,27,28])
SIDE=((0,2,4,6,8,10),(1,3,5,7,9,11))
EDGES=((0,1),(0,2),(2,4),(1,3),(3,5),(0,6),(1,7),(6,7),(6,8),(8,10),(7,9),(9,11))
VIDEO_SHA1='1cc266f8937536c5c7c54530248ef12334baa9dd'
WEIGHT_SHA256='59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a'
REF='https://commons.wikimedia.org/w/index.php?title=File:Muscle_Strengthening_at_Home_-_Push-ups.webm&oldid=1151171144'
def digest(p,alg='sha256'):return hashlib.new(alg,p.read_bytes()).hexdigest()
def ang(a,b,c):
    v=a-b;w=c-b;den=np.linalg.norm(v)*np.linalg.norm(w)
    return float(np.degrees(np.arccos(np.clip(v@w/max(den,1e-9),-1,1))))
def check(cond,msg):
    if not cond: raise ValueError(msg)
def write(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')
def evaluate_reference(video,weights,out):
    # Deterministic sample clock; original pixels never written into outputs.
    check(video.stat().st_size==6488055 and digest(video,'sha1')==VIDEO_SHA1,'Reference bytes not admitted')
    check(digest(weights)==WEIGHT_SHA256,'Weight bytes not admitted')
    cap=cv2.VideoCapture(str(video));fps=cap.get(cv2.CAP_PROP_FPS)
    check(cap.isOpened() and 10<=fps<=120,'Video decode/clock unavailable')
    step=max(1,round(fps/8));rows=[];count=0;detected=0;shape=None
    opts=mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(weights)),running_mode=mp.tasks.vision.RunningMode.VIDEO,num_poses=1,min_pose_detection_confidence=.5,min_pose_presence_confidence=.5,min_tracking_confidence=.5,output_segmentation_masks=True)
    with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as detector:
        while count<12000:
            ok,frame=cap.read()
            if not ok:break
            idx=count;count+=1
            if idx%step:continue
            h,w=frame.shape[:2];shape=[h,w]
            check(0<h<=2160 and 0<w<=3840,'Unexpected reference size')
            t=idx/fps; rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
            result=detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),round(t*1000))
            if not result.pose_landmarks or not result.segmentation_masks:
                rows.append(None);continue
            lm=result.pose_landmarks[0];detected+=1
            pts=np.array([[lm[i].x*w,lm[i].y*h] for i in IDS],dtype=float)
            vis=np.array([min(lm[i].visibility,lm[i].presence) for i in IDS],dtype=float)
            vis=np.where((pts[:,0]>=0)&(pts[:,0]<w)&(pts[:,1]>=0)&(pts[:,1]<h),vis,0)
            if not np.isfinite(pts).all() or not np.isfinite(vis).all():
                rows.append(None);continue
            mask=np.array(result.segmentation_masks[0].numpy_view(),copy=True)
            mask=cv2.resize(mask,(w,h),interpolation=cv2.INTER_LINEAR)>.5
            if mask.mean()<.005 or mask.mean()>.85:rows.append(None);continue
            # No face landmarks retained, no raw/identifiable photo textures emitted.
            sides=[]
            for side in SIDE:
                s,e,wr,hip,k,ank=pts[list(side)]
                visible=bool(np.min(vis[list(side)])>=.5)
                horizontal=abs(s[0]-hip[0])>=.8*abs(s[1]-hip[1]) and abs(hip[0]-ank[0])>=.7*abs(hip[1]-ank[1])
                wrist_below=wr[1]-s[1]>=3
                knee=ang(hip,k,ank);elbow=ang(s,e,wr)
                sides.append((visible and horizontal and wrist_below and knee>=120,elbow))
            rows.append(dict(t=t,xy=pts,vis=vis,mask=mask,sides=sides))
    cap.release()
    stats=dict(decoded_frames=count,sampled_frames=len(rows),detected_frames=detected,frame_size=shape,fps=fps,reference_sha256=digest(video),weights_sha256=digest(weights))
    write(out/'reference-detection.json',stats)
    # Select a single uninterrupted reference-only bout with arm movement.
    # Adjacent cuts/large jumps cannot be pooled into a fake repetition.
    options=[]
    for side in range(2):
        run=[]
        def finish():
            if len(run)<16:return
            for start in range(0,len(run)-15,4):
                x=run[start:start+64]
                if len(x)<16:continue
                angles=np.array([r['sides'][side][1] for r in x])
                span=float(np.percentile(angles,90)-np.percentile(angles,10))
                if span<20 or np.min(angles)>150:continue
                # Prefer more observed movement, then longer contiguous coverage.
                options.append((span+.15*len(x),side,x))
        for r in rows+[None]:
            valid=r is not None and r['sides'][side][0]
            if valid and run:
                old=run[-1];ix=list(SIDE[side])
                center=np.mean(r['xy'][ix],axis=0);prev=np.mean(old['xy'][ix],axis=0)
                body=np.linalg.norm(old['xy'][ix[0]]-old['xy'][ix[3]])
                if r['t']-old['t']>.3 or np.linalg.norm(center-prev)>.5*max(body,10):
                    finish();run=[]
            if valid:run.append(r)
            else:finish();run=[]
    check(options,'NO_QUALIFIED_CONTIGUOUS_PUSHUP_BOUT: preserve detection receipt; never substitute synthetic reference')
    _,side,rows=max(options,key=lambda x:x[0])
    xy=np.stack([r['xy'] for r in rows]);vis=np.stack([r['vis'] for r in rows]);t=np.array([r['t'] for r in rows])
    mask=np.stack([r['mask'] for r in rows]);stats.update(side='left' if side==0 else 'right',bout_start_s=float(t[0]),bout_end_s=float(t[-1]),bout_samples=len(t))
    # Restrict comparison to consistent reliable landmarks. All other observations are UNKNOWN.
    valid=vis>=.5
    check(np.all(valid[:,list(SIDE[side])]),'Primary side coverage lost')
    return t,xy,vis,valid,mask,side,stats

def project(x,yaw,pitch):
    a,b=np.radians([yaw,pitch]);c,s=np.cos(a),np.sin(a)
    # Weak perspective, fixed camera yaw and pitch; no per-frame warps.
    h=x[...,0]*c+x[...,2]*s;depth=-x[...,0]*s+x[...,2]*c
    v=-(x[...,1]*np.cos(b)-depth*np.sin(b))
    return np.stack([h,v],axis=-1)

def interpolate(seq,phase):
    phase=np.mod(phase,1.0)*(len(seq)-1)
    lo=np.floor(phase).astype(int);hi=np.minimum(lo+1,len(seq)-1)
    alpha=(phase-lo).reshape((-1,)+(1,)*(seq.ndim-1))
    return (1-alpha)*seq[lo]+alpha*seq[hi]

def affine_fit(pred,obs,valid):
    a=pred[valid];b=obs[valid];check(len(a)>=12,'Too few visible fit landmarks')
    ac=a.mean(0);bc=b.mean(0);av=a-ac;bv=b-bc
    s=float(np.sum(av*bv)/max(np.sum(av*av),1e-12))
    if not np.isfinite(s) or not 15<=s<=3000:return None
    return s,bc-s*ac

def rms(a,b,valid):
    check(int(valid.sum())>0,'No observed samples')
    return float(np.sqrt(np.mean(np.sum((a[valid]-b[valid])**2,axis=-1))))

def fit(joints,t,xy,valid,cut):
    dt=t-t[0]
    def evalp(p,details=False):
        yaw,pitch,phase,period=p
        pos=interpolate(joints,dt/period+phase)
        pred=project(pos,yaw,pitch)
        a=affine_fit(pred[:cut],xy[:cut],valid[:cut])
        if a is None:return 1e8 if not details else None
        scale,trans=a;proj=pred*scale+trans
        train=rms(proj[:cut],xy[:cut],valid[:cut])
        return (proj,scale,trans,train) if details else train
    best=(1e8,None)
    for yaw in range(0,360,30):
      for pitch in (-20,0,20):
       for phase in np.arange(0,1,.125):
        for period in (1,1.5,2,2.5,3,4,5,6,8):
         p=[yaw,pitch,float(phase),period];v=evalp(p)
         if v<best[0]:best=(v,p)
    check(best[1] is not None,'No positive-scale fixed-camera alignment')
    opt=minimize(evalp,best[1],method='Powell',bounds=[(0,360),(-35,35),(0,1),(.75,10)],options={'maxiter':35,'xtol':.0005})
    p=opt.x if opt.fun<best[0] else np.array(best[1])
    pred,scale,trans,train=evalp(p,True)
    hold=rms(pred[cut:],xy[cut:],valid[cut:])
    return p,pred,scale,trans,train,hold

def selftest():
    rng=np.random.default_rng(7)
    q=rng.normal(size=(49,12,3))*.2
    t=np.arange(24)/8
    xyz=interpolate(q,t/2+.25);x=project(xyz,90,0)*120+np.array([160,90])
    ok=np.ones(x.shape[:2],dtype=bool)
    s,trans=affine_fit(project(xyz,90,0)[:16],x[:16],ok[:16])
    check(abs(s-120)<1e-9 and rms(project(xyz,90,0)*s+trans,x,ok)<1e-8,'Known camera recovery failed')
    check(rms(x[:,[1,0,3,2,5,4,7,6,9,8,11,10]],x,ok)>5,'Swapped-joint negative not detected')
    check(rms(np.roll(x,3,axis=0),x,ok)>5,'Temporal-shift negative not detected')
    try: rms(x,x,np.zeros_like(ok))
    except ValueError:pass
    else:raise AssertionError('Occluded input was falsely admitted')
    return {'known_camera_recovery':'PASS','swapped_joint_negative':'PASS','temporal_shift_negative':'PASS','zero_visibility_negative':'PASS'}

def line(img,pts,visible,color):
    for a,b in EDGES:
        if visible[a] and visible[b]:
            cv2.line(img,tuple(np.rint(pts[a]).astype(int)),tuple(np.rint(pts[b]).astype(int)),color,1,cv2.LINE_AA)
    for i,p in enumerate(pts):
        if visible[i]:cv2.circle(img,tuple(np.rint(p).astype(int)),2,color,-1,cv2.LINE_AA)

def surface(vertices,faces,w,h,p,scale,trans):
    v=project(vertices,p[0],p[1])*scale+trans
    pts=np.clip(np.rint(v),-100000,100000).astype(np.int32)
    check(len(faces)<=200000 and faces.max()<len(v),'Invalid triangle budget')
    # Union of individually projected actual source triangles, not a convex hull.
    mask=np.zeros((h,w),np.uint8)
    for f in faces:
        tri=pts[f]
        if tri[:,0].max()>=0 and tri[:,0].min()<w and tri[:,1].max()>=0 and tri[:,1].min()<h:
            cv2.fillConvexPoly(mask,tri,1)
    return mask.astype(bool)

def compare(replay,model,t,xy,valid,refmask,side,stats,out,cut):
    ident=model['id'];check(model['landmark_ids']==IDS.tolist(),'Semantic mapping mismatch')
    joints=np.array(model['joints'],dtype=float)
    check(joints.shape==(model['frames'],12,3) and np.isfinite(joints).all(),'Invalid model trajectory')
    raw=replay/model['glb'];check(digest(raw)==model['glb_sha256'],'GLB source mismatch')
    points=np.fromfile(replay/(ident+'.vertices.f32'),dtype='<f4').reshape(model['frames'],model['vertices'],3)
    faces=np.fromfile(replay/(ident+'.faces.u32'),dtype='<u4').reshape(-1,3)
    check(len(faces)==model['faces'] and np.isfinite(points).all(),'Replay geometry malformed')
    p,pred,scale,trans,train,hold=fit(joints,t,xy,valid,cut)
    h,w=refmask.shape[1:];norm=float(np.median(np.linalg.norm(xy[:,SIDE[side][0]]-xy[:,SIDE[side][3]],axis=1)))
    check(norm>5,'Too-small torso in image')
    traj_phase=(t-t[0])/p[3]+p[2]
    samples=interpolate(points,traj_phase)
    video=out/(ident+'-silhouette-overlay.mp4')
    writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'mp4v'),float(1/np.median(np.diff(t))),(3*w,2*h))
    check(writer.isOpened(),'Video encoder unavailable')
    ious=[];frames=[];perjoint=[]
    for i in range(len(t)):
        m=surface(samples[i],faces,w,h,p,scale,trans);ref=refmask[i]
        inter=int((m&ref).sum());union=int((m|ref).sum());check(union>0,'Empty reference/model comparison')
        ious.append(inter/union)
        left=np.full((h,w,3),30,np.uint8);left[ref]=(155,155,155);line(left,xy[i],valid[i],(80,240,120))
        mid=np.full((h,w,3),30,np.uint8);mid[m]=(190,125,50);line(mid,pred[i],valid[i],(255,210,80))
        right=np.full((h,w,3),30,np.uint8);right[ref]=(100,100,100);right[m]=(190,105,40);right[m&ref]=(90,160,100)
        line(right,xy[i],valid[i],(80,240,120));line(right,pred[i],valid[i],(255,210,80))
        for a,b,v in zip(xy[i],pred[i],valid[i]):
            if v:cv2.line(right,tuple(a.astype(int)),tuple(b.astype(int)),(80,80,240),1,cv2.LINE_AA)
        img=np.vstack([np.hstack([left,mid,right]),np.full((h,3*w,3),22,np.uint8)])
        for j,label in enumerate(('REAL VIDEO MASK','ONEIRIFACT GLB','FIXED CAMERA OVERLAY')):
            cv2.putText(img,label,(j*w+5,h+20),cv2.FONT_HERSHEY_SIMPLEX,.42,(230,230,230),1,cv2.LINE_AA)
        split='FIT' if i<cut else 'HELD TEMPORAL'
        cv2.putText(img,ident+' | '+split+' | t='+format(t[i],'.2f')+'s | IoU='+format(ious[-1],'.3f'),(8,h+45),cv2.FONT_HERSHEY_SIMPLEX,.5,(230,230,230),1,cv2.LINE_AA)
        cv2.putText(img,'Green: reference landmarks | cyan: model | red: residual',(8,h+68),cv2.FONT_HERSHEY_SIMPLEX,.42,(230,230,230),1,cv2.LINE_AA)
        cv2.putText(img,'CDC public-domain instructional reference; derived silhouette only, no original pixels/audio',(8,h+92),cv2.FONT_HERSHEY_SIMPLEX,.4,(210,210,210),1,cv2.LINE_AA)
        writer.write(img)
        err=np.linalg.norm(pred[i]-xy[i],axis=1)
        perjoint.append([float(v) if use else None for v,use in zip(err,valid[i])])
        if i>=cut:frames.append((float(np.mean(err[valid[i]])),i,img.copy()))
    writer.release()
    check(video.stat().st_size>1000,'No actual encoded video')
    worst=sorted(frames,key=lambda x:x[0],reverse=True)[:3]
    for k,(_,i,img) in enumerate(worst):
        check(cv2.imwrite(str(out/(ident+'-held-outlier-'+str(k+1)+'.png')),img),'PNG write failed')
    idx=list(SIDE[side]);s,e,wr=idx[:3]
    a=np.array([ang(x[s],x[e],x[wr]) for x in xy]);b=np.array([ang(x[s],x[e],x[wr]) for x in pred])
    return dict(id=ident,fixture=model['fixture'],clip=model['clip'],source_sha256=model['source_sha256'],glb_sha256=model['glb_sha256'],camera=dict(yaw_deg=float(p[0]),pitch_deg=float(p[1]),phase=float(p[2]),period_s=float(p[3]),pixels_per_source_meter=scale,translation_px=trans.tolist()),train_rmse_px=train,held_rmse_px=hold,held_normalized_rmse=hold/norm,fit_count=cut,held_count=len(t)-cut,held_mean_silhouette_iou=float(np.mean(ious[cut:])),reference_elbow_angle_range_deg=[float(a.min()),float(a.max())],model_projected_elbow_angle_range_deg=[float(b.min()),float(b.max())],held_elbow_angle_mae_deg=float(np.mean(abs(a[cut:]-b[cut:]))),per_frame_residual_px=perjoint,per_frame_iou=ious,video=video.name,video_sha256=digest(video),worst_held_frames=[int(i) for _,i,_ in worst],verdict='DIAGNOSTIC_ONLY_UNCALIBRATED_SINGLE_VIEW')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('video',type=pathlib.Path);ap.add_argument('weights',type=pathlib.Path);ap.add_argument('replay',type=pathlib.Path);ap.add_argument('out',type=pathlib.Path);a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    negative=selftest();write(a.out/'negative-controls.json',negative)
    t,xy,vis,valid,masks,side,stats=evaluate_reference(a.video,a.weights,a.out)
    cut=int(len(t)*.7);check(cut>=10 and len(t)-cut>=5,'Temporal holdout too small')
    write(a.out/'reference-observations.json',dict(source=REF,credit='Centers for Disease Control and Prevention, Muscle Strengthening at Home - Push-ups, 2017; public-domain US federal work',status='2D_POSE_ESTIMATOR_OBSERVATIONS_NOT_GROUND_TRUTH',stats=stats,times_s=t.tolist(),landmark_ids=IDS.tolist(),xy_px=xy.tolist(),visibility=vis.tolist(),valid=valid.tolist(),fit_frame_count=cut,held_frame_count=len(t)-cut))
    models=json.loads((a.replay/'models.json').read_text())['reports']
    check(len(models)==4,'Expected actual native and three authored source comparisons')
    reports=[]
    for m in models:
        reports.append(compare(a.replay,m,t,xy,valid,masks,side,stats,a.out,cut))
        print('R285_REFERENCE_OVERLAY',m['id'],reports[-1]['held_rmse_px'],reports[-1]['held_mean_silhouette_iou'],flush=True)
    write(a.out/'receipt.json',dict(schema='oneirifact.r285.real-video-overlay/v1',source_commit=os.getenv('GITHUB_SHA','LOCAL'),status='REAL_REFERENCE_PIPELINE_EXECUTED_NOT_BIOMECHANICAL_ACCEPTANCE',reference=REF,stats=stats,negative_controls=negative,models=reports,limitations=['single uncalibrated low-resolution video','pose and silhouette estimates are not measured truth','temporal holdout within one subject, not participant holdout','no per-frame geometry or pose fitting','2D elbow angles only, not clinical wrist/scapula or hidden anatomy','no original photographic pixels/audio or identity output','native and authored same-source comparison is diagnostic, not release qualification']))
if __name__=='__main__':main()
