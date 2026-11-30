"""Independent pixel detector on actual source-locked human renders and admitted reference video.
No labels or source joint coordinates are passed to the detector.
"""
import argparse,hashlib,importlib.util,json,math,pathlib,sys
import cv2,mediapipe as mp,numpy as np
from PIL import Image,ImageDraw,ImageFont

WEIGHTS="59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"
VIDEO_SHA1="1cc266f8937536c5c7c54530248ef12334baa9dd"
NAMES=[n+"."+s for s in ("L","R") for n in ("upperarm01","lowerarm01","wrist","upperleg01","lowerleg01","foot")]
IDS=[11,13,15,23,25,27,12,14,16,24,26,28]
LINKS=[(0,1),(1,2),(0,3),(3,4),(4,5),(6,7),(7,8),(6,9),(9,10),(10,11),(0,6),(3,9)]
PHASES=(.1875,.4375,.6875,.9375)
W,H=720,640
def sha(p,kind="sha256"):return hashlib.new(kind,p.read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def detector(weights):
    assert sha(weights)==WEIGHTS
    return mp.tasks.vision.PoseLandmarker.create_from_options(mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(weights)),
        running_mode=mp.tasks.vision.RunningMode.IMAGE,num_poses=1,
        min_pose_detection_confidence=.5,min_pose_presence_confidence=.5))
def detect(det,image):
    rgb=np.asarray(image.convert("RGB"),dtype=np.uint8).copy()
    h,w=rgb.shape[:2]
    result=det.detect(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb))
    if not result.pose_landmarks:return [None]*len(IDS),False
    out=[]
    for i in IDS:
        x=result.pose_landmarks[0][i];p=[float(x.x*w),float(x.y*h)];v=float(min(x.visibility,x.presence))
        out.append({"xy":p,"confidence":v} if np.isfinite([*p,v]).all() and 0<=p[0]<w and 0<=p[1]<h and v>=.5 else None)
    return out,True
def draw_overlay(image,obs,label,truth=None):
    im=image.copy();d=ImageDraw.Draw(im)
    f=ImageFont.truetype("DejaVuSans.ttf",18);s=ImageFont.truetype("DejaVuSans.ttf",14)
    if truth is not None:
        for i,j in LINKS:d.line([tuple(truth[i]),tuple(truth[j])],fill="#35d3a0",width=2)
    for i,j in LINKS:
        if obs[i] is not None and obs[j] is not None:d.line([tuple(obs[i]["xy"]),tuple(obs[j]["xy"])],fill="#ffd166",width=2)
    for a in obs:
        if a is not None:
            x,y=a["xy"];d.ellipse((x-3,y-3,x+3,y+3),fill="#ffd166")
    d.rectangle((0,0,im.width,54),fill="#13222d")
    d.text((12,7),label,font=f,fill="white")
    d.text((12,32),f"Detector {sum(x is not None for x in obs)}/12 visible | "+("green source axes; amber detector" if truth is not None else "body-only detected skeleton"),font=s,fill="#d4e0e8")
    return im
def render(model,posed,P,project):
    xy,z=project(P,posed);t=model.tri
    pts=posed[t];N=np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0])
    N=N/np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1e-12)
    shade=np.clip(.55+.45*(N@np.array([-.28,.48,.82])),.25,1)
    im=Image.new("RGB",(W,H),"#dde5ea");d=ImageDraw.Draw(im)
    for i in np.argsort(-z[t].mean(1)):
        c=tuple((np.array([132,157,176])*shade[i]).astype(int))
        d.polygon([tuple(x) for x in xy[t[i]]],fill=c)
    return im
def reconstruct(row,cams,triangulate,project):
    # Third camera is validation only, not used in triangulation. Never fill missing observations.
    P,Q,T=cams;out=[]
    for a,b,c in zip(*row):
        if a is None or b is None:
            out.append({"status":"UNKNOWN_MISSING_FIT_VIEW","xyz":None});continue
        v=triangulate(P,Q,a["xy"],b["xy"])
        if v is None:
            out.append({"status":"UNKNOWN_DEGENERATE","xyz":None});continue
        p=np.asarray(v)[None,:]
        try:
            residual=max(np.linalg.norm(project(P,p)[0][0]-a["xy"]),np.linalg.norm(project(Q,p)[0][0]-b["xy"]))
            if residual>8:
                out.append({"status":"UNKNOWN_FIT_RESIDUAL","xyz":None,"fit_px":float(residual)});continue
            if c is None:
                out.append({"status":"UNKNOWN_NO_HELD_VIEW","xyz":None,"fit_px":float(residual)});continue
            held=float(np.linalg.norm(project(T,p)[0][0]-c["xy"]))
        except AssertionError:
            out.append({"status":"UNKNOWN_CAMERA_DEPTH","xyz":None});continue
        out.append({"status":"ACCEPTED_CALIBRATED_DIAGNOSTIC" if held<=12 else "UNKNOWN_HELD_RESIDUAL","xyz":v.tolist() if held<=12 else None,"fit_px":float(residual),"held_px":held})
    return out
