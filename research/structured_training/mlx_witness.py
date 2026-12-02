#!/usr/bin/env python3
"""Apple MLX training witness using the same portable corpus as the Torch lane.
Explicit CPU or Metal device; no silent fallback and no upstream model download.
"""
import argparse, hashlib, json, math, platform, time
from pathlib import Path
import numpy as np
from PIL import Image
import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten

DOMAIN=[range(2)]+[range(1,6)]*3+[range(4,8)]*3
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def sha(x):return hashlib.sha256(x).hexdigest()
def decode_program(p):
    if type(p) is not dict or set(p)!={"schema","op","origin","size"} or p["schema"]!="primitive-program/v1" or p["op"] not in ("box","elliptic-cylinder"):raise ValueError("schema")
    v=[int(p["op"]=="elliptic-cylinder")]+p["origin"]+p["size"]
    if len(v)!=7 or any(type(x) is not int or x not in d for x,d in zip(v,DOMAIN)):raise ValueError("domain")
    return v
def vox(t):
    k,x,y,z,w,d,h=t
    zz,yy,xx=np.ogrid[:16,:16,:16]
    inside=(xx>=x)&(xx<x+w)&(yy>=y)&(yy<y+d)&(zz>=z)&(zz<z+h)
    if k:inside&=((xx+.5-x-w/2)/(w/2))**2+((yy+.5-y-d/2)/(d/2))**2<=1
    return inside
def rows(root):
    m=json.loads((root/"manifest.json").read_text());ids=set();images=set();data={}
    for split in ("train","valid","test"):
        path=root/(split+".jsonl")
        if sha(path.read_bytes())!=m["files"][path.name]:raise ValueError("manifest hash")
        x=[];y=[]
        for line in path.read_text().splitlines():
            r=json.loads(line);v=decode_program(r["target"]);ident=sha(canonical(r["target"]).encode())
            if r["id"]!=ident or ident in ids or r["image"]!="images/"+ident+".png":raise ValueError("identity/split")
            file=root/r["image"];h=sha(file.read_bytes())
            if file.is_symlink() or h!=r["image_sha256"] or h in images:raise ValueError("image integrity/leakage")
            ids.add(ident);images.add(h)
            with Image.open(file) as im:
                if im.size!=(272,128):raise ValueError("image size")
                a=np.asarray(im.convert("L").resize((34,16),Image.Resampling.NEAREST))
            im=np.stack([a[:,:16],a[:,18:]])>127
            expected=vox(v)
            if not np.array_equal(im,np.stack([expected.any(axis=1),expected.any(axis=0)])):raise ValueError("render mismatch")
            x.append(im.astype(np.float32).reshape(-1));y.append(v)
        if not x:raise ValueError("empty split")
        data[split]=(np.stack(x),np.asarray(y,dtype=np.int32))
    return m,data
class Model(nn.Module):
    def __init__(self):
        super().__init__();self.net=nn.Sequential(nn.Linear(512,192),nn.GELU(),nn.Linear(192,128),nn.GELU(),nn.Linear(128,56))
    def __call__(self,x):
        logits=self.net(x).reshape(-1,7,8)
        return mx.where(MASK,logits,-10000)
def loss(m,x,y):return nn.losses.cross_entropy(m(x),y,reduction="mean")
def paramhash(m):
    mx.eval(m.parameters())
    return sha(b"".join(k.encode()+np.array(v).tobytes() for k,v in sorted(tree_flatten(m.parameters()))))
def predict(m,x):
    m.eval();out=[]
    for i in range(0,len(x),128):
        p=mx.argmax(m(mx.array(x[i:i+128])),axis=-1);mx.eval(p);out.append(np.array(p))
    return np.concatenate(out)
def metrics(p,t):
    iou=[]
    for a,b in zip(p,t):
        av=vox(a);bv=vox(b);iou.append(float((av&bv).sum()/(av|bv).sum()))
    return {"token_accuracy":float((p==t).mean()),"exact_rate":float((p==t).all(axis=1).mean()),
            "valid_rate":float(np.mean([all(int(z) in d for z,d in zip(v,DOMAIN)) for v in p])),
            "voxel_iou":float(np.mean(iou))}
