#!/usr/bin/env python3
"""Public synthetic compositional CSG learning witness, not a native graph or human model."""
import argparse, hashlib, itertools, json, random, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import torch
from torch import nn
from torch.nn import functional as F
from safetensors.torch import save_file, load_file

N=16
# operation, base kind, base dimensions, second kind, relative origin, second dimensions
FIELDS=("op","base-kind","base-w","base-d","base-h","part-kind","offset-x","offset-y","offset-z","part-w","part-d","part-h")
LIMITS=(2,2,4,4,4,2,5,5,5,4,4,4)
GRID=np.ogrid[:N,:N,:N]
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def sha(x):return hashlib.sha256(x).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def program(t):
    if len(t)!=len(FIELDS) or any(type(v) is not int or not 0<=v<n for v,n in zip(t,LIMITS)):raise ValueError("token domain")
    return {"schema":"csg-witness/v1","op":("union","difference")[t[0]],
            "base":{"kind":("box","cylinder")[t[1]],"origin":[3,3,3],"size":[6+v for v in t[2:5]]},
            "part":{"kind":("box","cylinder")[t[5]],"origin":[1+2*v for v in t[6:9]],"size":[3+v for v in t[9:12]]}}
def solid(p):
    x,y,z=p["origin"];w,d,h=p["size"];xx,yy,zz=GRID
    b=(xx>=x)&(xx<x+w)&(yy>=y)&(yy<y+d)&(zz>=z)&(zz<z+h)
    if p["kind"]=="cylinder":
        b&=((xx+.5-x-w/2)/(w/2))**2+((yy+.5-y-d/2)/(d/2))**2<=1
    return b
def compile_tokens(t):
    p=program(t);a=solid(p["base"]);b=solid(p["part"])
    if not (a&b).any():raise ValueError("disjoint operands")
    v=(a|b) if p["op"]=="union" else (a&~b)
    if not v.any() or np.array_equal(v,a):raise ValueError("empty/no-op CSG")
    return v
def render(v):
    channels=[]
    for axis in range(3):
        m=v.any(axis=axis)
        first=(v.argmax(axis=axis)+1)/N
        last=(N-np.flip(v,axis=axis).argmax(axis=axis))/N
        channels.extend([m.astype(np.float32),np.where(m,first,0).astype(np.float32),np.where(m,last,0).astype(np.float32)])
    return np.stack(channels)
def silence_depth(x):
    y=x.clone();y[:,[1,2,4,5,7,8]]=0;return y
def overlap(a,b):return float((a&b).sum()/max(1,(a|b).sum()))
def ambiguity():
    a=[1,0,2,2,2,0,2,2,2,0,0,0];b=[1,0,2,2,2,0,3,2,2,0,0,0]
    av=compile_tokens(a);bv=compile_tokens(b);ar=render(av);br=render(bv)
    same=bool(np.array_equal(ar,br));different=not np.array_equal(av,bv)
    if not same or not different:raise AssertionError("hidden cavity ambiguity control")
    return {"a":program(a),"b":program(b),"all_nine_observation_channels_equal":same,"different_occupied_voxels":int((av^bv).sum()),"voxel_iou":overlap(av,bv),"interpretation":"observations do not identify hidden cavities uniquely"}
