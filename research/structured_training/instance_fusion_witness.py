#!/usr/bin/env python3
"""Structured-learning consumer of simulated visible instance observations.
Original schematic actors only. Not a segmentation donor or native anatomy test.
"""
import argparse,hashlib,json,time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
import torch
from torch import nn
from torch.nn import functional as F
from safetensors.torch import save_file,load_file
import articulation_witness as a
import style_invariance_witness as style

ARMS=("rgb-point","mask-point","rgb-mask-point")
CONDITIONS=("light","overlap","severe-unseen","corrupted-mask","swapped-mask")
TRAIN=CONDITIONS[:2]
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def shift(x,dx,dy):
    out=np.zeros_like(x);h,w=x.shape[:2]
    x0=max(0,-dx);x1=min(w,w-dx);y0=max(0,-dy);y1=min(h,h-dy)
    if x0<x1 and y0<y1:out[y0+dy:y1+dy,x0+dx:x1+dx]=x[y0:y1,x0:x1]
    return out
def point_for(mask):
    rr=np.argwhere(mask)
    if len(rr)==0:return None
    center=rr.mean(axis=0);p=rr[np.argmin(((rr-center)**2).sum(axis=1))]
    return tuple(map(int,p))
def make_scene(vv,mode,rng):
    # A two-view layered compositor, not a physical 3D occlusion simulator.
    # The per-pixel visible IDs are simulated observed instance segmentation.
    # Complete actor masks are retained solely for evaluation of visibility.
    scenes=[];ids=[];amodal=[[],[]];orders=[]
    rendered=[a.render(v,2 if mode=="severe-unseen" else int(rng.integers(0,2))) for v in vv]
    for view in range(2):
        rgb=np.zeros((64,64,3),dtype=np.uint8)
        bg=np.array(rng.integers(180,245,size=3),dtype=np.int16)
        rgb[:]=bg.astype(np.uint8)
        if mode=="severe-unseen":
            rgb=np.clip(rgb.astype(np.int16)+rng.integers(-12,13,size=rgb.shape),0,255).astype(np.uint8)
            for _ in range(3):
                x,y=map(int,rng.integers(0,48,size=2))
                rgb[y:y+12,x:x+12]=rng.integers(40,220,size=3,dtype=np.uint8)
        offset=int(rng.integers(10,14) if mode=="light" else rng.integers(4,8) if mode=="overlap" else rng.integers(0,3))
        sign=1 if rng.integers(0,2) else -1
        masks=[];pixels=[]
        for i,(img,mask) in enumerate(rendered):
            dx=sign*offset*(1 if i==0 else -1);dy=int(rng.integers(-3,4))
            m=shift(mask[:,64*view:64*(view+1)],dx,dy)
            p=shift(img[:,64*view:64*(view+1)],dx,dy)
            if mode=="severe-unseen":p=(255-p[:,:,[2,0,1]]).astype(np.uint8)
            masks.append(m);pixels.append(p);amodal[i].append(m)
        order=[0,1] if rng.integers(0,2)==0 else [1,0];orders.append(order)
        owner=np.zeros((64,64),dtype=np.uint8)
        for i in order:
            rgb[masks[i]]=pixels[i][masks[i]];owner[masks[i]]=i+1
        scenes.append(rgb);ids.append(owner)
    return np.concatenate(scenes,axis=1),np.concatenate(ids,axis=1),[np.concatenate(v,axis=1) for v in amodal],orders

def target_input(rgb,owner,amodal,i,mode,rng):
    visible=owner==i+1;mask=visible.copy();points=[]
    for view in (0,1):
        p=point_for(visible[:,view*64:(view+1)*64])
        if p is not None:points.append((p[0],p[1]+view*64))
    if mode=="corrupted-mask":
        mask=np.concatenate([shift(mask[:,v*64:(v+1)*64],int(rng.choice([-2,2])),int(rng.choice([-1,1]))) for v in (0,1)],axis=1)
        mask&=rng.random(mask.shape)>.10
        mask|=(owner==2-i)&(rng.random(mask.shape)<.04)
    elif mode=="swapped-mask":mask=owner==2-i
    pmap=np.zeros(mask.shape,dtype=np.uint8)
    for y,x in points:pmap[max(0,y-1):min(64,y+2),max(0,x-1):min(128,x+2)]=255
    valid_point=bool(points);consistent=bool(points) and all(mask[p] for p in points)
    x=np.concatenate([rgb,(mask.astype(np.uint8)*255)[:,:,None],pmap[:,:,None]],axis=2).transpose(2,0,1)
    return x,{"has_target_point":valid_point,"point_mask_consistent":consistent,
              "mask_iou_visible":float((mask&visible).sum()/max(1,(mask|visible).sum())),
              "visible_fraction":float(visible.sum()/max(1,amodal[i].sum())),
              "point_count":len(points)}

