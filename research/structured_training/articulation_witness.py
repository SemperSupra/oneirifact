#!/usr/bin/env python3
"""Original procedural mannequin: paired style learning and group-disjoint holdout.
Schematic only: not anatomical human, clinical, real photograph, or anime evidence.
"""
import argparse, hashlib, json, os, random, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import torch
from torch import nn

STYLES=("shaded-schematic","flat-cel","line-unseen")
FIELDS=("torso","shoulder_half","hip_half","arm_length","leg_length","head_radius",
        "left_arm_lateral","left_arm_depth","right_arm_lateral","right_arm_depth",
        "left_leg_lateral","left_leg_depth","right_leg_lateral","right_leg_depth")
W,H=64,64
LOW=np.array([.48,.16,.12,.43,.55,.09]+[-.65]*8,dtype=np.float32)
HIGH=np.array([.72,.27,.21,.69,.88,.15]+[.65]*8,dtype=np.float32)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def sha(x):return hashlib.sha256(x).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def physical(v):return LOW+np.asarray(v,dtype=np.float32)*(HIGH-LOW)
def skeleton(v):
    t,s,h,a,l,r,*ang=physical(v)
    pts=[np.array(x,dtype=np.float32) for x in [(0,0,0),(0,0,t),(0,0,t+r*1.35),(-s,0,t),(s,0,t),(-h,0,0),(h,0,0)]]
    for i,(base,length,sign) in enumerate(((3,a,-1),(4,a,1),(5,l,-1),(6,l,1))):
        x,y=ang[2*i:2*i+2]; direction=np.array([sign*np.sin(x),np.sin(y),-np.cos(x)*np.cos(y)])
        direction/=np.linalg.norm(direction)
        pts.extend([pts[base]+direction*length*.52,pts[base]+direction*length])
    return np.stack(pts)
EDGES=((0,1,6),(1,3,4),(1,4,4),(0,5,4),(0,6,4),(3,7,3),(7,8,3),(4,9,3),(9,10,3),(5,11,4),(11,12,4),(6,13,4),(13,14,4))
COLORS=((114,139,177),(194,98,78),(194,98,78),(115,171,125),(115,171,125),(219,142,88),(219,142,88),(102,142,207),(102,142,207),(194,125,155),(194,125,155),(117,167,117),(117,167,117))
def render(v,style):
    p=skeleton(v); result=[]
    for axis in (0,1):
        coords=[(int(round(32+28*x[axis])),int(round(31-28*x[2]))) for x in p]
        mask=Image.new("L",(W,H)); md=ImageDraw.Draw(mask)
        bg=((231,237,242),(253,247,228),(255,255,255))[style]
        im=Image.new("RGB",(W,H),bg); d=ImageDraw.Draw(im)
        for k,(a,b,w) in enumerate(EDGES):
            width=w*2
            md.line([coords[a],coords[b]],fill=255,width=width)
            if style==0:
                d.line([coords[a],coords[b]],fill=(40,48,59),width=width+2)
                d.line([coords[a],coords[b]],fill=COLORS[k],width=width)
            elif style==1:
                d.line([coords[a],coords[b]],fill=tuple(min(255,c+25) for c in COLORS[k]),width=width)
            else:
                d.line([coords[a],coords[b]],fill=(10,10,10),width=width+2)
                d.line([coords[a],coords[b]],fill=(235,235,235),width=max(1,width-2))
        x,z=coords[2]; rr=max(2,int(round(28*physical(v)[5])))
        box=(x-rr,z-rr,x+rr,z+rr)
        md.ellipse(box,fill=255)
        d.ellipse(box,fill=((208,167,135),(237,188,153),(245,245,245))[style],outline=(28,28,28),width=1)
        result.append((np.asarray(im),np.asarray(mask)>0))
    return np.concatenate([r[0] for r in result],axis=1),np.concatenate([r[1] for r in result],axis=1)
