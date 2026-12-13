#!/usr/bin/env python3
"""Original synthetic visual-to-program training witness. No external data or models."""
import argparse, hashlib, itertools, json, os, platform, random, time
from pathlib import Path
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
import numpy as np
from PIL import Image, ImageDraw
import torch
from torch import nn
from torch.nn import functional as F

SCHEMA = "primitive-program/v1"
FIELDS = ["kind","x","y","z","width","depth","height"]
DOMAIN = [range(2)] + [range(1,6)]*3 + [range(4,8)]*3
N = 16
PROMPT = ("Two silhouettes: left front (x,z), right top (x,y). Grid 16x16, origin top-left, "
          "coordinates are integer grid cells. Infer one box or elliptic-cylinder. "
          "Return only JSON with schema primitive-program/v1, op, origin [x,y,z], size [width,depth,height].")
def canonical(x): return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def sha(b): return hashlib.sha256(b).hexdigest()
def write_json(p,x): p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def program(t):
    if len(t)!=7 or any(type(v) is not int or v not in d for v,d in zip(t,DOMAIN)):
        raise ValueError("out-of-domain token")
    return {"schema":SCHEMA,"op":("box","elliptic-cylinder")[t[0]],"origin":list(t[1:4]),"size":list(t[4:7])}
def parse(p):
    if type(p) is not dict or set(p)!={"schema","op","origin","size"} or p["schema"]!=SCHEMA:
        raise ValueError("schema")
    if p["op"] not in ("box","elliptic-cylinder") or any(type(p[k]) is not list or len(p[k])!=3 for k in ("origin","size")):
        raise ValueError("shape")
    t=[int(p["op"]=="elliptic-cylinder")]+p["origin"]+p["size"]
    program(t)
    return t
def compile_voxels(p):
    k,x,y,z,w,d,h=parse(p)
    zz,yy,xx=np.ogrid[:N,:N,:N]
    inside=(xx>=x)&(xx<x+w)&(yy>=y)&(yy<y+d)&(zz>=z)&(zz<z+h)
    if k:
        inside &= ((xx+0.5-x-w/2)/(w/2))**2+((yy+0.5-y-d/2)/(d/2))**2<=1
    return inside
def render(t):
    v=compile_voxels(program(list(t)))
    return np.stack((v.any(axis=1),v.any(axis=0))).astype(np.float32)
def oracle(im):
    front,top=im
    z,x=np.nonzero(front); y,xt=np.nonzero(top)
    if len(x)==0 or len(y)==0 or x.min()!=xt.min() or x.max()!=xt.max(): raise ValueError("empty/inconsistent")
    w=int(x.max()-x.min()+1); d=int(y.max()-y.min()+1); h=int(z.max()-z.min()+1)
    return [int(top.sum()!=w*d),int(x.min()),int(y.min()),int(z.min()),w,d,h]
def split_data(seed,counts):
    pool=list(itertools.product(*DOMAIN))
    random.Random(seed).shuffle(pool)
    if sum(counts)>len(pool) or min(counts)<1: raise ValueError("invalid split size")
    result={}; cursor=0; seen=set(); manifest={}
    for name,n in zip(("train","valid","test"),counts):
        rows=pool[cursor:cursor+n]; cursor+=n
        imgs=np.stack([render(t) for t in rows])
        hashes=[sha(im.astype(np.uint8).tobytes()) for im in imgs]
        if len(set(hashes))!=n or seen.intersection(hashes): raise ValueError("image leakage")
        seen.update(hashes)
        if any(oracle(im)!=list(t) for im,t in zip(imgs,rows)): raise ValueError("ambiguous ground truth")
        result[name]=(torch.from_numpy(imgs),torch.tensor(rows,dtype=torch.long))
        manifest[name]={"count":n,"program_sha256":sha(canonical(rows).encode()),"image_sha256":sha(canonical(hashes).encode())}
    return result,manifest
class Decoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder=nn.Sequential(nn.Flatten(),nn.Linear(2*N*N,192),nn.GELU(),nn.Linear(192,128),nn.GELU())
        self.head=nn.Sequential(nn.Linear(128+7*8+7,192),nn.GELU(),nn.Linear(192,8))
        mask=torch.zeros(7,8,dtype=torch.bool)
        for i,d in enumerate(DOMAIN): mask[i,list(d)]=True
        self.register_buffer("allowed",mask)
        self.register_buffer("causal",torch.tril(torch.ones(7,7),diagonal=-1))
        self.register_buffer("positions",torch.eye(7))
    def forward(self,im,tokens):
        b=len(im)
        c=self.encoder(im)[:,None,:].expand(-1,7,-1)
        prefix=(F.one_hot(tokens,8).float()[:,None,:,:]*self.causal[None,:,:,None]).reshape(b,7,56)
        pos=self.positions[None,:,:].expand(b,-1,-1)
        return self.head(torch.cat((c,prefix,pos),dim=-1)).masked_fill(~self.allowed,-10000)
    @torch.no_grad()
    def decode(self,im):
        t=torch.zeros(len(im),7,dtype=torch.long,device=im.device)
        for i in range(7): t[:,i]=self(im,t)[:,i].argmax(dim=-1)
        return t
