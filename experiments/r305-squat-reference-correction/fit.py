"""Reference-driven, bounded squat arm-track adaptation on real admitted video.
Single baseline camera and phase frozen; actual mesh and held reference comparison.
No production, clinical, participant or continuous clearance claim.
"""
import argparse,hashlib,importlib.util,json,math,pathlib,sys
import cv2,numpy as np,mediapipe as mp
from scipy.spatial.transform import Rotation
from PIL import Image,ImageDraw,ImageFont
SIDES=("L","R")
DEGREES=(0,-30,-45,-60,-75,-90,30)
ELBOW=(0,-15,15)
# GLB rig semantics match the previously qualified R304/R285 joint mapping.
NAMES=[n+"."+s for n in ("upperarm01","lowerarm01","wrist","upperleg01","lowerleg01","foot") for s in SIDES]
PHASES=np.arange(49)/48.
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def load(n,p):
    spec=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def patch(m,clip,arm,elbow):
    # Rotate only two pairs of named local rotation output accessors.
    # An offset about bind-frame X is an explicit sagittal pose hypothesis.
    b=bytearray(m.raw);ranges=[];uses={}
    for anim in m.g["animations"]:
        for c in anim["channels"]:
            ix=anim["samplers"][c["sampler"]]["output"];uses[ix]=uses.get(ix,0)+1
    anim=m.clips[clip]
    for s in SIDES:
        for name,degree in (("upperarm01",arm),("lowerarm01",elbow)):
            if not degree:continue
            j=m.n[name+"."+s];c=next(c for c in anim["channels"] if c["target"]=={"node":m.js[j],"path":"rotation"})
            ix=anim["samplers"][c["sampler"]]["output"];a,dt,k,off,stride=m.layout(ix)
            assert uses[ix]==1 and dt==np.dtype("<f4") and k==4 and stride==16
            axis=m.bind[m.parents[j],:3,:3].T@np.array([1.,0.,0.]);axis/=np.linalg.norm(axis)
            q=(Rotation.from_rotvec(axis*np.radians(degree))*Rotation.from_quat(m.acc(ix))).as_quat().astype("<f4").tobytes()
            lo=m.offset+off;hi=lo+len(q);assert all(hi<=x or lo>=y for x,y in ranges)
            b[lo:hi]=q;ranges.append((lo,hi))
    at=0
    for lo,hi in sorted(ranges):
        assert b[at:lo]==m.raw[at:lo];at=hi
    assert b[at:]==m.raw[at:]
    return bytes(b),ranges
def replay(m,clip):
    # Same 49-phase interpolation convention as R304 reference comparison.
    joints=[];points=[]
    for f in PHASES:
        p,w=m.pose(clip,float(f));points.append(p);joints.append(w[[m.n[n] for n in NAMES],:3,3])
    return np.stack(joints),np.stack(points)
def camera(p,c):
    return [c["yaw_deg"],c["pitch_deg"],c["phase"],c["period_s"]],c["pixels_per_source_meter"],np.array(c["translation_px"])
def contact(g,m,clip,phases,baseline=None):
    rows=[]
    for i,f in enumerate(phases):
        r,p,w=g.state(m,clip,float(f));rows.append(r)
    return rows
def guards(b,c):
    flags=[]
    for i,(old,new) in enumerate(zip(b,c)):
        for s in SIDES:
            a,z=old[s],new[s]
            for key in ("transverse_pairs","thumb_transverse_pairs"):
                if z[key]>a[key]:flags.append([i,s,key])
            # Compare local edge tails; allow 0.05 relative ratio numerical tolerance.
            # Not a clinical threshold. Wrist joint angle should not change substantially.
            if abs(z["wrist_axis_deg"]-a["wrist_axis_deg"])>5:flags.append([i,s,"wrist_axis"])
            for n in ("wrist","upperarm01"):
                if z[n+"_edge_p05"]<a[n+"_edge_p05"]-.05:flags.append([i,s,n+"_compression"])
                if z[n+"_edge_p95"]>a[n+"_edge_p95"]+.05:flags.append([i,s,n+"_stretch"])
    return flags
