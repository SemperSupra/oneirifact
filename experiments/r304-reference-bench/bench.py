"""Reference-only motion evidence with exact public-domain inputs.
Derived body masks/keypoints, no original video pixels, audio, face landmarks, or age inference.
"""
import argparse,hashlib,importlib.util,json,math,os,pathlib,subprocess,sys,urllib.parse
import cv2,mediapipe as mp,numpy as np
from PIL import Image,ImageSequence,ImageDraw,ImageFont
ROOT=pathlib.Path(__file__).resolve().parents[2]
SOURCES=json.loads((pathlib.Path(__file__).parent/"sources.json").read_text())
WEIGHT="59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"
IDS=[11,12,13,14,15,16,23,24,25,26,27,28,29,30,31,32]
LINKS=[(0,1),(0,2),(2,4),(1,3),(3,5),(0,6),(1,7),(6,7),(6,8),(8,10),(7,9),(9,11),(10,12),(12,14),(11,13),(13,15)]
def sha(p,kind="sha256"):return hashlib.new(kind,p.read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def acquire(entry,dest):
    name=entry["file"];md5=hashlib.md5(name.encode()).hexdigest()
    url="https://upload.wikimedia.org/wikipedia/commons/"+md5[0]+"/"+md5[:2]+"/"+urllib.parse.quote(name)
    subprocess.run(["curl","--fail","--silent","--show-error","--location","--retry","2","--proto","=https","--proto-redir","=https","--tlsv1.2","--connect-timeout","15","--max-time","120","--max-filesize","10000000","--user-agent","Oneirifact-Reference-RDTE/1.0 (public research reproducibility; SemperSupra/oneirifact)","-o",str(dest),url],check=True)
    assert dest.stat().st_size==entry["size"] and sha(dest,"sha1")==entry["sha1"],"Source byte pin mismatch"
    return url
def frames(p,kind):
    if kind=="illustration":
        with Image.open(p) as im:
            t=0
            for i,fr in enumerate(ImageSequence.Iterator(im)):
                rgb=np.asarray(fr.convert("RGB"),dtype=np.uint8).copy()
                yield i,t,rgb
                t+=max(1,fr.info.get("duration",100))/1000.
        return
    cap=cv2.VideoCapture(str(p));fps=cap.get(cv2.CAP_PROP_FPS)
    assert cap.isOpened() and 10<=fps<=120
    step=max(1,round(fps/8));i=0
    try:
        while i<12000:
            ok,bgr=cap.read()
            if not ok:break
            if i%step==0:yield i,i/fps,cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB)
            i+=1
    finally:cap.release()
def angle(x,a,b,c):
    v=x[a]-x[b];w=x[c]-x[b];n=np.linalg.norm(v)*np.linalg.norm(w)
    return float(np.degrees(np.arccos(np.clip(v@w/max(n,1e-10),-1,1))))