def predict(model,x,device):
    model.eval()
    return torch.cat([model.decode(b.to(device)).cpu() for b in x.split(128)])
def weight_hash(model):
    h=hashlib.sha256()
    for k,t in sorted(model.state_dict().items()):
        h.update(k.encode()); h.update(t.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()
def metrics(pred,truth):
    p=pred.tolist(); t=truth.tolist()
    valid=0; vi=[]; ri=[]
    for a,b in zip(p,t):
        try:
            av=compile_voxels(program(a)); bv=compile_voxels(program(b)); valid+=1
            vi.append(float((av&bv).sum()/(av|bv).sum()))
            ar=render(a).astype(bool); br=render(b).astype(bool)
            ri.append(float((ar&br).sum()/(ar|br).sum()))
        except ValueError: vi.append(0.0);ri.append(0.0)
    return {"valid_rate":valid/len(p),"exact_rate":float((pred==truth).all(dim=1).float().mean()),
            "token_accuracy":float((pred==truth).float().mean()),
            "voxel_iou":float(np.mean(vi)),"render_iou":float(np.mean(ri))}
def montage(t):
    a=render(t).astype(np.uint8)*255
    v=Image.new("L",(N*2+2,N),0); v.paste(Image.fromarray(a[0]),(0,0));v.paste(Image.fromarray(a[1]),(N+2,0))
    return v.resize((272,128),Image.Resampling.NEAREST).convert("RGB")
def gallery(out,pred,truth):
    canvas=Image.new("RGB",(640,8*156+32),"white"); d=ImageDraw.Draw(canvas)
    d.text((12,8),"GROUND TRUTH: FRONT | TOP",fill="black");d.text((332,8),"PREDICTION: FRONT | TOP",fill="black")
    for i,(p,t) in enumerate(zip(pred.tolist()[:8],truth.tolist()[:8])):
        y=32+i*156; canvas.paste(montage(t),(12,y));canvas.paste(montage(p),(332,y))
        d.text((12,y+130),str(t),fill="black");d.text((332,y+130),str(p),fill="black")
    canvas.save(out/"review.png")
def export_dataset(out,data,manifest):
    out.mkdir(parents=True,exist_ok=False);(out/"images").mkdir()
    for split,(x,ys) in data.items():
        with (out/(split+".jsonl")).open("w") as f:
            for t in ys.tolist():
                target=program(t); ident=sha(canonical(target).encode()); rel="images/"+ident+".png"
                montage(t).save(out/rel)
                record={"id":ident,"image":rel,"image_sha256":sha((out/rel).read_bytes()),
                        "prompt":PROMPT,"target":target}
                f.write(canonical(record)+"\n")
    write_json(out/"manifest.json",{"schema":SCHEMA,"splits":manifest,"origin":"original synthetic primitive grid",
                                  "files":{s+".jsonl":sha((out/(s+".jsonl")).read_bytes()) for s in data}})
def train(args,data,manifest):
    start=time.monotonic(); out=args.out;out.mkdir(parents=True,exist_ok=False)
    device=torch.device(args.device)
    if device.type=="cuda" and not torch.cuda.is_available(): raise RuntimeError("CUDA unavailable; no fallback")
    if device.type=="mps" and not torch.backends.mps.is_available(): raise RuntimeError("MPS unavailable; no fallback")
    torch.manual_seed(args.seed); torch.set_num_threads(2)
    if device.type!="mps": torch.use_deterministic_algorithms(True)
    model=Decoder().to(device); initial=weight_hash(model)
    tx,ty=data["train"]; vx,vy=data["valid"]; qx,qy=data["test"]
    opt=torch.optim.AdamW(model.parameters(),lr=0.002,weight_decay=0.01)
    gen=torch.Generator().manual_seed(args.seed+1); history=[]; best=-1
    cp=out/"weights.pt"
    for epoch in range(args.epochs):
        model.train(); losses=[]
        for ix in torch.randperm(len(tx),generator=gen).split(128):
            im,t=tx[ix].to(device),ty[ix].to(device);opt.zero_grad(set_to_none=True)
            loss=F.cross_entropy(model(im,t).reshape(-1,8),t.reshape(-1))
            if not torch.isfinite(loss): raise RuntimeError("nonfinite loss")
            loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1.0);opt.step()
            losses.append(float(loss.detach().cpu()))
        vp=predict(model,vx,device); score=float((vp==vy).float().mean())
        history.append({"epoch":epoch+1,"train_loss":float(np.mean(losses)),"valid_token_accuracy":score})
        if score>best:
            best=score;torch.save(model.state_dict(),cp)
        print(canonical(history[-1]),flush=True)
    model.load_state_dict(torch.load(cp,map_location=device,weights_only=True));final=weight_hash(model)
    pred=predict(model,qx,device)
    reloaded=Decoder().to(device);reloaded.load_state_dict(torch.load(cp,map_location=device,weights_only=True))
    same=torch.equal(pred,predict(reloaded,qx,device))
    prior=torch.stack([ty[:,i].mode().values for i in range(7)]).expand_as(qy)
    perm=predict(model,qx.roll(1,dims=0),device)
    oracle_pred=torch.tensor([oracle(i.numpy()) for i in qx],dtype=torch.long)
    result={"learned":metrics(pred,qy),"prior":metrics(prior,qy),"permuted_images":metrics(perm,qy),
            "analytic_oracle":metrics(oracle_pred,qy)}
    m=result["learned"]; p=result["prior"]; shuffled=result["permuted_images"]
    gates={"weights_changed":initial!=final,"loss_decreased":history[-1]["train_loss"]<history[0]["train_loss"],
           "checkpoint_replay":same,"valid":m["valid_rate"]==1.0,"oracle_exact":result["analytic_oracle"]["exact_rate"]==1.0,
           "above_prior_iou":m["voxel_iou"]>p["voxel_iou"]+0.15,"image_conditioning":m["token_accuracy"]>shuffled["token_accuracy"]+0.15,
           "token_accuracy":m["token_accuracy"]>=0.70}
    report={"scope":"synthetic single primitive; not native engine, human reconstruction or VLM fine-tuning",
            "seed":args.seed,"epochs":args.epochs,"splits":manifest,"parameters":sum(x.numel() for x in model.parameters()),
            "initial_weight_sha256":initial,"final_weight_sha256":final,"checkpoint_sha256":sha(cp.read_bytes()),
            "source_sha256":sha(Path(__file__).read_bytes()),"device":str(device),"torch":torch.__version__,"python":platform.python_version(),
            "wall_seconds":time.monotonic()-start,"history":history,"metrics":result,"gates":gates,"passed":all(gates.values())}
    if device.type=="cuda": report["cuda_peak_allocated_bytes"]=torch.cuda.max_memory_allocated()
    write_json(out/"report.json",report)
    with (out/"predictions.jsonl").open("w") as f:
        for a,b in zip(pred.tolist(),qy.tolist()):f.write(canonical({"pred":program(a),"target":program(b)})+"\n")
    gallery(out,pred,qy)
    print(json.dumps({"metrics":result,"gates":gates,"passed":report["passed"]},indent=2))
    if not report["passed"]: raise SystemExit(2)