def inputs(x,arm):
    y=x.clone()
    if arm=="rgb-point":y[:,3]=0
    elif arm=="mask-point":y[:,:3]=0
    elif arm!="rgb-mask-point":raise ValueError("arm")
    return y
def arrays(seed):
    rows=a.make_corpus(seed,(96,24,24),(8,4,4));data={};manifest={};all_groups=set();seen={}
    for si,(split,rr) in enumerate(rows.items()):
        groups={}
        for r in rr:groups.setdefault(r["group"],[]).append(r)
        assert not all_groups&set(groups);all_groups|=set(groups)
        group_ids=list(groups);pairs=[]
        for i in range(0,len(group_ids),2):
            ga,gb=group_ids[i:i+2];pair=sha(a.canon(sorted((ga,gb))).encode())
            pairs.extend((pair,x,y) for x,y in zip(groups[ga],groups[gb]))
        records={};target=[];pairids=[];sceneids=[]
        for pair,x,y in pairs:
            target.extend((x["v"],y["v"]));pairids.extend((pair,pair))
            scene=sha(a.canon([pair,x["scene"],y["scene"]]).encode());sceneids.extend((scene,scene))
        y=torch.from_numpy(np.stack(target));assert len(set(sceneids))*2==len(sceneids)
        for mi,mode in enumerate(CONDITIONS if split=="test" else TRAIN):
            xx=[];meta=[];source_mode="overlap" if mode in ("corrupted-mask","swapped-mask") else mode
            source_idx=CONDITIONS.index(source_mode)
            for i,(_,r1,r2) in enumerate(pairs):
                # Same overlap RGB, pose and points for mask-only perturbations.
                rng=np.random.default_rng(seed+100000*si+10000*source_idx+i)
                rgb,owner,amodal,orders=make_scene([r1["v"],r2["v"]],source_mode,rng)
                for target_idx in (0,1):
                    crng=np.random.default_rng(seed+500000+10000*mi+2*i+target_idx)
                    x,m=target_input(rgb,owner,amodal,target_idx,mode,crng)
                    if m["has_target_point"]:
                        for key,buf in (("rgb-point",x[[0,1,2,4]]),("mask-point",x[[3,4]])):
                            ident=(key,sha(buf.tobytes()))
                            if ident in seen and seen[ident]!=split:raise RuntimeError("exact observation crosses split "+key)
                            seen[ident]=split
                    xx.append(x);meta.append(m)
            records[mode]={"x":torch.from_numpy(np.stack(xx)),"meta":meta}
        if split=="test":
            for mode in ("corrupted-mask","swapped-mask"):
                assert torch.equal(records[mode]["x"][:,[0,1,2,4]],records["overlap"]["x"][:,[0,1,2,4]])
        data[split]={"conditions":records,"y":y,"pair_ids":pairids,"scene_ids":sceneids}
        manifest[split]={"morphology_groups":len(groups),"independent_pair_groups":len(set(pairids)),"scenes":len(pairs),"target_rows":len(y),
                         "group_scene_sha256":sha(a.canon([sorted(groups),sceneids]).encode()),
                         "input_sha256":{m:sha(d["x"].numpy().tobytes()) for m,d in records.items()},
                         "observation_stats":{m:{"point_available":sum(v["has_target_point"] for v in d["meta"]),
                            "point_mask_consistent":sum(v["point_mask_consistent"] for v in d["meta"]),
                            "mean_visible_fraction":float(np.mean([v["visible_fraction"] for v in d["meta"]])),
                            "mean_mask_iou_visible":float(np.mean([v["mask_iou_visible"] for v in d["meta"]]))} for m,d in records.items()}}
    return data,manifest
class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv=nn.Sequential(nn.Conv2d(5,12,5,stride=2,padding=2),nn.ReLU(),
            nn.Conv2d(12,24,3,stride=2,padding=1),nn.ReLU(),nn.Conv2d(24,32,3,stride=2,padding=1),nn.ReLU(),
            nn.AdaptiveAvgPool2d((4,8)),nn.Flatten())
        self.head=nn.Sequential(nn.Linear(32*4*8,128),nn.ReLU(),nn.Linear(128,14),nn.Sigmoid())
    def forward(self,x):return self.head(self.conv(x.float()/255))