def sheet(rows,masks,out,entry):
    # Display only segmentation silhouettes with body joint observations, never input RGB.
    candidates=[i for i,r in enumerate(rows) if r["detected"] and masks[i] is not None]
    if not candidates:
        im=Image.new("RGB",(960,400),"#14232e");d=ImageDraw.Draw(im);d.text((24,36),"No qualified body segmentation or landmarks; reference held.",fill="white")
        im.save(out);return
    ix=[candidates[int(x)] for x in np.linspace(0,len(candidates)-1,min(6,len(candidates)))]
    W,H=320,300;im=Image.new("RGB",(3*W,2*H),"#14232e")
    font=ImageFont.truetype("DejaVuSans.ttf",15);small=ImageFont.truetype("DejaVuSans.ttf",12)
    for k,i in enumerate(ix):
        r=rows[i];mask=masks[i];h,w=mask.shape;s=min(300/w,230/h);nw,nh=int(w*s),int(h*s)
        a=np.zeros((h,w,3),np.uint8);a[:]=[20,35,46];a[mask]=[151,166,175]
        panel=Image.new("RGB",(W,H),"#14232e");panel.paste(Image.fromarray(a).resize((nw,nh)),((W-nw)//2,36));d=ImageDraw.Draw(panel)
        pts=np.asarray(r["xy_px"]);ok=np.array(r["valid"],bool);pts=pts*s+[ (W-nw)//2,36]
        for x,y in LINKS:
            if ok[x] and ok[y]:d.line([tuple(pts[x]),tuple(pts[y])],fill="#49e1af",width=2)
        for a,b in zip(pts,ok):
            if b:d.ellipse((a[0]-2,a[1]-2,a[0]+2,a[1]+2),fill="#ffe18b")
        d.text((10,7),entry["activity"]+f" | {r['time_s']:.2f}s",font=font,fill="white")
        d.text((10,276),f"Visible body landmarks {sum(ok)}/16; detector only",font=small,fill="#d2e0e8")
        im.paste(panel,((k%3)*W,(k//3)*H))
    im.save(out)
def select_bout(rows,masks):
    # Reference-only selection; never look at model error. Squat needs full reliable same side and visible knee motion.
    sides=[[0,2,4,6,8,10],[1,3,5,7,9,11]]
    opts=[]
    for si,side in enumerate(sides):
        run=[]
        def finish():
            if len(run)<18:return
            for start in range(0,len(run)-17,4):
                sel=run[start:start+64]
                ang=[angle(np.array(rows[i]["xy_px"]),*side[3:]) for i in sel]
                span=float(np.percentile(ang,90)-np.percentile(ang,10))
                if span>=18 and min(ang)<150:opts.append((span+.12*len(sel),si,sel))
        for i,r in enumerate(rows):
            use=r["detected"] and masks[i] is not None and all(r["valid"][j] for j in side)
            if use:
                q=np.array(r["xy_px"])[side]
                # Standing/squatting: torso and legs should predominantly be upright.
                use=q[5,1]>q[0,1]+10 and q[3,1]>q[0,1]+5
                if use and run:
                    prev=rows[run[-1]];old=np.array(prev["xy_px"])[side];scale=np.linalg.norm(old[0]-old[3])
                    if r["time_s"]-prev["time_s"]>.28 or np.linalg.norm(q.mean(0)-old.mean(0))>.5*max(scale,10):
                        finish();run=[]
                if use:run.append(i);continue
            finish();run=[]
        finish()
    return max(opts,key=lambda x:x[0])[1:] if opts else None
def main(case,work,out,head,replay):
    entry=SOURCES[case];out.mkdir(parents=True,exist_ok=False);work.mkdir(parents=True,exist_ok=True)
    media=work/("reference.gif" if entry["kind"]=="illustration" else "reference.webm")
    url=acquire(entry,media);weights=work/"pose.task";assert sha(weights)==WEIGHT
    # Mutated content control before actual detector execution.
    assert hashlib.sha1(media.read_bytes()+b"x").hexdigest()!=entry["sha1"]
    opts=mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(weights)),running_mode=mp.tasks.vision.RunningMode.IMAGE,num_poses=1,min_pose_detection_confidence=.5,min_pose_presence_confidence=.5,output_segmentation_masks=True)
    rows=[];masks=[]
    with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as det:
        for index,t,rgb in frames(media,entry["kind"]):
            h,w=rgb.shape[:2];assert 0<h<=2160 and 0<w<=3840
            r=det.detect(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb))
            found=bool(r.pose_landmarks and r.segmentation_masks)
            xy=np.zeros((16,2));valid=np.zeros(16,dtype=bool);conf=np.zeros(16);mask=None
            if found:
                lm=r.pose_landmarks[0]
                xy=np.array([[lm[i].x*w,lm[i].y*h] for i in IDS],float);conf=np.array([min(lm[i].visibility,lm[i].presence) for i in IDS],float)
                if np.isfinite(xy).all() and np.isfinite(conf).all():
                    valid=(conf>=.5)&(xy[:,0]>=0)&(xy[:,0]<w)&(xy[:,1]>=0)&(xy[:,1]<h)
                    m=np.array(r.segmentation_masks[0].numpy_view(),copy=True);m=cv2.resize(m,(w,h),interpolation=cv2.INTER_LINEAR)>.5
                    if .005<=m.mean()<=.85:mask=m
                else:xy=np.zeros((16,2));conf=np.zeros(16);found=False
            # Keep coordinates for valid body landmarks only; masks kept transiently for derived output.
            xy[~valid]=0;conf[~valid]=0
            rows.append({"frame":index,"time_s":t,"detected":found,"xy_px":xy.tolist(),"valid":valid.tolist(),"confidence":conf.tolist(),"mask_coverage":float(mask.mean()) if mask is not None else None,"dimensions":[w,h]});masks.append(mask)
    assert rows and all(rows[i]["time_s"]<rows[i+1]["time_s"] for i in range(len(rows)-1))
    write(out/"observations.json",{"source":entry,"raw_sha256":sha(media),"raw_url":url,"landmarks":IDS,"rows":rows})
    sheet(rows,masks,out/"body-only-contact-sheet.png",entry)
    comparisons=[];selection=None;verdict="REFERENCE_OBSERVATIONS_ONLY_NO_MATCHED_MODEL"
    if case=="squat":
        bout=select_bout(rows,masks)
        if bout is None:verdict="HELD_NO_CONTIGUOUS_CONFIDENT_SQUAT_BOUT"
        else:
            side,idx=bout;cut=int(len(idx)*.7);assert cut>=10 and len(idx)-cut>=5
            t=np.array([rows[i]["time_s"] for i in idx]);xy=np.array([rows[i]["xy_px"][:12] for i in idx]);valid=np.array([rows[i]["valid"][:12] for i in idx]);refmask=np.stack([masks[i] for i in idx])
            spec=importlib.util.spec_from_file_location("r285",ROOT/"experiments/r285-reference-overlay/compare.py")
            mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
            controls=mod.selftest()
            models=json.loads((replay/"models.json").read_text())["reports"];assert len(models)==2
            selection={"side":side,"frame_ids":[rows[i]["frame"] for i in idx],"fit_frames":cut,"held_frames":len(idx)-cut,"selection":"reference-only confidence and knee angle motion"}
            write(out/"selected-bout.json",selection)
            for m in models:
                comparisons.append(mod.compare(replay,m,t,xy,valid,refmask,side,{},out,cut))
            verdict="ACTUAL_FIXED_CAMERA_TEMPORAL_OVERLAY_DIAGNOSTIC"
            write(out/"negative-controls.json",controls)
    stats={"schema":"oneirifact.r304.reference-bench/v1","source_commit":head,"case":case,"reference":entry,"raw_sha256":sha(media),"detector_sha256":WEIGHT,"sampled_frames":len(rows),"detected_frames":sum(r["detected"] for r in rows),"valid_body_landmarks":sum(sum(r["valid"]) for r in rows),"possible_landmarks":16*len(rows),"segmented_frames":sum(m is not None for m in masks),"selection":selection,"comparisons":comparisons,"verdict":verdict,"contact_sheet_sha256":sha(out/"body-only-contact-sheet.png"),"limits":["US federal reference with source credit; no raw media retained or published.","Illustration is a technique reference, not measured older-adult motion or age truth.","Low resolution uncalibrated monocular views, confidence not ground truth, no participant inference.","Only squat matched released source; other activities are reference observations, not qualified model overlays.","No internal organ, morphology, anatomical, force or clinical acceptance."]}
    write(out/"receipt.json",stats);print("R304_REFERENCE",json.dumps({k:v for k,v in stats.items() if k not in ("comparisons",)},sort_keys=True),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("case",choices=SOURCES);p.add_argument("work",type=pathlib.Path);p.add_argument("out",type=pathlib.Path);p.add_argument("head");p.add_argument("--replay",type=pathlib.Path);a=p.parse_args();main(a.case,a.work,a.out,a.head,a.replay)