def main():
    global MASK
    p=argparse.ArgumentParser();p.add_argument("--data",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--device",choices=("cpu","gpu"),required=True);p.add_argument("--seed",type=int,default=37)
    p.add_argument("--epochs",type=int,default=24);a=p.parse_args()
    if not 1<=a.epochs<=100:raise ValueError("epoch budget")
    metal=bool(mx.metal.is_available())
    if a.device=="gpu" and not metal:raise RuntimeError("Metal unavailable; no fallback")
    mx.set_default_device(mx.gpu if a.device=="gpu" else mx.cpu);mx.random.seed(a.seed)
    mask=np.zeros((7,8),dtype=bool)
    for i,d in enumerate(DOMAIN):mask[i,list(d)]=True
    MASK=mx.array(mask)
    a.out.mkdir(parents=True,exist_ok=False);start=time.monotonic();manifest,data=rows(a.data)
    model=Model();initial=paramhash(model);optimizer=optim.AdamW(learning_rate=.002,weight_decay=.01)
    grad=nn.value_and_grad(model,loss);rng=np.random.default_rng(a.seed+1);tx,ty=data["train"];vx,vy=data["valid"];qx,qy=data["test"]
    hist=[];best=-1;weights=a.out/"weights.safetensors"
    for epoch in range(a.epochs):
        model.train();ls=[];order=rng.permutation(len(tx))
        for i in range(0,len(tx),128):
            ids=order[i:i+128];v,g=grad(model,mx.array(tx[ids]),mx.array(ty[ids]));optimizer.update(model,g);mx.eval(model.parameters(),optimizer.state,v)
            f=float(v.item())
            if not math.isfinite(f):raise RuntimeError("nonfinite")
            ls.append(f)
        score=float((predict(model,vx)==vy).mean());entry={"epoch":epoch+1,"train_loss":float(np.mean(ls)),"valid_token_accuracy":score}
        hist.append(entry);print(canonical(entry),flush=True)
        if score>best:best=score;model.save_weights(str(weights))
    model.load_weights(str(weights));pred=predict(model,qx);final=paramhash(model)
    reload=Model();reload.load_weights(str(weights));replay=predict(reload,qx)
    prior=np.broadcast_to([np.bincount(ty[:,i]).argmax() for i in range(7)],qy.shape)
    m={"learned":metrics(pred,qy),"prior":metrics(prior,qy),"permuted_images":metrics(predict(model,np.roll(qx,1,axis=0)),qy)}
    gates={"weights_changed":initial!=final,"loss_decreased":hist[-1]["train_loss"]<hist[0]["train_loss"],
           "checkpoint_replay":bool(np.array_equal(pred,replay)),"valid":m["learned"]["valid_rate"]==1,
           "above_prior_iou":m["learned"]["voxel_iou"]>m["prior"]["voxel_iou"]+.15,
           "image_conditioning":m["learned"]["token_accuracy"]>m["permuted_images"]["token_accuracy"]+.15,
           "token_accuracy":m["learned"]["token_accuracy"]>=.65}
    report={"scope":"native MLX synthetic primitive training; not pretrained VLM or GPU qualification unless actual gpu selected","device":a.device,"metal_available":metal,
            "architecture":platform.machine(),"python":platform.python_version(),"platform":platform.platform(),"seed":a.seed,"parameters":sum(v.size for _,v in tree_flatten(model.parameters())),
            "dataset_manifest_sha256":sha((a.data/"manifest.json").read_bytes()),"source_sha256":sha(Path(__file__).read_bytes()),"checkpoint_sha256":sha(weights.read_bytes()),
            "initial_weight_sha256":initial,"final_weight_sha256":final,"history":hist,"metrics":m,"gates":gates,"passed":all(gates.values()),"seconds":time.monotonic()-start}
    (a.out/"report.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(json.dumps(report,indent=2))
    if not report["passed"]:raise SystemExit(2)
if __name__=="__main__":main()