def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def human(donor,r298,source,weights,sex,out,head):
    # R298 already regenerated and verified its four exact source GLBs from admitted releases.
    load_module("r295",donor/"gallery/build_current_review.py")
    from audit import Model
    q=load_module("r298",r298/"experiments/r298-human-multiview/qualify.py")
    catalog=json.loads((donor/"site/review/catalog.json").read_bytes());reports=[];sheet=[]
    with detector(weights) as det:
        for entry in catalog["entries"]:
            if entry["sex"]!=sex:continue
            name=entry["id"];path=source/(name+".glb")
            assert sha(path)==entry["sha256"] and path.stat().st_size==entry["bytes"]
            model=Model(path.read_bytes());clip=entry["default_clip"]
            xyz,_=model.pose(clip,0);lo,hi=xyz.min(0),xyz.max(0);center=(lo+hi)/2;span=max(hi-lo)
            cams=[q.camera(center,span,a)[0] for a in (-32,36,82)]
            observed=[];truth=[];images=[];counts=[]
            for phase in PHASES:
                posed,world=model.pose(clip,phase);joint=world[[model.n[k] for k in NAMES],:3,3]
                truth.append(joint.tolist());row=[];raw=[];found=[]
                for P in cams:
                    im=render(model,posed,P,q.project)
                    observations,detected=detect(det,im)
                    row.append(observations);raw.append(im);found.append(detected)
                observed.append({"phase":phase,"views":row,"detected":found})
                images.append(raw)
            obs=out/(name+"-observations.json");write(obs,{"source_glb_sha256":sha(path),"model":name,"clip":clip,"landmarks":NAMES,"camera_matrices":[p.tolist() for p in cams],"rows":observed})
            # Freeze the independent pixel observations and use only their recorded bytes.
            stored=json.loads(obs.read_bytes());C=[np.asarray(p) for p in stored["camera_matrices"]]
            result=[{"phase":r["phase"],"joints":reconstruct(r["views"],C,q.triangulate,q.project)} for r in stored["rows"]]
            dest=out/(name+"-inverse.json");write(dest,{"observations_sha256":sha(obs),"rows":result});frozen=sha(dest)
            # Only after inverse output freeze read source-axis positions; they are NOT detector landmark truth.
            write(out/(name+"-source-axis-reference.json"),{"source_glb_sha256":sha(path),"joint_positions":truth})
            result=json.loads(dest.read_bytes())["rows"];assert sha(dest)==frozen
            all_status={};error=[];held=[];pixel_errors=[]
            for i,row in enumerate(result):
                for j,v in enumerate(row["joints"]):
                    all_status[v["status"]]=all_status.get(v["status"],0)+1
                    if v["xyz"] is not None:
                        error.append(float(np.linalg.norm(np.array(v["xyz"])-np.array(truth[i][j]))*1000));held.append(v["held_px"])
                for k,P in enumerate(C):
                    xy,_=q.project(P,np.asarray(truth[i]))
                    for j,v in enumerate(stored["rows"][i]["views"][k]):
                        if v is not None:pixel_errors.append(float(np.linalg.norm(np.array(v["xy"])-xy[j])))
            assert sum(all_status.values())==len(PHASES)*len(NAMES)
            # Verify missing-view control, independent of whether the detector found any landmarks.
            empty=[None]*len(NAMES)
            assert all(x["status"]=="UNKNOWN_MISSING_FIT_VIEW" for x in reconstruct([empty,empty,empty],C,q.triangulate,q.project))
            # Choose strongest observed frame for review, not a hidden filter on the reported metrics.
            k=max(range(len(PHASES)),key=lambda i:sum(v is not None for a in observed[i]["views"] for v in a))
            panels=[]
            for j,P in enumerate(C):
                xy,_=q.project(P,np.asarray(truth[k]))
                panels.append(draw_overlay(images[k][j],observed[k]["views"][j],f"{name} {clip} | view {j+1}",xy))
            sheet.append(panels)
            r={"model":name,"clip":clip,"source_glb_sha256":sha(path),"frames":len(PHASES),"views":3,"detected_views":sum(sum(r["detected"]) for r in observed),"observed_landmarks":sum(v is not None for r in observed for a in r["views"] for v in a),"landmark_opportunities":len(PHASES)*3*len(NAMES),"inverse_status":all_status,"accepted":len(error),"source_axis_mean_mm":float(np.mean(error)) if error else None,"source_axis_max_mm":max(error,default=None),"held_camera_max_px":max(held,default=None),"source_axis_projected_mean_px":float(np.mean(pixel_errors)) if pixel_errors else None,"scope":"Detector anatomical landmark vs source joint-axis proxy; not ground-truth correspondence or clinical accuracy"}
            reports.append(r);print("R300_PIXEL_DETECTOR",json.dumps(r,sort_keys=True),flush=True)
    assert len(reports)==2
    im=Image.new("RGB",(3*W,2*H))
    for i,panels in enumerate(sheet):
        for j,p in enumerate(panels):im.paste(p,(j*W,i*H))
    im.save(out/"detector-multiview.png")
    write(out/"receipt.json",{"source_commit":head,"status":"EXECUTED_DETECTOR_DIAGNOSTIC","weight_sha256":WEIGHTS,"mediapipe_version":mp.__version__,"models":reports,"review_png_sha256":sha(out/"detector-multiview.png"),"limits":["Rendered original source geometry, not real footage","No detector acceptance inferred from execution; all missing or inconsistent observations abstain","Source joint axes differ from detector surface landmark semantics","No motion correction, clinical anatomy or physical truth"]})
