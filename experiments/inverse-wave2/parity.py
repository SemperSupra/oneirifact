"""Same-host SAM2.1 Tiny CPU/MPS parity probe with fixed archived inputs.
No automatic subject identification, no real input media, no native admission.
"""
import argparse,hashlib,json,os,platform,resource,sys,time,traceback,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-specialist"))
import mask_probe as prior
PIN="45df4bf6f9f1bdedb94588e50b7ec197fd8ca90264bbf368b112c919994ca1df"
def digest(a):
    a=np.ascontiguousarray(a);return hashlib.sha256(a.tobytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def sync(torch,d):
    if d=="mps":torch.mps.synchronize()
def main(archive,checkpoint,out):
    import torch
    from sam2.build_sam import build_sam2,build_sam2_video_predictor
    from sam2.sam2_image_predictor import SAM2ImagePredictor
    out.mkdir(parents=True,exist_ok=True)
    assert prior.sha(archive)==PIN and prior.sha(checkpoint)==prior.PIN and checkpoint.stat().st_size==156008466
    assert os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK")=="0"
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for p in prior.PROFILES:
            dr=out/p;dr.mkdir()
            for k in range(6):
                for n in (f"{k:05d}.jpg",f"visible-{k:05d}.png"):
                    (dr/n).write_bytes(z.read(p+"/"+n))
            (dr/"prompt.json").write_bytes(z.read(p+"/prompt.json"))
    torch.set_num_threads(2);torch.manual_seed(2850)
    cfg="configs/sam2.1/sam2.1_hiera_t.yaml"
    rec={"scope":"same archived synthetic controls, fixed prompt boxes; not actual local host or real segmentation acceptance","platform":platform.platform(),"machine":platform.machine(),"torch":torch.__version__,"mps_available":torch.backends.mps.is_available(),"input_archive_sha256":PIN,"checkpoint_sha256":prior.PIN,"source_commit":prior.SOURCE,"fallback_env":os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK"),"devices":{}}
    for dev in ("cpu","mps"):
        rows=[];video=[];result={"images":rows,"video":video}
        rec["devices"][dev]=result
        if dev=="mps" and not rec["mps_available"]:
            result["status"]="HELD_UNAVAILABLE";continue
        t0=time.monotonic()
        try:
            t=time.monotonic()
            net=build_sam2(cfg,str(checkpoint),device=dev,apply_postprocessing=False)
            predictor=SAM2ImagePredictor(net);sync(torch,dev)
            result["load_s"]=time.monotonic()-t
            # One identical normalized CPU tensor digest for each fixture;
            # actual image predictor internals retained via feature snapshots.
            with torch.inference_mode():
                for p in prior.PROFILES:
                    dr=out/p;im=np.asarray(Image.open(dr/"00000.jpg").convert("RGB"));box=np.array(json.loads((dr/"prompt.json").read_text())["box"],np.float32)
                    prepared=predictor._transforms(im).detach().cpu().numpy()
                    for repeat in range(2):
                        t=time.monotonic();predictor.set_image(im);sync(torch,dev);encoder=time.monotonic()-t
                        emb=predictor.get_image_embedding().detach().float().cpu().numpy()
                        t=time.monotonic();m,s,l=predictor.predict(box=box,multimask_output=True,return_logits=True);sync(torch,dev);decoder=time.monotonic()-t
                        s=np.asarray(s);i=int(np.argmax(s));pred=np.asarray(m[i]>0,bool)
                        prior.mask_write(dr/f"{dev}-{repeat}.png",pred)
                        np.savez_compressed(dr/f"{dev}-{repeat}.npz",embedding=emb,scores=s,logits=l)
                        rows.append({"profile":p,"repeat":repeat,"image_sha256":prior.sha(dr/"00000.jpg"),"tensor_sha256":digest(prepared),"embedding_sha256":digest(emb),"scores":s.tolist(),"selected":i,"encoder_s":encoder,"decoder_s":decoder,"metrics":prior.metrics(pred,prior.load_m(dr/"visible-00000.png"))})
            del predictor,net
            if dev=="mps":torch.mps.empty_cache()
            dr=out/"quadruped-proxy";t=time.monotonic()
            try:
                vp=build_sam2_video_predictor(cfg,str(checkpoint),device=dev,apply_postprocessing=False)
                with torch.inference_mode():
                    state=vp.init_state(video_path=str(dr),offload_video_to_cpu=True,offload_state_to_cpu=True)
                    box=np.asarray(json.loads((dr/"prompt.json").read_text())["box"],np.float32)
                    vp.add_new_points_or_box(inference_state=state,frame_idx=0,obj_id=1,box=box)
                    for k,ids,l in vp.propagate_in_video(state):
                        a=(l[0,0]>0).detach().cpu().numpy()
                        prior.mask_write(dr/f"{dev}-video-{int(k):05d}.png",a)
                        video.append({"frame":int(k),"metrics":prior.metrics(a,prior.load_m(dr/f"visible-{int(k):05d}.png"))})
                    sync(torch,dev)
                result["video_status"]="EXECUTED";del vp,state
            except Exception:
                result["video_status"]="HELD_FAILURE";result["video_error"]=traceback.format_exc()
            result["video_s"]=time.monotonic()-t;result["status"]="EXECUTED"
        except Exception:
            result["status"]="HELD_FAILURE";result["error"]=traceback.format_exc()
        result["elapsed_s"]=time.monotonic()-t0;result["peak_process_rss_kib"]=prior.rss();dump(out/"receipt.json",rec)
    pairs=[];repeats=[]
    def compare(a,b):
        return {"mask_iou":float((a&b).sum()/max(1,(a|b).sum())),"different_pixels":int((a!=b).sum())}
    for p in prior.PROFILES:
        dr=out/p
        for dev in ("cpu","mps"):
            a=dr/f"{dev}-0.png";b=dr/f"{dev}-1.png"
            if a.exists() and b.exists():repeats.append({"profile":p,"device":dev,**compare(prior.load_m(a),prior.load_m(b))})
        if (dr/"cpu-0.npz").exists() and (dr/"mps-0.npz").exists():
            a=np.load(dr/"cpu-0.npz");b=np.load(dr/"mps-0.npz")
            u=a["embedding"];v=b["embedding"];l=a["logits"];m=b["logits"]
            pairs.append({"profile":p,**compare(prior.load_m(dr/"cpu-0.png"),prior.load_m(dr/"mps-0.png")),"embedding_rmse":float(np.sqrt(np.mean((u-v)**2))),"embedding_max_abs":float(np.max(np.abs(u-v))),"logits_rmse_by_index":float(np.sqrt(np.mean((l-m)**2))),"scores_max_abs":float(np.max(np.abs(a["scores"]-b["scores"])))})
    vrows=[]
    dr=out/"quadruped-proxy"
    for k in range(6):
        a=dr/f"cpu-video-{k:05d}.png";b=dr/f"mps-video-{k:05d}.png"
        if a.exists() and b.exists():vrows.append({"frame":k,**compare(prior.load_m(a),prior.load_m(b))})
    cpu=rec["devices"]["cpu"];mps=rec["devices"]["mps"]
    rec["cross_device"]=pairs;rec["repeatability"]=repeats;rec["video_cross_device"]=vrows
    rec["same_tensor_hashes"]=bool(len(cpu["images"])==len(mps["images"])==8 and all(a["tensor_sha256"]==b["tensor_sha256"] for a,b in zip(cpu["images"],mps["images"])))
    rec["parity_screen"]=bool(rec["same_tensor_hashes"] and len(pairs)==4 and len(vrows)==6 and min(r["mask_iou"] for r in pairs+vrows)>=.98)
    # Compare exact result masks visually; no external image generation.
    board=Image.new("RGB",(3*264,4*282+36),"#17232d");d=ImageDraw.Draw(board)
    for j,x in enumerate(["Input","CPU disagreement","MPS disagreement"]):d.text((8+j*264,10),x,fill="white")
    for i,p in enumerate(prior.PROFILES):
        dr=out/p;y=36+i*282;im=np.asarray(Image.open(dr/"00000.jpg").convert("RGB"));gt=prior.load_m(dr/"visible-00000.png");board.paste(Image.fromarray(im),(4,y));d.text((4,y+258),p,fill="white")
        for j,dev in enumerate(("cpu","mps"),1):
            file=dr/f"{dev}-0.png"
            if file.exists():
                a=im.copy();pred=prior.load_m(file);a[gt&~pred]=[69,200,245];a[pred&~gt]=[255,137,80];board.paste(Image.fromarray(a),(4+j*264,y));d.text((4+j*264,y+258),"IoU %.3f"%prior.metrics(pred,gt)["iou"],fill="white")
    board.save(out/"comparison.png");dump(out/"receipt.json",rec)
    print("PARITY",json.dumps(rec),flush=True)
    if cpu["status"]!="EXECUTED" or mps["status"]!="EXECUTED":raise RuntimeError("backend held; see receipt")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive",type=Path);p.add_argument("checkpoint",type=Path);p.add_argument("out",type=Path);a=p.parse_args();main(a.archive,a.checkpoint,a.out)