def observations(bench,media,weights,ids,expected):
    opts=mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(weights)),running_mode=mp.tasks.vision.RunningMode.IMAGE,num_poses=1,min_pose_detection_confidence=.5,min_pose_presence_confidence=.5,output_segmentation_masks=True)
    target=set(ids);masks={}
    with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as det:
        for index,t,rgb in bench.frames(media,"video"):
            if index not in target:continue
            h,w=rgb.shape[:2];r=det.detect(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb));assert r.pose_landmarks and r.segmentation_masks
            mask=cv2.resize(np.array(r.segmentation_masks[0].numpy_view(),copy=True),(w,h),interpolation=cv2.INTER_LINEAR)>.5
            old=expected[index];assert abs(t-old["time_s"])<1e-8 and abs(mask.mean()-old["mask_coverage"])<1e-8
            lm=r.pose_landmarks[0]
            xy=np.array([[lm[i].x*w,lm[i].y*h] for i in bench.IDS])
            valid=np.array(old["valid"],bool)
            assert np.max(np.abs(xy[valid]-np.array(old["xy_px"])[valid]))<.001
            masks[index]=mask
            if len(masks)==len(ids):break
    assert len(masks)==len(ids)
    return np.stack([masks[i] for i in ids])
def main(donor,inputs,baseout,work,out,head):
    out.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(donor/"experiments/r291-residual-hand"));from solve import Geometry
    from audit import Model
    bench=load("bench",donor/"experiments/r304-reference-bench/bench.py")
    mod=load("compare",donor/"experiments/r285-reference-overlay/compare.py")
    receipt=json.loads((baseout/"receipt.json").read_bytes());sel=json.loads((baseout/"selected-bout.json").read_bytes())
    ref=json.loads((baseout/"observations.json").read_bytes());entry=ref["source"]
    media=work/"reference.webm";weights=work/"pose.task"
    assert receipt["verdict"]=="ACTUAL_FIXED_CAMERA_TEMPORAL_OVERLAY_DIAGNOSTIC" and bench.sha(media,"sha1")==entry["sha1"] and bench.sha(weights)==bench.WEIGHT
    records={r["frame"]:r for r in ref["rows"]};ids=sel["frame_ids"];cut=sel["fit_frames"];assert len(ids)-cut==sel["held_frames"] and cut>=10 and len(ids)-cut>=5
    # Reconstruct the reference mask from admitted media, not compressed overlay frames.
    masks=observations(bench,media,weights,ids,records)
    times=np.array([records[i]["time_s"] for i in ids]);xy=np.array([records[i]["xy_px"][:12] for i in ids]);valid=np.array([records[i]["valid"][:12] for i in ids])
    train_ids=ids[:cut];held_ids=ids[cut:];assert not set(train_ids)&set(held_ids)
    models=json.loads((inputs/"models.json").read_bytes())["reports"];reports=[]
    for desc in models:
        name=desc["id"];clip=desc["clip"];source=inputs/desc["glb"]
        assert sha(source)==desc["glb_sha256"];m=Model(source.read_bytes());g=Geometry(m)
        prior=next(x for x in receipt["comparisons"] if x["id"]==name)
        cam,scale,trans=camera(prior,prior["camera"]);phase=(times-times[0])/cam[3]+cam[2]
        j,p=replay(m,clip)
        independent=np.asarray(desc["joints"]);assert j.shape==independent.shape and np.max(np.abs(j-independent))<5e-6
        base_joints=mod.project(mod.interpolate(j,phase),cam[0],cam[1])*scale+trans
        assert abs(mod.rms(base_joints[cut:],xy[cut:],valid[cut:])-prior["held_rmse_px"])<.001
        train_phases=sorted(set(float(x%1) for x in phase[:cut][::max(1,cut//8)]))
        old_train=contact(g,m,clip,train_phases)
        attempts=[]
        # Train-only projection score, including all observed landmarks, no refit of camera/period/scale.
        # All candidate mesh generation is from same immutable source and a finite pose grid.
        for a in DEGREES:
            for e in ELBOW:
                if a==0 and e!=0:continue
                raw,ranges=patch(m,clip,a,e);candidate=Model(raw)
                cj,cp=replay(candidate,clip)
                pred=mod.project(mod.interpolate(cj,phase[:cut]),cam[0],cam[1])*scale+trans
                score=mod.rms(pred,xy[:cut],valid[:cut])
                attempts.append({"arm_deg":a,"elbow_deg":e,"train_rmse_px":score,"changed_ranges":ranges})
        attempts.sort(key=lambda x:(x["train_rmse_px"],abs(x["arm_deg"])+abs(x["elbow_deg"])))
        base_trial=next(x for x in attempts if x["arm_deg"]==x["elbow_deg"]==0)
        # Inspect the top four nonidentity candidates plus identity, train geometry only.
        tested=[]
        for trial in [x for x in attempts if x["arm_deg"] or x["elbow_deg"]][:4]+[base_trial]:
            raw,_=patch(m,clip,trial["arm_deg"],trial["elbow_deg"]);c=Model(raw)
            flags=guards(old_train,contact(g,c,clip,train_phases));row=dict(trial,train_guard_flags=flags);tested.append(row)
        eligible=[x for x in tested if not x["train_guard_flags"] and x["train_rmse_px"]<base_trial["train_rmse_px"]-1e-6]
        chosen=min(eligible,key=lambda x:x["train_rmse_px"]) if eligible else min(tested,key=lambda x:x["train_rmse_px"])
        selection=out/(name+"-selection.json");write(selection,{"source":m.hash,"camera_frozen":prior["camera"],"train_frame_ids":train_ids,"grid":attempts,"geometry_tested":tested,"selected":chosen,"train_safe":bool(eligible)})
        frozen=sha(selection);csel=json.loads(selection.read_bytes());chosen=csel["selected"]
        raw,ranges=patch(m,clip,chosen["arm_deg"],chosen["elbow_deg"]);candidate=Model(raw)
        dest=out/(name+"-candidate.glb");dest.write_bytes(raw)
        assert np.array_equal(candidate.p,m.p) and np.array_equal(candidate.tri,m.tri) and sha(source)==m.hash and sha(selection)==frozen
        cj,cp=replay(candidate,clip)
        pred=mod.project(mod.interpolate(cj,phase),cam[0],cam[1])*scale+trans
        held_phases=sorted(set(float(x%1) for x in phase[cut:][::max(1,len(held_ids)//8)]))
        held_flags=guards(contact(g,m,clip,held_phases),contact(g,candidate,clip,held_phases))
        bpts=mod.interpolate(p,phase[cut:]);cpts=mod.interpolate(cp,phase[cut:]);h,w=masks.shape[1:];ious=[];review=[]
        video=out/(name+"-held-comparison.mp4");writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*"mp4v"),float(1/np.median(np.diff(times))), (3*w,2*h));assert writer.isOpened()
        for k,i in enumerate(range(cut,len(ids))):
            refmask=masks[i];bm=mod.surface(bpts[k],m.tri,w,h,cam,scale,trans);cm=mod.surface(cpts[k],m.tri,w,h,cam,scale,trans)
            iou=lambda q:float((q&refmask).sum()/max(1,(q|refmask).sum()))
            ious.append([iou(bm),iou(cm)])
            panels=[]
            for mask,pts,color in [(refmask,xy[i],(160,160,160)),(bm,base_joints[i],(190,125,50)),(cm,pred[i],(100,185,120))]:
                img=np.full((h,w,3),30,np.uint8);img[mask]=color;mod.line(img,pts,valid[i],(80,240,120));panels.append(img)
            bottom=np.full((h,3*w,3),22,np.uint8)
            for x,label in enumerate(("REAL BODY MASK","SOURCE MODEL","CANDIDATE MODEL")):cv2.putText(bottom,label,(x*w+5,22),cv2.FONT_HERSHEY_SIMPLEX,.45,(235,235,235),1,cv2.LINE_AA)
            cv2.putText(bottom,f"HELD {times[i]:.2f}s | same camera/phase | IoU {ious[-1][0]:.3f} -> {ious[-1][1]:.3f}",(8,48),cv2.FONT_HERSHEY_SIMPLEX,.5,(235,235,235),1,cv2.LINE_AA)
            cv2.putText(bottom,"Derived silhouettes only; uncalibrated monocular diagnostic",(8,75),cv2.FONT_HERSHEY_SIMPLEX,.44,(220,220,220),1,cv2.LINE_AA)
            img=np.vstack([np.hstack(panels),bottom]);writer.write(img);review.append((ious[-1][1]-ious[-1][0],img))
        writer.release();assert video.stat().st_size>1000
        # Both worst and best delta retained; no cherry-picking acceptance.
        review.sort(key=lambda x:x[0]);pngs={}
        for tag,item in (("worst",review[0]),("best",review[-1])):
            f=out/(name+"-"+tag+".png");assert cv2.imwrite(str(f),item[1]);pngs[tag]={"file":f.name,"sha256":sha(f)}
        hb=mod.rms(base_joints[cut:],xy[cut:],valid[cut:]);hc=mod.rms(pred[cut:],xy[cut:],valid[cut:]);base_iou,cand_iou=np.mean(ious,axis=0)
        verdict="SAMPLED_COMPARATIVE_IMPROVEMENT" if eligible and not held_flags and hc<hb and cand_iou>base_iou else "HELD_DIAGNOSTIC_CANDIDATE"
        row={"model":name,"source_sha256":m.hash,"candidate_sha256":sha(dest),"selection_sha256":frozen,"arm_deg":chosen["arm_deg"],"elbow_deg":chosen["elbow_deg"],"train_baseline_rmse_px":base_trial["train_rmse_px"],"train_candidate_rmse_px":chosen["train_rmse_px"],"held_frames":len(held_ids),"held_baseline_rmse_px":hb,"held_candidate_rmse_px":hc,"held_baseline_iou":float(base_iou),"held_candidate_iou":float(cand_iou),"train_safe":bool(eligible),"held_guard_flags":held_flags,"verdict":verdict,"video_sha256":sha(video),"images":pngs,"changed_ranges":ranges}
        reports.append(row);print("R305_SQUAT_REFERENCE",json.dumps(row,sort_keys=True),flush=True)
    write(out/"receipt.json",{"status":"EXECUTED_REFERENCE_GUIDED_DIAGNOSTIC","source_commit":head,"reference_sha256":ref["raw_sha256"],"reference_donor":"418696392bdca15c89fc445db0f7a57d1ae554aa","fit_frames":cut,"held_frames":len(held_ids),"models":reports,"limits":["Single uncalibrated real video and source joint-axis proxies, no clinical/morphology acceptance.","Fixed baseline camera/phase; only finite sagittal upper/lower arm rotation offsets. Original geometry/source unchanged.","Held frame visual comparison and sampled contact/skin nonregression; no continuous contact or production motion acceptance."]})
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("donor",type=pathlib.Path);a.add_argument("inputs",type=pathlib.Path);a.add_argument("baseout",type=pathlib.Path);a.add_argument("work",type=pathlib.Path);a.add_argument("out",type=pathlib.Path);a.add_argument("head");q=a.parse_args();main(q.donor.resolve(),q.inputs,q.baseout,q.work,q.out,q.head)