def reference(video,weights,out,head):
    assert video.stat().st_size==6488055 and sha(video,"sha1")==VIDEO_SHA1
    cap=cv2.VideoCapture(str(video));assert cap.isOpened()
    fps=cap.get(cv2.CAP_PROP_FPS);n=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    assert 10<=fps<=120 and n>0
    frames=sorted(set(int(x) for x in np.linspace(0,n-1,32)));rows=[];best=None
    with detector(weights) as det:
        for i in frames:
            cap.set(cv2.CAP_PROP_POS_FRAMES,i);ok,frame=cap.read()
            if not ok:continue
            h,w=frame.shape[:2];assert h<=2160 and w<=3840
            obs,found=detect(det,Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)))
            # Retain only body landmarks in normalized screen coordinates; no video pixels or audio.
            norm=[{"xy":[v["xy"][0]/w,v["xy"][1]/h],"confidence":v["confidence"]} if v else None for v in obs]
            row={"frame":i,"time_s":i/fps,"detected":found,"normalized_body_landmarks":norm};rows.append(row)
            score=sum(v is not None for v in obs)
            if best is None or score>best[0]:best=(score,row)
    cap.release();assert len(rows)>=16
    write(out/"reference-observations.json",rows)
    im=Image.new("RGB",(W,H),"#15232f");obs=[{"xy":[v["xy"][0]*W,v["xy"][1]*H],"confidence":v["confidence"]} if v else None for v in best[1]["normalized_body_landmarks"]]
    draw_overlay(im,obs,"CDC push-up reference | body-only detector output").save(out/"reference-body-only.png")
    report={"source_commit":head,"status":"REFERENCE_DETECTOR_EXECUTED","source_video_sha256":sha(video),"weight_sha256":WEIGHTS,"sampled_frames":len(rows),"detected_frames":sum(r["detected"] for r in rows),"visible_body_landmarks":sum(v is not None for r in rows for v in r["normalized_body_landmarks"]),"review_png_sha256":sha(out/"reference-body-only.png"),"scope":"Previously admitted real public-domain reference, independent detector positive-control only; no raw media, identity, calibration or 3D recovery"}
    write(out/"receipt.json",report);print(json.dumps(report,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("lane",choices=["male","female","reference"]);p.add_argument("weights",type=pathlib.Path);p.add_argument("out",type=pathlib.Path);p.add_argument("head");p.add_argument("--donor",type=pathlib.Path);p.add_argument("--r298",type=pathlib.Path);p.add_argument("--source",type=pathlib.Path);p.add_argument("--video",type=pathlib.Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    if a.lane=="reference":reference(a.video,a.weights,a.out,a.head)
    else:human(a.donor.resolve(),a.r298.resolve(),a.source,a.weights,a.lane,a.out,a.head)
