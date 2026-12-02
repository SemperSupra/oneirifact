#!/usr/bin/env python3
"""Frozen pretrained visual features -> bounded typed geometry. Not generative-text SFT.
Compare same-capacity heads on projected vision features and pixels, and controls.
"""
import argparse, gc, hashlib, json, os, time
from pathlib import Path
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["TRANSFORMERS_OFFLINE"]="1"
os.environ["TOKENIZERS_PARALLELISM"]="false"
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from transformers import AutoProcessor, AutoModelForImageTextToText
from safetensors.torch import save_file, load_file
from train import DOMAIN, PROMPT, split_data, montage, metrics, program, canonical, sha, write_json
from vlm_sft import verify_model

D=512
class Head(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=nn.Sequential(nn.Linear(D,192),nn.GELU(),nn.Linear(192,128),nn.GELU(),nn.Linear(128,56))
        mask=torch.zeros(7,8,dtype=torch.bool)
        for i,d in enumerate(DOMAIN):mask[i,list(d)]=True
        self.register_buffer("allowed",mask)
    def forward(self,x):return self.net(x).reshape(-1,7,8).masked_fill(~self.allowed,-10000)
def digest_model(m):
    h=hashlib.sha256()
    for k,t in sorted(m.state_dict().items()):
        h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
    return h.hexdigest()
@torch.no_grad()
def vision_features(model,proc,y,device,batch_size):
    msg=[{"role":"user","content":[{"type":"image"},{"type":"text","text":PROMPT}]}]
    prompt=proc.apply_chat_template(msg,tokenize=False,add_generation_prompt=True)
    out=[];shape=None
    for offset in range(0,len(y),batch_size):
        images=[[montage(t)] for t in y[offset:offset+batch_size].tolist()]
        x=proc(text=[prompt]*len(images),images=images,return_tensors="pt",padding=True)
        pv=x["pixel_values"].to(device)
        pm=x.get("pixel_attention_mask")
        z=model.model.get_image_features(pv,None if pm is None else pm.to(device))
        if not isinstance(z,torch.Tensor) or z.ndim!=3 or z.shape[0]%len(images):raise RuntimeError("unexpected visual feature contract")
        # Fixed-size, ordered summaries; no target values or text labels passed to encoder.
        z=z.reshape(len(images),-1,z.shape[-1]).float()
        if shape is None:shape=list(z.shape[1:])
        if list(z.shape[1:])!=shape:raise RuntimeError("inconsistent image-token shape")
        z=F.adaptive_avg_pool1d(z.transpose(1,2),16).transpose(1,2)
        z=F.adaptive_avg_pool1d(z,32).reshape(len(images),D).cpu()
        if not torch.isfinite(z).all():raise RuntimeError("nonfinite features")
        out.append(z)
    return torch.cat(out),shape
@torch.no_grad()
def predict(m,x):
    m.eval();return torch.cat([m(b).argmax(-1) for b in x.split(128)])
def train_head(data,seed,epochs,out,name):
    tx,ty=data["train"];vx,vy=data["valid"];qx,qy=data["test"]
    mean=tx.mean(dim=0);std=tx.std(dim=0).clamp_min(.03)
    tx=(tx-mean)/std;vx=(vx-mean)/std;qx=(qx-mean)/std
    torch.manual_seed(seed);m=Head();initial=digest_model(m);opt=torch.optim.AdamW(m.parameters(),lr=.002,weight_decay=.01)
    g=torch.Generator().manual_seed(seed+1);best=-1;hist=[];cp=out/(name+".safetensors")
    for e in range(epochs):
        m.train();losses=[]
        for ids in torch.randperm(len(tx),generator=g).split(64):
            opt.zero_grad(set_to_none=True);loss=F.cross_entropy(m(tx[ids]).reshape(-1,8),ty[ids].reshape(-1))
            if not torch.isfinite(loss):raise RuntimeError("nonfinite")
            loss.backward();opt.step();losses.append(float(loss.detach()))
        v=float((predict(m,vx)==vy).float().mean());hist.append({"epoch":e+1,"train_loss":float(np.mean(losses)),"valid_token_accuracy":v})
        if v>best:
            best=v;save_file({k:t.detach().contiguous() for k,t in m.state_dict().items()},str(cp))
    m.load_state_dict(load_file(str(cp)));p=predict(m,qx)
    restored=Head();restored.load_state_dict(load_file(str(cp)))
    prior=torch.stack([ty[:,i].mode().values for i in range(7)]).expand_as(qy)
    perm=predict(m,qx.roll(1,dims=0))
    save_file({"mean":mean.contiguous(),"std":std.contiguous()},str(out/(name+"-normalization.safetensors")))
    result={"learned":metrics(p,qy),"prior":metrics(prior,qy),"shuffled":metrics(perm,qy),
            "reload_exact":bool(torch.equal(p,predict(restored,qx))),"weights_changed":initial!=digest_model(m),
            "parameters":sum(t.numel() for t in m.parameters()),"history":hist,"checkpoint_sha256":sha(cp.read_bytes())}
    write_json(out/(name+"-predictions.json"),[{"pred":program(a),"target":program(b)} for a,b in zip(p.tolist(),qy.tolist())])
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--seed",type=int,default=173);p.add_argument("--train",type=int,default=512);p.add_argument("--valid",type=int,default=96)
    p.add_argument("--test",type=int,default=96);p.add_argument("--epochs",type=int,default=40);p.add_argument("--batch-size",type=int,default=4)
    p.add_argument("--device",choices=("cpu","cuda","mps"),default="cpu");a=p.parse_args()
    if not (1<=a.epochs<=100 and 1<=a.batch_size<=16 and 1<=a.train<=4096 and 1<=a.valid<=1024 and 1<=a.test<=1024):raise ValueError("budget")
    if a.device=="cuda" and not torch.cuda.is_available():raise RuntimeError("CUDA unavailable")
    if a.device=="mps" and not torch.backends.mps.is_available():raise RuntimeError("MPS unavailable")
    a.out.mkdir(parents=True,exist_ok=False);start=time.monotonic();torch.set_num_threads(2);torch.manual_seed(a.seed)
    device=torch.device(a.device);manifest,modeldir=verify_model(a.candidate)
    corpus,splits=split_data(a.seed,(a.train,a.valid,a.test))
    proc=AutoProcessor.from_pretrained(modeldir,local_files_only=True,trust_remote_code=False)
    m=AutoModelForImageTextToText.from_pretrained(modeldir,local_files_only=True,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32,attn_implementation="eager").to(device).eval()
    for t in m.parameters():t.requires_grad_(False)
    before=digest_model(m);features={};pixels={};shapes={}
    for split,(x,y) in corpus.items():
        z,shape=vision_features(m,proc,y,device,a.batch_size)
        features[split]=(z,y);pixels[split]=(x.reshape(len(x),D),y);shapes[split]=shape
        print(canonical({"split":split,"samples":len(y),"feature_shape":shape}),flush=True)
    frozen=before==digest_model(m);del m,proc;gc.collect()
    if a.device=="cuda":torch.cuda.empty_cache()
    arms={name:train_head(d,a.seed,a.epochs,a.out,name) for name,d in (("pretrained",features),("pixels",pixels))}
    f=arms["pretrained"]["learned"];controls=arms["pretrained"]
    gates={"base_frozen":frozen,"all_weights_changed":all(x["weights_changed"] for x in arms.values()),
           "all_reloads_exact":all(x["reload_exact"] for x in arms.values()),
           "valid_typed_outputs":f["valid_rate"]==1.0,
           "above_prior":f["voxel_iou"]>controls["prior"]["voxel_iou"]+.10,
           "image_conditioning":f["token_accuracy"]>controls["shuffled"]["token_accuracy"]+.10}
    report={"scope":"frozen VLM image features + trained typed numeric head; no free-text or human anatomy qualification",
            "model":manifest["content_manifest_sha256"],"seed":a.seed,"splits":splits,"shapes":shapes,"device":a.device,"epochs":a.epochs,
            "feature_summary":"16 spatial bins x 32 feature bins", "arms":arms,"gates":gates,"smoke_passed":all(gates.values()),
            "quality_passed":all(gates.values()) and f["voxel_iou"]>=.85 and f["voxel_iou"]>=arms["pixels"]["learned"]["voxel_iou"],
            "source_sha256":sha(Path(__file__).read_bytes()),"seconds":time.monotonic()-start}
    write_json(a.out/"report.json",report);write_json(a.out/"candidate-manifest.json",manifest)
    print(json.dumps({k:v for k,v in report.items() if k!="arms"},indent=2))
    print(json.dumps({name:{k:v for k,v in r.items() if k!="history"} for name,r in arms.items()},indent=2))
    # A scientifically negative probe is retained. Only infrastructure failures exit nonzero.
    if not all(gates[k] for k in ("base_frozen","all_weights_changed","all_reloads_exact","valid_typed_outputs")):raise SystemExit(2)
if __name__=="__main__":main()
