"""Offline CPU SAM2 package qualification using exact Wave1 source-safe masks.
No external input, no native admission, no checkpoint redistribution."""
import argparse,hashlib,json,os,platform,sys,time,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-wave3"))
import offline_kit as kit
PIN="7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69"
ARCH="45df4bf6f9f1bdedb94588e50b7ec197fd8ca90264bbf368b112c919994ca1df"
SOURCE="2b90b9f5ceec907a1c18123530e92e794ad901a4"
def verify(model,archive):
    if not kit.regular(model) or model.stat().st_size!=156008466 or kit.sha(model)!=PIN:raise ValueError("weight mismatch")
    if kit.sha(archive)!=ARCH:raise ValueError("input archive mismatch")
def worker(model,archive,out):
    import numpy as np
    import torch
    from PIL import Image
    from sam2.build_sam import build_sam2,build_sam2_video_predictor
    from sam2.sam2_image_predictor import SAM2ImagePredictor
    verify(model,archive);torch.set_num_threads(2);torch.manual_seed(2850)
    assert os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK")=="0"
    rows=[];videos=[]
    profiles=["human-proxy","quadruped-proxy","plant-proxy","machine-proxy"]
    def mask(p):return np.asarray(Image.open(p).convert("L"))>127
    def iou(a,b):return float((a&b).sum()/max(1,(a|b).sum()))
    for p in profiles:
        dr=out/p;dr.mkdir()
        with zipfile.ZipFile(archive) as z:
            for n in ["prompt.json","sam-image.png"]+[f"{k:05d}.jpg" for k in range(6)]+[f"visible-{k:05d}.png" for k in range(6)]+([f"sam-video-{k:05d}.png" for k in range(6)] if p=="quadruped-proxy" else []):
                (dr/n).write_bytes(z.read(p+"/"+n))
    cfg="configs/sam2.1/sam2.1_hiera_t.yaml"
    t=time.monotonic();net=build_sam2(cfg,str(model),device="cpu");pred=SAM2ImagePredictor(net)
    with torch.inference_mode():
        for p in profiles:
            dr=out/p;box=np.asarray(json.loads((dr/"prompt.json").read_text())["box"],np.float32)
            pred.set_image(np.asarray(Image.open(dr/"00000.jpg").convert("RGB")))
            masks,scores,_=pred.predict(box=box,multimask_output=True)
            a=np.asarray(masks[int(np.argmax(scores))],bool)
            Image.fromarray(a.astype(np.uint8)*255).save(dr/"offline-image.png")
            rows.append({"profile":p,"prior_mask_iou":iou(a,mask(dr/"sam-image.png")),"visible_iou":iou(a,mask(dr/"visible-00000.png"))})
    del pred,net
    dr=out/"quadruped-proxy";vp=build_sam2_video_predictor(cfg,str(model),device="cpu",apply_postprocessing=False)
    with torch.inference_mode():
        state=vp.init_state(video_path=str(dr),offload_video_to_cpu=True,offload_state_to_cpu=True)
        vp.add_new_points_or_box(inference_state=state,frame_idx=0,obj_id=1,box=np.asarray(json.loads((dr/"prompt.json").read_text())["box"],np.float32))
        for k,ids,l in vp.propagate_in_video(state):
            a=(l[0,0]>0).detach().cpu().numpy()
            Image.fromarray(a.astype(np.uint8)*255).save(dr/f"offline-video-{k:05d}.png")
            videos.append({"frame":int(k),"prior_mask_iou":iou(a,mask(dr/f"sam-video-{k:05d}.png")),"visible_iou":iou(a,mask(dr/f"visible-{k:05d}.png"))})
    ok=len(rows)==4 and len(videos)==6 and min(r["prior_mask_iou"] for r in rows+videos)>=.98
    kit.dump(out/"offline-smoke.json",{"scope":"same archived original masks, not real images or physical local machine","device":"cpu","torch":torch.__version__,"images":rows,"video":videos,"screen":ok,"elapsed_s":time.monotonic()-t})
    if not ok:raise RuntimeError("mask replay parity held")
def qualify(a):
    a.out.mkdir(exist_ok=True,parents=True);verify(a.model,a.archive)
    rows=kit.lock_wheels(a.wheels,a.out,a.expected);kit.verify_wheels(a.wheels,a.out/"wheel-lock.json")
    kit.dump(a.out/"model-lock.json",{"source_commit":SOURCE,"checkpoint_sha256":PIN,"checkpoint_bytes":156008466,"input_archive_sha256":ARCH,"scope":"SAM2.1 Tiny CPU research; Apache 2.0; no CUDA extension"})
    checks={}
    hold=a.model.with_suffix(".held");a.model.rename(hold)
    try:
        try:verify(a.model,a.archive);checks["missing_weight_rejected"]=False
        except ValueError:checks["missing_weight_rejected"]=True
    finally:hold.rename(a.model)
    w=min(rows,key=lambda x:x["bytes"]);p=a.wheels/w["file"];b=p.read_bytes()
    try:
        p.write_bytes(b[:-1]+bytes([b[-1]^1]))
        try:kit.verify_wheels(a.wheels,a.out/"wheel-lock.json");checks["wheel_tamper_rejected"]=False
        except ValueError:checks["wheel_tamper_rejected"]=True
    finally:p.write_bytes(b)
    verify(a.model,a.archive);kit.verify_wheels(a.wheels,a.out/"wheel-lock.json")
    env=dict(os.environ,PIP_NO_INDEX="1",PYTORCH_ENABLE_MPS_FALLBACK="0",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="2",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")
    x=kit.bounded([str(a.offline_python),"-m","pip","install","--no-index","--find-links",str(a.wheels),"--require-hashes","-r",str(a.out/"requirements-hashed.txt")],180,env)
    kit.dump(a.out/"install-receipt.json",x);assert x["returncode"]==0
    x=kit.bounded([str(a.offline_python),"-m","pip","check"],30,env);kit.dump(a.out/"pip-check.json",x);assert x["returncode"]==0
    x=kit.bounded([str(a.offline_python),"-m","pip","freeze"],30,env);(a.out/"offline-environment.txt").write_text(x["log"])
    x=kit.bounded([str(a.offline_python),"-c","import time;time.sleep(60)"],.4,env);checks["timeout_reaped"]=bool(x["timeout"] and x["returncode"]<0)
    x=kit.bounded([str(a.offline_python),str(Path(__file__).resolve()),"worker",str(a.model),str(a.archive),str(a.out)],180,env)
    kit.dump(a.out/"worker-receipt.json",x);checks["offline_replay"]=bool(x["returncode"]==0 and not x["timeout"])
    kit.dump(a.out/"receipt.json",{"scope":"Linux x86_64 CPU CPython runtime, no-index installation, not network sandbox or actual local host","checks":checks,"wheel_count":len(rows),"wheel_bytes":sum(x["bytes"] for x in rows),"native_admission":False});assert all(checks.values())
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["qualify","worker"]);p.add_argument("model",type=Path);p.add_argument("archive",type=Path);p.add_argument("out",type=Path);p.add_argument("--wheels",type=Path);p.add_argument("--expected",type=Path);p.add_argument("--offline-python",type=Path);a=p.parse_args()
    worker(a.model,a.archive,a.out) if a.mode=="worker" else qualify(a)