def weight_hash(m):
    return sha(b"".join(k.encode()+v.detach().numpy().tobytes() for k,v in sorted(m.state_dict().items())))
@torch.no_grad()
def predict(m,x):
    m.eval();return torch.cat([m(b) for b in x.split(64)]).numpy()
def availability(meta,arm):
    return np.asarray([m["has_target_point"] and (arm=="rgb-point" or m["point_mask_consistent"]) for m in meta],dtype=bool)
def assess(p,y,meta,arm):
    ok=availability(meta,arm);e=np.abs(p-y).mean(axis=1)
    result={"all_diagnostic":a.measure(p,y),"observed_input_gate_coverage":float(ok.mean()),
            "input_gate_passed":int(ok.sum()),"cases":len(ok),"input_gate_accepted_mae":float(e[ok].mean()) if ok.any() else None}
    vf=np.array([v["visible_fraction"] for v in meta]);low=vf<.60
    result["low_visibility"]={"cases":int(low.sum()),"diagnostic_mae":float(e[low].mean()) if low.any() else None}
    return result
def train(data,arm,seed,epochs,out):
    tx=[];ty=[]
    for mode in TRAIN:
        r=data["train"]["conditions"][mode]
        ok=np.asarray([m["has_target_point"] for m in r["meta"]])
        tx.append(inputs(r["x"][ok],arm));ty.append(data["train"]["y"][ok])
    tx=torch.cat(tx);ty=torch.cat(ty)
    vx=[];vy=[]
    for mode in TRAIN:
        r=data["valid"]["conditions"][mode];ok=np.asarray([m["has_target_point"] for m in r["meta"]])
        vx.append(inputs(r["x"][ok],arm));vy.append(data["valid"]["y"][ok])
    vx=torch.cat(vx);vy=torch.cat(vy).numpy()
    torch.manual_seed(seed);m=Net();initial=weight_hash(m);opt=torch.optim.AdamW(m.parameters(),lr=.002)
    g=torch.Generator().manual_seed(seed+7);best=float("inf");hist=[];path=out/(arm+".safetensors")
    for e in range(epochs):
        m.train();losses=[]
        for ix in torch.randperm(len(tx),generator=g).split(64):
            opt.zero_grad(set_to_none=True);loss=F.mse_loss(m(tx[ix]),ty[ix])
            if not torch.isfinite(loss):raise RuntimeError("nonfinite")
            loss.backward();opt.step();losses.append(float(loss.detach()))
        vl=float(np.mean((predict(m,vx)-vy)**2));hist.append({"epoch":e+1,"train_loss":float(np.mean(losses)),"validation_mse":vl})
        if vl<best:
            best=vl;save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(path))
    m.load_state_dict(load_file(str(path)));r=Net();r.load_state_dict(load_file(str(path)))
    y=data["test"]["y"].numpy();prior=ty.numpy().mean(axis=0);scores={};pred={}
    for mode,d in data["test"]["conditions"].items():
        x=inputs(d["x"],arm);p=predict(m,x);pred[mode]=p
        scores[mode]=assess(p,y,d["meta"],arm)
        scores[mode]["prior"]=a.measure(np.broadcast_to(prior,y.shape),y)
        scores[mode]["shuffled"]=a.measure(predict(m,x.roll(1,dims=0)),y)
        scores[mode]["reload_exact"]=bool(np.array_equal(p,predict(r,x)))
    return {"parameters":sum(v.numel() for v in m.parameters()),"exposures_per_epoch":len(tx),"weights_changed":initial!=weight_hash(m),
            "checkpoint_sha256":sha(path.read_bytes()),"history":hist,"conditions":scores},pred