def corpus(seed):
    rng=random.Random(seed);groups=list(itertools.product(range(2),range(4),range(4),range(4)));rng.shuffle(groups)
    partitions={};cursor=0
    for split,ng in (("train",64),("valid",16),("test",16)):
        partitions[split]=groups[cursor:cursor+ng];cursor+=ng
    # Reserve each clean base's silhouette for its own split, before sampling any scene.
    # This prevents an added part in one split from consuming an otherwise necessary
    # subtraction observation in another split.
    owner={};reserved={}
    for split,chosen in partitions.items():
        for g in chosen:
            base=solid(program([0,*g,0,0,0,0,0,0,0])["base"])
            obs=render(base);sid=sha(obs[[0,3,6]].astype(np.uint8).tobytes())
            if sid in reserved and reserved[sid]!=split:raise RuntimeError("base silhouette partition collision")
            reserved[sid]=split
    seen_full=set();splits={};manifest={}
    for split,chosen in partitions.items():
        xs=[];ys=[];view_ids=[];full_ids=[];voxel_ids=[];rejected=0
        for g in chosen:
            base=render(solid(program([0,*g,0,0,0,0,0,0,0])["base"]))
            for op in range(2):
                count=0
                for _ in range(20000):
                    t=[op,*g,rng.randrange(2),*(rng.randrange(5) for _ in range(3)),*(rng.randrange(4) for _ in range(3))]
                    try:v=compile_tokens(t)
                    except ValueError:rejected+=1;continue
                    im=render(v);sid=sha(im[[0,3,6]].astype(np.uint8).tobytes());fid=sha(im.astype("<f4").tobytes())
                    # Full observations must be unique. Silhouettes may recur only
                    # within a split: invisible-to-silhouette but depth-visible cuts
                    # are a central part of this comparison. Totally hidden cuts
                    # remain in the separate explicit ambiguity witness.
                    if np.array_equal(im,base) or fid in seen_full or (sid in reserved and reserved[sid]!=split) or (sid in owner and owner[sid]!=split):
                        rejected+=1;continue
                    seen_full.add(fid);owner[sid]=split;view_ids.append(sid);full_ids.append(fid);voxel_ids.append(sha(v.astype(np.uint8).tobytes()));xs.append(im);ys.append(t);count+=1
                    if count==12:break
                if count!=12:raise RuntimeError("group sampling exhausted: "+canon({"split":split,"group":g,"op":op,"count":count}))
        splits[split]=(torch.from_numpy(np.stack(xs)),torch.tensor(ys,dtype=torch.long))
        manifest[split]={"groups":[list(g) for g in chosen],"count":len(ys),"union":len(ys)//2,"difference":len(ys)//2,
                         "unique_silhouettes":len(set(view_ids)),"within_split_silhouette_repetitions":len(view_ids)-len(set(view_ids)),
                         "program_sha256":sha(canon(ys).encode()),"silhouette_hashes_sha256":sha(canon(view_ids).encode()),
                         "full_observation_hashes_sha256":sha(canon(full_ids).encode()),"voxel_hashes_sha256":sha(canon(voxel_ids).encode()),"rejected_draws":rejected}
    sets=[{tuple(g) for g in x["groups"]} for x in manifest.values()]
    assert not any(a&b for a,b in itertools.combinations(sets,2))
    assert len(seen_full)==sum(v["count"] for v in manifest.values())
    assert len(owner)==sum(v["unique_silhouettes"] for v in manifest.values())
    return splits,manifest
class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=nn.Sequential(nn.Flatten(),nn.Linear(9*N*N,256),nn.GELU(),nn.Linear(256,128),nn.GELU(),nn.Linear(128,len(FIELDS)*5))
        mask=torch.zeros(len(FIELDS),5,dtype=torch.bool)
        for i,k in enumerate(LIMITS):mask[i,:k]=True
        self.register_buffer("allowed",mask)
    def forward(self,x):return self.net(x).reshape(-1,len(FIELDS),5).masked_fill(~self.allowed,-10000)