def self_test():
    for bad in [{"schema":SCHEMA,"op":"box","origin":[True,1,1],"size":[4,4,4]},
                {"schema":SCHEMA,"op":"exec","origin":[1,1,1],"size":[4,4,4]},
                {"schema":SCHEMA,"op":"box","origin":[1,1,1],"size":[0,4,4]}]:
        try: compile_voxels(bad)
        except ValueError: pass
        else: raise AssertionError("invalid accepted")
    model=Decoder().eval(); x=torch.rand(2,2,N,N);a=torch.zeros(2,7,dtype=torch.long);b=a.clone();b[:,3:]=7
    if not torch.equal(model(x,a)[:,:4],model(x,b)[:,:4]):raise AssertionError("future token leakage")
def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["train","export"])
    p.add_argument("--out",type=Path,required=True);p.add_argument("--seed",type=int,default=37)
    p.add_argument("--train",type=int,default=4096);p.add_argument("--valid",type=int,default=512);p.add_argument("--test",type=int,default=512)
    p.add_argument("--epochs",type=int,default=24);p.add_argument("--device",choices=["cpu","cuda","mps"],default="cpu")
    args=p.parse_args()
    if not 1<=args.epochs<=100:raise ValueError("epoch budget")
    self_test();data,manifest=split_data(args.seed,(args.train,args.valid,args.test))
    if args.mode=="export":export_dataset(args.out,data,manifest)
    else:train(args,data,manifest)
if __name__=="__main__":main()