def review(out,data,preds,mode):
    d=data["test"]["conditions"][mode];y=data["test"]["y"].numpy()
    im=Image.new("RGB",(800,34+8*90),"white");dr=ImageDraw.Draw(im)
    for j,title in enumerate(("Observed RGB + point","Simulated visible mask","Truth rig","RGB prediction","Fusion prediction")):dr.text((160*j+3,8),title,fill="black")
    for i in range(min(8,len(y))):
        x=d["x"][i].numpy().transpose(1,2,0);rgb=x[:,:,:3].copy();rgb[x[:,:,4]>0]=[255,50,30]
        mask=np.repeat(x[:,:,3,None],3,axis=2)
        imgs=[rgb,mask,a.render(y[i],0)[0],a.render(preds["rgb-point"][mode][i],0)[0],a.render(preds["rgb-mask-point"][mode][i],0)[0]]
        for j,buf in enumerate(imgs):im.paste(Image.fromarray(buf).resize((156,78),Image.Resampling.NEAREST),(160*j,34+i*90))
    im.save(out/(mode+"-review.png"))
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--seed",type=int,required=True);p.add_argument("--epochs",type=int,default=24);b=p.parse_args()
    if not 1<=b.epochs<=40:raise ValueError("epoch cap")
    assert style.git_blob(Path(a.__file__).read_bytes())==style.SOURCE_BLOB
    assert style.git_blob(Path(style.__file__).read_bytes())=="5b6ed433d365058ff12047e371f0a8bafbdc81aa"
    b.out.mkdir(parents=True,exist_ok=False);start=time.monotonic();torch.set_num_threads(2);torch.manual_seed(b.seed);torch.use_deterministic_algorithms(True)
    data,manifest=arrays(b.seed);write(b.out/"corpus.json",manifest)
    arms={};preds={}
    for arm in ARMS:
        arms[arm],preds[arm]=train(data,arm,b.seed,b.epochs,b.out)
        print(json.dumps({"arm":arm,"metrics":{k:v["all_diagnostic"] for k,v in arms[arm]["conditions"].items()}},sort_keys=True),flush=True)
    truth=data["test"]["y"].numpy();pairids=data["test"]["pair_ids"]
    deltas={arm:{mode:style.bootstrap_delta(preds["rgb-point"][mode],preds[arm][mode],truth,pairids,b.seed+i) for i,mode in enumerate(CONDITIONS)} for arm in ARMS[1:]}
    sw=data["test"]["conditions"]["swapped-mask"]["meta"]
    swap_count=sum(v["has_target_point"] for v in sw);swap_rejected=sum(v["has_target_point"] and not v["point_mask_consistent"] for v in sw)
    no_point=[{"has_target_point":False,"point_mask_consistent":False}]
    assert all(not availability(no_point,arm)[0] for arm in ARMS)
    gates={"group_and_scene_disjoint":True,"exact_nonempty_observations_disjoint":True,
           "matched_exposure_capacity":len({(v["parameters"],v["exposures_per_epoch"]) for v in arms.values()})==1,
           "all_weights_changed":all(v["weights_changed"] for v in arms.values()),
           "all_checkpoint_reloads_exact":all(v["reload_exact"] for arm in arms.values() for v in arm["conditions"].values()),
           "swapped_visible_mask_rejected":swap_count>0 and swap_count==swap_rejected,"no_point_abstains":True,
           "mask_perturbation_preserves_rgb_and_point":True}
    f=arms["rgb-mask-point"]["conditions"];raw=arms["rgb-point"]["conditions"]
    quality={"fusion_improves_overlap":deltas["rgb-mask-point"]["overlap"]["mean_mae_reduction"]>=.005,
             "fusion_improves_unseen":deltas["rgb-mask-point"]["severe-unseen"]["mean_mae_reduction"]>=.005,
             "fusion_seen_regression_at_most_0_02":f["light"]["all_diagnostic"]["normalized_mae"]<=raw["light"]["all_diagnostic"]["normalized_mae"]+.02,
             "no_refuse_all_on_clean_masks":f["overlap"]["observed_input_gate_coverage"]>=.80}
    write(b.out/"predictions.json",{"targets":truth.tolist(),"pair_ids":pairids,
        "meta":{k:v["meta"] for k,v in data["test"]["conditions"].items()},"arms":{k:{m:p.tolist() for m,p in v.items()} for k,v in preds.items()}})
    for mode in ("overlap","severe-unseen","corrupted-mask"):review(b.out,data,preds,mode)
    report={"scope":"simulated visible ID masks and target prompts, two-view layered schematic actor pairs; not actual segmentation or physical depth",
            "seed":b.seed,"epochs":b.epochs,"corpus":manifest,"arms":arms,"pair_group_bootstrap":deltas,
            "swapped_mask_prompt_negative":{"applicable":swap_count,"rejected":swap_rejected},"gates":gates,"quality":quality,
            "passed":all(gates.values()),"quality_passed":all(quality.values()),"seconds":time.monotonic()-start,"source_sha256":sha(Path(__file__).read_bytes())}
    write(b.out/"report.json",report);print(json.dumps({"gates":gates,"quality":quality,"quality_passed":report["quality_passed"],
        "swap":report["swapped_mask_prompt_negative"],"delta":deltas},sort_keys=True),flush=True)
    if not report["passed"]:raise SystemExit(2)
if __name__=="__main__":main()