def digest(m):
    h=hashlib.sha256()
    for k,t in sorted(m.state_dict().items()):h.update(k.encode());h.update(t.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()
@torch.no_grad()
def pred(m,x):
    m.eval();return torch.cat([m(b).argmax(-1) for b in x.split(128)])
def measure(p,y):
    correct=(p==y);valid=[];iou=[];sil=[];ops=[]
    for a,b in zip(p.tolist(),y.tolist()):
        bv=compile_tokens(b);ops.append(b[0])
        try:
            av=compile_tokens(a);valid.append(1)
            iou.append(overlap(av,bv));sil.append(overlap(render(av)[[0,3,6]]>0,render(bv)[[0,3,6]]>0))
        except ValueError:valid.append(0);iou.append(0.);sil.append(0.)
    return {"valid_rate":float(np.mean(valid)),"exact_rate":float(correct.all(dim=1).float().mean()),"token_accuracy":float(correct.float().mean()),
            "voxel_iou":float(np.mean(iou)),"silhouette_iou":float(np.mean(sil)),
            "union_iou":float(np.mean([v for v,o in zip(iou,ops) if o==0])),"difference_iou":float(np.mean([v for v,o in zip(iou,ops) if o==1]))}
def train_arm(data,mode,seed,epochs,out):
    inputs={k:(silence_depth(x) if mode=="silhouette" else x,y) for k,(x,y) in data.items()}
    tx,ty=inputs["train"];vx,vy=inputs["valid"];qx,qy=inputs["test"]
    torch.manual_seed(seed);m=Net();initial=digest(m);opt=torch.optim.AdamW(m.parameters(),lr=.0015,weight_decay=.01);g=torch.Generator().manual_seed(seed+7)
    best=-1.;hist=[];path=out/(mode+".safetensors")
    for e in range(epochs):
        m.train();losses=[]
        for i in torch.randperm(len(tx),generator=g).split(64):
            opt.zero_grad(set_to_none=True);loss=F.cross_entropy(m(tx[i]).reshape(-1,5),ty[i].reshape(-1))
            if not torch.isfinite(loss):raise RuntimeError("nonfinite loss")
            loss.backward();opt.step();losses.append(float(loss.detach()))
        v=float((pred(m,vx)==vy).float().mean());hist.append({"epoch":e+1,"train_loss":float(np.mean(losses)),"valid_token_accuracy":v})
        if v>best:best=v;save_file({k:t.detach().contiguous() for k,t in m.state_dict().items()},str(path))
        if (e+1)%8==0:print(canon({"mode":mode,**hist[-1]}),flush=True)
    m.load_state_dict(load_file(str(path)));p=pred(m,qx)
    r=Net();r.load_state_dict(load_file(str(path)))
    prior=torch.stack([ty[:,i].mode().values for i in range(len(FIELDS))]).expand_as(qy)
    result={"learned":measure(p,qy),"prior":measure(prior,qy),"shuffled":measure(pred(m,qx.roll(1,dims=0)),qy),
            "reload_exact":bool(torch.equal(p,pred(r,qx))),"weights_changed":initial!=digest(m),"history":hist,"parameters":sum(x.numel() for x in m.parameters()),
            "checkpoint_sha256":sha(path.read_bytes())}
    write(out/(mode+"-predictions.json"),[{"pred":program(a),"target":program(b)} for a,b in zip(p.tolist(),qy.tolist())])
    return result,p
def montage(out,y,arms):
    canvas=Image.new("RGB",(576,32+8*72),"white");d=ImageDraw.Draw(canvas)
    for j,title in enumerate(("Ground truth","Silhouette","Depth enhanced")):d.text((j*192+4,8),title,fill="black")
    for i,b in enumerate(y.tolist()[:8]):
        for j,t in enumerate((b,arms["silhouette"][i].tolist(),arms["depth"][i].tolist())):
            x=j*192;y0=32+i*72
            try:v=compile_tokens(t)
            except ValueError:d.text((x+10,y0+24),"INVALID CSG",fill="black");continue
            for k,axis in enumerate(range(3)):
                im=Image.fromarray((v.any(axis=axis)*255).astype(np.uint8)).resize((60,60),Image.Resampling.NEAREST).convert("RGB")
                canvas.paste(im,(x+k*62,y0))
    canvas.save(out/"review.png")
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--seed",type=int,required=True);p.add_argument("--epochs",type=int,default=32);a=p.parse_args()
    if not 1<=a.epochs<=64:raise ValueError("epoch cap")
    a.out.mkdir(parents=True,exist_ok=False);start=time.monotonic();torch.set_num_threads(2);torch.manual_seed(a.seed);torch.use_deterministic_algorithms(True)
    amb=ambiguity();data,m=corpus(a.seed);write(a.out/"corpus.json",m);write(a.out/"ambiguity.json",amb)
    arms={};preds={}
    for mode in ("silhouette","depth"):
        arms[mode],preds[mode]=train_arm(data,mode,a.seed,a.epochs,a.out);print(canon({"mode":mode,"scores":arms[mode]["learned"]}),flush=True)
    montage(a.out,data["test"][1],preds)
    gates={"group_disjoint":True,"silhouette_cross_split_duplicates_zero":True,"full_observation_duplicates_zero":True,"hidden_cavity_control":amb["all_nine_observation_channels_equal"],
           "weights_changed":all(x["weights_changed"] for x in arms.values()),"reload_exact":all(x["reload_exact"] for x in arms.values()),
           "matched_parameters":arms["silhouette"]["parameters"]==arms["depth"]["parameters"]}
    quality={k:v["learned"]["valid_rate"]>=.95 and v["learned"]["voxel_iou"]>=.85 and v["learned"]["difference_iou"]>=.80 and v["learned"]["voxel_iou"]>v["shuffled"]["voxel_iou"] for k,v in arms.items()}
    report={"scope":"synthetic two-operand voxel CSG, group-disjoint holdout, full observations unique; repeated silhouettes only within split; no real-world/native human claim","seed":a.seed,"corpus":m,
            "epochs":a.epochs,"ambiguity":amb,"arms":arms,"gates":gates,"smoke_passed":all(gates.values()),"quality_passed":quality,
            "source_sha256":sha(Path(__file__).read_bytes()),"seconds":time.monotonic()-start}
    write(a.out/"report.json",report);print(canon({"gates":gates,"quality_passed":quality,"smoke_passed":report["smoke_passed"]}),flush=True)
    if not report["smoke_passed"]:raise SystemExit(2)
if __name__=="__main__":main()