def make_corpus(seed,nident,nposes):
    rng=np.random.default_rng(seed); splits={}; groups=set(); scenes=set()
    for split,n,pn in zip(("train","valid","test"),nident,nposes):
        rows=[]
        for i in range(n):
            morphology=rng.uniform(.06,.94,6).astype(np.float32)
            group=sha(morphology.tobytes())
            if group in groups:raise ValueError("identity leakage")
            groups.add(group)
            for k in range(pn):
                v=np.concatenate([morphology,rng.uniform(.04,.96,8).astype(np.float32)])
                ident=sha(v.tobytes())
                if ident in scenes:raise ValueError("scene leakage")
                scenes.add(ident)
                rows.append({"group":group,"scene":ident,"v":v})
        splits[split]=rows
    return splits
def arrays(rows,styles):
    xx=[];yy=[];ss=[]
    for r in rows:
        for style in styles:
            image,_=render(r["v"],style)
            xx.append(image.transpose(2,0,1));yy.append(r["v"]);ss.append(style)
    return torch.tensor(np.stack(xx),dtype=torch.uint8),torch.tensor(np.stack(yy)),torch.tensor(ss)
class Net(nn.Module):
    def __init__(self,conditioned):
        super().__init__();self.conditioned=conditioned
        self.conv=nn.Sequential(nn.Conv2d(3,12,5,stride=2,padding=2),nn.ReLU(),
            nn.Conv2d(12,24,3,stride=2,padding=1),nn.ReLU(),nn.Conv2d(24,32,3,stride=2,padding=1),nn.ReLU(),
            nn.AdaptiveAvgPool2d((4,8)),nn.Flatten())
        self.head=nn.Sequential(nn.Linear(32*4*8+3,128),nn.ReLU(),nn.Linear(128,14),nn.Sigmoid())
    def forward(self,x,s):
        x=self.conv(x.float()/255)
        style=torch.nn.functional.one_hot(s,3).float()
        style[:,2]=0
        if not self.conditioned:style=torch.zeros_like(style)
        return self.head(torch.cat([x,style],dim=1))
@torch.no_grad()
def predict(m,arr):
    m.eval();x,y,s=arr
    return torch.cat([m(x[i:i+64],s[i:i+64]) for i in range(0,len(y),64)]).numpy()
def measure(p,y):
    p=np.asarray(p);y=np.asarray(y)
    e=np.abs(p-y);joint=[];iou=[]
    for a,b in zip(p,y):
        joint.append(float(np.sqrt(((skeleton(a)-skeleton(b))**2).sum(axis=1)).mean()))
        am=render(a,0)[1];bm=render(b,0)[1];iou.append(float((am&bm).sum()/max(1,(am|bm).sum())))
    return {"normalized_mae":float(e.mean()),"morphology_mae":float(e[:,:6].mean()),"pose_mae":float(e[:,6:].mean()),
            "joint_mean_distance_model_units":float(np.mean(joint)),"silhouette_iou":float(np.mean(iou))}
