#!/usr/bin/env python3
"""Fresh schematic style generalization experiment; observed RGB only at inference."""
import argparse, hashlib, itertools, json, time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
import torch
from torch.nn import functional as F
from safetensors.torch import save_file,load_file
import articulation_witness as a

SOURCE_BLOB="e743942b0dc696e9092a8080eb4b2174d59d4f0c"
DOMAINS=("shaded","cel","unseen-line","unseen-palette-noise")
ARMS=(("raw",False,False),("raw-consistency",False,True),("foreground",True,False),("foreground-consistency",True,True))
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def git_blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def foreground(rgb):
    """Fixed RGB-only per-view background estimation, not a supplied true mask."""
    if rgb.shape!=(64,128,3) or rgb.dtype!=np.uint8:raise ValueError("RGB shape")
    masks=[]
    for i in (0,64):
        v=rgb[:,i:i+64].astype(np.int16)
        corners=np.concatenate([v[:3,:3].reshape(-1,3),v[:3,-3:].reshape(-1,3),
                                v[-3:,:3].reshape(-1,3),v[-3:,-3:].reshape(-1,3)])
        bg=np.median(corners,axis=0)
        masks.append(np.max(np.abs(v-bg),axis=2)>8)
    return np.concatenate(masks,axis=1)
def image_for(v,domain,rng):
    # Rendering truth mask is used exclusively to score foreground extraction,
    # never as a feature or input to the network.
    rgb,true_mask=a.render(v,min(domain,2) if domain!=3 else 1)
    if domain==3:
        # Unseen channel permutation, inversion, contrast compression and noise.
        # Random stream is independent of parameter values; not used in training.
        rgb=255-rgb[:,:,[2,0,1]]
        rgb=np.clip(np.rint(rgb.astype(np.float32)*.65+35)+rng.integers(-3,4,size=rgb.shape),0,255).astype(np.uint8)
    return rgb,true_mask
def make_arrays(rows,seed):
    data={};manifest={};groups=set();seen={}
    for si,(split,rr) in enumerate(rows.items()):
        gs={r["group"] for r in rr}
        if groups&gs:raise ValueError("group leakage")
        groups|=gs;images={};mask_images={};mask_scores={};rng=np.random.default_rng(seed+10000+si)
        for domain,name in enumerate(DOMAINS):
            raw=[];obs=[];ms=[]
            for row in rr:
                rgb,truth=image_for(row["v"],domain,rng)
                mask=foreground(rgb);v=np.repeat((mask.astype(np.uint8)*255)[:,:,None],3,axis=2)
                for kind,buf in (("rgb",rgb),("foreground",v)):
                    h=sha(buf.tobytes());key=(kind,h)
                    if key in seen and seen[key]!=split:raise ValueError("exact observation crosses split: "+kind)
                    seen[key]=split
                raw.append(rgb.transpose(2,0,1));obs.append(v.transpose(2,0,1))
                ms.append(float((mask&truth).sum()/max(1,(mask|truth).sum())))
            images[name]=torch.from_numpy(np.stack(raw));mask_images[name]=torch.from_numpy(np.stack(obs));mask_scores[name]=float(np.mean(ms))
        y=torch.from_numpy(np.stack([r["v"] for r in rr]))
        data[split]={"raw":images,"foreground":mask_images,"y":y,"group_ids":[r["group"] for r in rr],"mask_iou":mask_scores}
        manifest[split]={"groups":len(gs),"scenes":len(rr),"group_scene_sha256":sha(a.canon([(r["group"],r["scene"]) for r in rr]).encode()),
                         "domain_rgb_sha256":{k:sha(v.numpy().tobytes()) for k,v in images.items()},
                         "domain_observed_foreground_sha256":{k:sha(v.numpy().tobytes()) for k,v in mask_images.items()},
                         "observed_foreground_iou":mask_scores}
    return data,manifest
def weights_hash(m):
    h=hashlib.sha256()
    for k,v in sorted(m.state_dict().items()):h.update(k.encode());h.update(v.detach().numpy().tobytes())
    return h.hexdigest()
