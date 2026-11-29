"""Actual promptable-mask donor probe, original synthetic fixtures only.
Same RGB bytes and coarse reference-derived rectangle for GrabCut and SAM2.
No person identification, source scans, or native Foundry admission.
"""
import argparse,hashlib,json,platform,resource,time,traceback
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageDraw
W=256
PROFILES=["human-proxy","quadruped-proxy","plant-proxy","machine-proxy"]
PIN="7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69"
SOURCE="2b90b9f5ceec907a1c18123530e92e794ad901a4"
def dump(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rss():
    n=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(n if platform.system()!="Darwin" else n/1024)
def shapes(profile,k=0):
    # Original stylized shapes, known component masks and colored surfaces.
    # No images of real people, no external input. Thin structures and occlusion.
    x=122+int(13*np.sin(k*.45));y=134;d=int(12*np.sin(k*.65))
    if profile=="human-proxy":
        return [("ellipse",(x-18,38,x+18,76),(191,149,111)),("ellipse",(x-20,31,x+20,48),(66,46,36)),("rect",(x-24,75,x+24,142),(62,130,181)),("line",(x-18,90,x-43,119+d,11),(191,149,111)),("line",(x+18,90,x+46,118-d,11),(191,149,111)),("line",(x-12,138,x-20-d,205,17),(61,75,100)),("line",(x+12,138,x+21+d,205,17),(61,75,100))]
    if profile=="quadruped-proxy":
        return [("ellipse",(x-44,101,x+44,146),(155,105,65)),("ellipse",(x+30,83,x+67,119),(171,125,77)),("line",(x+47,90,x+42,72,8),(125,82,48)),("line",(x-40,120,x-62,93+d,6),(155,105,65)),*[("line",(x+j,137,x+j+d*(1 if j>0 else -1),189,10),(140,95,60)) for j in [-30,-16,16,31]]]
    if profile=="plant-proxy":
        return [("line",(x,209,x,60,9),(109,78,46)),("line",(x,154,x-49,105+d,5),(112,83,53)),("line",(x,136,x+45,87-d,5),(112,83,53)),("line",(x,104,x-24,65,4),(112,83,53)),*[("ellipse",(x+a-17,b-9,x+a+17,b+9),(57+int(i)*8,134+int(i)*4,67)) for i,(a,b) in enumerate([(-49,105+d),(-27,125),(45,87-d),(25,109),(-24,65),(5,52)])]]
    return [("rect",(x-51,166,x+46,192),(106,114,130)),("ellipse",(x-15,148,x+15,178),(217,166,56)),("line",(x,158,x-30,101,19),(198,167,63)),("ellipse",(x-39,92,x-21,110),(96,111,132)),("line",(x-30,101,x+24,65+d,15),(198,167,63)),("ellipse",(x+14,55+d,x+34,75+d),(95,111,132)),("line",(x+24,65+d,x+58,78+d,8),(122,135,148))]
def draw_shape(d,typ,coords,fill):
    if typ=="ellipse":d.ellipse(coords,fill=fill)
    elif typ=="rect":d.rectangle(coords,fill=fill)
    else:d.line(coords[:4],fill=fill,width=coords[4])
def fixture(profile,k=0):
    rng=np.random.default_rng(2850+PROFILES.index(profile)*101+k)
    yy,xx=np.mgrid[:W,:W];bg=np.stack([88+xx*.15,107+yy*.13,103+xx*.09],-1)
    bg=np.clip(bg+rng.normal(0,5,bg.shape),0,255).astype(np.uint8)
    im=Image.fromarray(bg);d=ImageDraw.Draw(im)
    for _ in range(8):
        x,y=rng.integers(10,230,2);rr=int(rng.integers(8,30));d.ellipse((x-rr,y-rr,x+rr,y+rr),fill=tuple(int(i) for i in rng.integers(72,156,3)))
    mask=Image.new("L",(W,W),0);m=ImageDraw.Draw(mask)
    for typ,coords,c in shapes(profile,k):
        draw_shape(d,typ,coords,c);draw_shape(m,typ,coords,255)
    full=np.asarray(mask)>0
    # Opaque foreground occluder, visible-mask ground truth; unknown occluded
    # extent is deliberately not rewarded as observed coverage.
    occ=np.zeros((W,W),np.uint8)
    if k in (2,3):
        ox=118+5*k;cv2.rectangle(occ,(ox,112),(ox+24,170),255,-1)
        d.rectangle((ox,112,ox+24,170),fill=(92,105,110))
    arr=np.asarray(im).astype(float)
    arr+=rng.normal(0,2,arr.shape)
    arr=np.clip(arr,0,255).astype(np.uint8)
    vis=full&(occ==0);return arr,vis,full
def bbox(m):
    y,x=np.where(m);return [max(0,int(x.min())-10),max(0,int(y.min())-10),min(W-1,int(x.max())+10),min(W-1,int(y.max())+10)]
def metrics(p,t):
    p=np.asarray(p,bool);t=np.asarray(t,bool)
    def edge(a):return a^cv2.erode(a.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
    pe,te=edge(p),edge(t)
    tp=cv2.dilate(te.astype(np.uint8),np.ones((5,5),np.uint8)).astype(bool)
    pp=cv2.dilate(pe.astype(np.uint8),np.ones((5,5),np.uint8)).astype(bool)
    prec=(pe&tp).sum()/max(1,pe.sum());rec=(te&pp).sum()/max(1,te.sum())
    return {"iou":float((p&t).sum()/max(1,(p|t).sum())),"boundary_f1_2px":float(2*prec*rec/max(1e-12,prec+rec)),"missing_pixels":int((t&~p).sum()),"extra_pixels":int((p&~t).sum())}
def mask_write(p,m):Image.fromarray(np.asarray(m,dtype=np.uint8)*255).save(p)
def load_m(p):return np.asarray(Image.open(p).convert("L"))>127
def grab(im,box):
    x0,y0,x1,y1=box;mask=np.zeros(im.shape[:2],np.uint8);b=np.zeros((1,65));f=b.copy()
    cv2.grabCut(cv2.cvtColor(im,cv2.COLOR_RGB2BGR),mask,(x0,y0,x1-x0+1,y1-y0+1),b,f,5,cv2.GC_INIT_WITH_RECT)
    return (mask==1)|(mask==3)
def board(out,model=False):
    w=4 if model else 3
    canvas=Image.new("RGB",(w*276,36+len(PROFILES)*286),"#14202a");d=ImageDraw.Draw(canvas)
    for j,label in enumerate(["Source RGB","Reference visible mask","GrabCut","SAM 2.1 Tiny"][:w]):d.text((j*276+8,10),label,fill="white")
    for i,p in enumerate(PROFILES):
        dr=out/p;im=Image.open(dr/"00000.jpg").convert("RGB");truth=load_m(dr/"visible-00000.png")
        paths=[dr/"grabcut.png",dr/"sam-image.png"]
        y=36+i*286;canvas.paste(im,(8,y));canvas.paste(Image.open(dr/"visible-00000.png").convert("RGB"),(284,y))
        for j,path in enumerate(paths[:w-2]):
            if not path.exists():continue
            a=np.array(im);pred=load_m(path);a[truth&~pred]=[69,200,245];a[pred&~truth]=[255,137,80]
            canvas.paste(Image.fromarray(a),((j+2)*276+8,y));d.text(((j+2)*276+8,y+259),"IoU %.3f"%metrics(pred,truth)["iou"],fill="white")
        d.text((8,y+259),p,fill="white")
    canvas.save(out/("comparison.png" if model else "baseline-comparison.png"))
def baseline(out):
    out.mkdir(parents=True,exist_ok=True);rows=[];cv2.setNumThreads(2);cv2.setRNGSeed(2850)
    for p in PROFILES:
        dr=out/p;dr.mkdir(exist_ok=True);box=None
        for k in range(6):
            im,m,full=fixture(p,k);Image.fromarray(im).save(dr/f"{k:05d}.jpg",quality=95,subsampling=0)
            mask_write(dr/f"visible-{k:05d}.png",m);mask_write(dr/f"amodal-{k:05d}.png",full)
            if k==0:box=bbox(m)
        im=np.asarray(Image.open(dr/"00000.jpg").convert("RGB"));t=time.monotonic();pred=grab(im,box);elapsed=time.monotonic()-t
        mask_write(dr/"grabcut.png",pred);dump(dr/"prompt.json",{"box":box,"scope":"coarse reference-derived box, no automatic detection claim"})
        rows.append({"profile":p,"input_sha256":sha(dr/"00000.jpg"),"prompt":box,"metrics":metrics(pred,load_m(dr/"visible-00000.png")),"elapsed_s":elapsed})
    dump(out/"baseline.json",{"opencv":cv2.__version__,"scope":"original stylized visible-mask control; no external images","rows":rows,"peak_rss_kib":rss()});board(out)
def model(out,checkpoint,requested):
    import torch
    from sam2.build_sam import build_sam2,build_sam2_video_predictor
    from sam2.sam2_image_predictor import SAM2ImagePredictor
    assert checkpoint.stat().st_size==156008466 and sha(checkpoint)==PIN
    torch.set_num_threads(2)
    has_mps=bool(torch.backends.mps.is_available())
    device="mps" if requested=="auto-mps" and has_mps else "cpu"
    cfg="configs/sam2.1/sam2.1_hiera_t.yaml";rows=[];video=None;t0=time.monotonic()
    receipt={"scope":"original stylized fixtures; prompt-conditioned masks, no automatic detector or real identity","platform":platform.platform(),"machine":platform.machine(),"torch":torch.__version__,"mps_available":has_mps,"requested":requested,"executed_device":device,"cuda_available":bool(torch.cuda.is_available()),"source_commit":SOURCE,"checkpoint_sha256":PIN,"checkpoint_bytes":checkpoint.stat().st_size,"config":cfg,"rows":rows}
    try:
        start=time.monotonic();net=build_sam2(cfg,str(checkpoint),device=device);predictor=SAM2ImagePredictor(net)
        receipt["model_load_s"]=time.monotonic()-start
        with torch.inference_mode():
            for p in PROFILES:
                dr=out/p;im=np.asarray(Image.open(dr/"00000.jpg").convert("RGB"));box=json.loads((dr/"prompt.json").read_text())["box"]
                t=time.monotonic();predictor.set_image(im);masks,scores,_=predictor.predict(box=np.asarray(box,np.float32),multimask_output=True)
                if device=="mps":torch.mps.synchronize()
                elapsed=time.monotonic()-t
                # Model confidence only, no reference-based selection.
                index=int(np.argmax(scores));pred=np.asarray(masks[index],bool);mask_write(dr/"sam-image.png",pred)
                rows.append({"profile":p,"input_sha256":sha(dr/"00000.jpg"),"prompt":box,"scores":[float(s) for s in scores],"chosen":index,"metrics":metrics(pred,load_m(dr/"visible-00000.png")),"elapsed_s":elapsed})
        del predictor,net
        board(out,True)
        # One short independent propagation witness, not a full video throughput test.
        dr=out/"quadruped-proxy";start=time.monotonic()
        try:
            vp=build_sam2_video_predictor(cfg,str(checkpoint),device=device,apply_postprocessing=False)
            with torch.inference_mode():
                state=vp.init_state(video_path=str(dr),offload_video_to_cpu=True,offload_state_to_cpu=True)
                box=json.loads((dr/"prompt.json").read_text())["box"]
                vp.add_new_points_or_box(inference_state=state,frame_idx=0,obj_id=1,box=np.asarray(box,np.float32))
                vals=[]
                for k,ids,logits in vp.propagate_in_video(state):
                    pred=(logits[0,0]>0).detach().cpu().numpy();mask_write(dr/f"sam-video-{int(k):05d}.png",pred)
                    vals.append({"frame":int(k),"metrics":metrics(pred,load_m(dr/f"visible-{int(k):05d}.png"))})
                if device=="mps":torch.mps.synchronize()
            video={"status":"EXECUTED","rows":vals,"elapsed_s":time.monotonic()-start,"mean_iou":float(np.mean([r["metrics"]["iou"] for r in vals]))}
        except Exception:
            video={"status":"HELD_RUNTIME_FAILURE","error":traceback.format_exc(),"elapsed_s":time.monotonic()-start}
        receipt["video"]=video;receipt["status"]="EXECUTED_IMAGE" if len(rows)==len(PROFILES) else "PARTIAL"
    except Exception:
        receipt["status"]="HELD_MODEL_RUNTIME_FAILURE";receipt["error"]=traceback.format_exc()
    finally:
        receipt["elapsed_s"]=time.monotonic()-t0;receipt["peak_rss_kib"]=rss();dump(out/"donor-receipt.json",receipt)
    print("MASK_DONOR",json.dumps(receipt),flush=True)
    if receipt["status"]!="EXECUTED_IMAGE":raise RuntimeError(receipt.get("error","incomplete donor"))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["baseline","model"]);p.add_argument("out",type=Path);p.add_argument("--checkpoint",type=Path);p.add_argument("--device",default="cpu",choices=["cpu","auto-mps"]);a=p.parse_args()
    baseline(a.out) if a.mode=="baseline" else model(a.out,a.checkpoint,a.device)