def gallery(path,rows,pred,style):
    canvas=Image.new("RGB",(512,8*144+30),"white");d=ImageDraw.Draw(canvas)
    d.text((5,5),"SOURCE / GROUND TRUTH",fill="black");d.text((260,5),"PREDICTED PROCEDURAL RIG",fill="black")
    for j,(row,v) in enumerate(zip(rows[:8],pred[:8])):
        y=30+j*144
        for offset,param in ((0,row["v"]),(256,v)):
            im=Image.fromarray(render(param,style)[0]).resize((256,128),Image.Resampling.NEAREST);canvas.paste(im,(offset,y))
        d.text((5,y+129),row["scene"][:12],fill="black")
    canvas.save(path)
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--seed",type=int,default=103)
    p.add_argument("--epochs",type=int,default=16);a=p.parse_args()
    if not 1<=a.epochs<=40:raise ValueError("epoch budget")
    a.out.mkdir(parents=True,exist_ok=False);start=time.monotonic();torch.set_num_threads(2);torch.manual_seed(a.seed);torch.use_deterministic_algorithms(True)
    rows=make_corpus(a.seed,(64,16,16),(8,4,4))
    manifest={"schema":"articulation-witness/v1","rights":"original synthetic fixture; no third-party media",
              "fields":FIELDS,"units":"normalized schematic model units; not anthropometry","styles":STYLES,"splits":{}}
    seen_groups=set();seen_images={}
    for split,rr in rows.items():
        gids={r["group"] for r in rr}
        if seen_groups&gids:raise AssertionError("group crossing")
        seen_groups|=gids
        for r in rr:
            for style in range(3):
                h=sha(render(r["v"],style)[0].tobytes())
                if h in seen_images and seen_images[h]!=split:raise AssertionError("exact image collision between splits")
                seen_images[h]=split
        manifest["splits"][split]={"identities":len(gids),"scenes":len(rr),"sha256":sha(canon([(r["group"],r["scene"]) for r in rr]).encode())}
    write(a.out/"corpus.json",manifest)
    prior=np.mean([r["v"] for r in rows["train"]],axis=0)
    valid=arrays(rows["valid"],(0,1));test={s:arrays(rows["test"],(i,)) for i,s in enumerate(STYLES)}
    result={"scope":"original schematic articulated geometry; no real person/anime or anatomical fidelity claims","seed":a.seed,"corpus":manifest,"arms":{}}
    for name,styles,conditioned in (("single-style",(0,0),False),("mixed-unconditioned",(0,1),False),("mixed-conditioned",(0,1),True)):
        torch.manual_seed(a.seed);m=Net(conditioned);opt=torch.optim.AdamW(m.parameters(),lr=.002);x,y,s=arrays(rows["train"],styles)
        init=sha(b"".join(t.detach().numpy().tobytes() for t in m.parameters()));best=float("inf");hist=[]
        rng=torch.Generator().manual_seed(a.seed+1)
        for epoch in range(a.epochs):
            m.train();losses=[]
            for ix in torch.randperm(len(x),generator=rng).split(64):
                opt.zero_grad(set_to_none=True);loss=nn.functional.mse_loss(m(x[ix],s[ix]),y[ix])
                if not torch.isfinite(loss):raise RuntimeError("nonfinite")
                loss.backward();opt.step();losses.append(float(loss.detach()))
            vp=predict(m,valid);vl=float(np.mean((vp-valid[1].numpy())**2))
            hist.append({"epoch":epoch+1,"train_loss":float(np.mean(losses)),"valid_mse":vl})
            if vl<best:best=vl;torch.save(m.state_dict(),a.out/(name+".pt"))
        m.load_state_dict(torch.load(a.out/(name+".pt"),weights_only=True));final=sha(b"".join(t.detach().numpy().tobytes() for t in m.parameters()))
        restored=Net(conditioned);restored.load_state_dict(torch.load(a.out/(name+".pt"),weights_only=True))
        arm={"parameters":sum(t.numel() for t in m.parameters()),"history":hist,"weights_changed":init!=final,"styles":{},"sample_exposures_per_epoch":len(x)}
        for style,arr in test.items():
            pp=predict(m,arr);replay=predict(restored,arr);truth=arr[1].numpy()
            perm=arr[0].roll(1,dims=0);shuffled=predict(m,(perm,arr[1],arr[2]))
            arm["styles"][style]={"learned":measure(pp,truth),"prior":measure(np.broadcast_to(prior,truth.shape),truth),
                                   "shuffled":measure(shuffled,truth),"reload_equal":bool(np.array_equal(pp,replay))}
            if name=="mixed-conditioned":gallery(a.out/(style+".png"),rows["test"],pp,STYLES.index(style))
        result["arms"][name]=arm;print(canon({"arm":name,"result":arm["styles"]}),flush=True)
    gates={"weights_changed":all(x["weights_changed"] for x in result["arms"].values()),
           "reload_exact":all(s["reload_equal"] for x in result["arms"].values() for s in x["styles"].values()),
           "matched_exposure":len({x["sample_exposures_per_epoch"] for x in result["arms"].values()})==1}
    mixed=result["arms"]["mixed-conditioned"]["styles"]
    gates["visual_learning_seen_style"]=all(mixed[s]["learned"]["normalized_mae"]<mixed[s]["prior"]["normalized_mae"] for s in STYLES[:2])
    gates["shuffled_control_seen_style"]=all(mixed[s]["learned"]["normalized_mae"]<mixed[s]["shuffled"]["normalized_mae"] for s in STYLES[:2])
    result["gates"]=gates;result["passed"]=all(gates.values());result["seconds"]=time.monotonic()-start
    result["source_sha256"]=sha(Path(__file__).read_bytes());write(a.out/"report.json",result)
    print(canon({"gates":gates,"passed":result["passed"]}),flush=True)
    if not result["passed"]:raise SystemExit(2)
if __name__=="__main__":main()