@torch.no_grad()
def predict(m,x):
    m.eval();return torch.cat([m(b,torch.zeros(len(b),dtype=torch.long)) for b in x.split(64)]).numpy()
def train_arm(data,seed,epochs,name,use_foreground,consistent,out):
    kind="foreground" if use_foreground else "raw"
    tx=torch.stack([data["train"][kind][s] for s in DOMAINS[:2]],dim=1);ty=data["train"]["y"]
    vx=[data["valid"][kind][s] for s in DOMAINS[:2]];vy=data["valid"]["y"].numpy()
    torch.manual_seed(seed);m=a.Net(False);initial=weights_hash(m);opt=torch.optim.AdamW(m.parameters(),lr=.002)
    g=torch.Generator().manual_seed(seed+7);best=float("inf");hist=[];path=out/(name+".safetensors")
    for e in range(epochs):
        m.train();losses=[]
        for ix in torch.randperm(len(tx),generator=g).split(32):
            opt.zero_grad(set_to_none=True);pair=tx[ix].reshape(-1,3,64,128)
            pred=m(pair,torch.zeros(len(pair),dtype=torch.long)).reshape(len(ix),2,14)
            supervised=F.mse_loss(pred,ty[ix,None,:].expand_as(pred))
            penalty=F.mse_loss(pred[:,0],pred[:,1])
            loss=supervised+(.5*penalty if consistent else 0)
            if not torch.isfinite(loss):raise RuntimeError("nonfinite")
            loss.backward();opt.step();losses.append(float(loss.detach()))
        vl=float(np.mean([np.mean((predict(m,v)-vy)**2) for v in vx]))
        hist.append({"epoch":e+1,"train_loss":float(np.mean(losses)),"seen_validation_mse":vl})
        if vl<best:
            best=vl;save_file({k:v.detach().contiguous() for k,v in m.state_dict().items()},str(path))
    m.load_state_dict(load_file(str(path)));r=a.Net(False);r.load_state_dict(load_file(str(path)))
    y=data["test"]["y"].numpy();prior=data["train"]["y"].numpy().mean(axis=0);result={}
    predictions={}
    for s in DOMAINS:
        x=data["test"][kind][s];pp=predict(m,x);replay=predict(r,x)
        shuffled=predict(m,x.roll(1,dims=0))
        result[s]={"learned":a.measure(pp,y),"prior":a.measure(np.broadcast_to(prior,y.shape),y),
                   "shuffled":a.measure(shuffled,y),"reload_exact":bool(np.array_equal(pp,replay))}
        predictions[s]=pp
    return {"parameters":sum(v.numel() for v in m.parameters()),"weights_changed":initial!=weights_hash(m),"history":hist,"domains":result,
            "exposures_per_epoch":2*len(tx),"checkpoint_sha256":sha(path.read_bytes()),
            "input":kind,"consistency_weight":.5 if consistent else 0},predictions
def bootstrap_delta(raw,candidate,truth,groups,seed):
    err0=np.abs(raw-truth).mean(axis=1);err1=np.abs(candidate-truth).mean(axis=1)
    ids=sorted(set(groups));g=np.asarray(groups)
    per_group=np.array([(err0[g==i]-err1[g==i]).mean() for i in ids],dtype=np.float64)
    rng=np.random.default_rng(seed);draw=per_group[rng.integers(0,len(ids),size=(1000,len(ids)))].mean(axis=1)
    return {"groups":len(ids),"mean_mae_reduction":float(per_group.mean()),"paired_group_bootstrap_95pct":[float(v) for v in np.quantile(draw,[.025,.975])]}
def gallery(path,rows,data,pred,domain):
    canvas=Image.new("RGB",(640,34+8*90),"white");d=ImageDraw.Draw(canvas)
    for j,title in enumerate(("Observed RGB","Estimated mask","Raw prediction","Foreground + paired")):d.text((j*160+3,8),title,fill="black")
    s=DOMAINS[domain];truth=data["test"]
    for i,row in enumerate(rows[:8]):
        imgs=[truth["raw"][s][i].numpy().transpose(1,2,0),truth["foreground"][s][i].numpy().transpose(1,2,0),
              a.render(pred["raw"][s][i],0)[0],a.render(pred["foreground-consistency"][s][i],0)[0]]
        for j,im in enumerate(imgs):canvas.paste(Image.fromarray(im).resize((156,78),Image.Resampling.NEAREST),(160*j,34+i*90))
    canvas.save(path)
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--seed",type=int,required=True);p.add_argument("--epochs",type=int,default=24);b=p.parse_args()
    if not 1<=b.epochs<=40:raise ValueError("epoch cap")
    assert git_blob(Path(a.__file__).read_bytes())==SOURCE_BLOB
    b.out.mkdir(parents=True,exist_ok=False);start=time.monotonic();torch.set_num_threads(2);torch.manual_seed(b.seed);torch.use_deterministic_algorithms(True)
    rows=a.make_corpus(b.seed,(96,24,24),(8,4,4));data,manifest=make_arrays(rows,b.seed);write(b.out/"corpus.json",manifest)
    arms={};pred={}
    for name,use_fg,consistency in ARMS:
        arms[name],pred[name]=train_arm(data,b.seed,b.epochs,name,use_fg,consistency,b.out)
        print(json.dumps({"arm":name,"domains":{k:v["learned"] for k,v in arms[name]["domains"].items()}},sort_keys=True),flush=True)
    truth=data["test"]["y"].numpy();groups=data["test"]["group_ids"];deltas={}
    for name in arms:
        if name=="raw":continue
        deltas[name]={s:bootstrap_delta(pred["raw"][s],pred[name][s],truth,groups,b.seed+i) for i,s in enumerate(DOMAINS)}
    primary=arms["foreground-consistency"]["domains"];base=arms["raw"]["domains"]
    quality={"unseen_mae_improved_by_0_01":all(deltas["foreground-consistency"][s]["mean_mae_reduction"]>=.01 for s in DOMAINS[2:]),
             "unseen_better_than_uninformed":all(primary[s]["learned"]["normalized_mae"]<primary[s]["prior"]["normalized_mae"] for s in DOMAINS[2:]),
             "seen_mae_regression_at_most_0_02":all(primary[s]["learned"]["normalized_mae"]<=base[s]["learned"]["normalized_mae"]+.02 for s in DOMAINS[:2])}
    gates={"group_disjoint":True,"cross_split_exact_rgb_and_foreground_disjoint":True,
           "matched_exposure_and_capacity":len({(v["parameters"],v["exposures_per_epoch"]) for v in arms.values()})==1,
           "all_weights_changed":all(v["weights_changed"] for v in arms.values()),
           "all_checkpoint_reloads_exact":all(d["reload_exact"] for v in arms.values() for d in v["domains"].values()),
           "observed_rgb_only_inference":True}
    write(b.out/"predictions.json",{"targets":truth.tolist(),"group_ids":groups,
                                  "arms":{k:{s:v.tolist() for s,v in x.items()} for k,x in pred.items()}})
    for i in (2,3):gallery(b.out/(DOMAINS[i]+"-review.png"),rows["test"],data,pred,i)
    result={"scope":"original schematic two-view mannequin, held-out morphology groups and two unseen visual treatments; not actual human/anime inference",
            "seed":b.seed,"epochs":b.epochs,"source_sha256":sha(Path(__file__).read_bytes()),"pinned_renderer_git_blob":SOURCE_BLOB,
            "corpus":manifest,"arms":arms,"paired_group_bootstrap":deltas,"gates":gates,"quality_gates":quality,
            "smoke_passed":all(gates.values()),"quality_passed":all(quality.values()),"seconds":time.monotonic()-start}
    write(b.out/"report.json",result);print(json.dumps({"gates":gates,"quality_gates":quality,"quality_passed":result["quality_passed"],"deltas":deltas},sort_keys=True),flush=True)
    if not result["smoke_passed"]:raise SystemExit(2)
if __name__=="__main__":main()
