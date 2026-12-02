#!/usr/bin/env python3
"""CPU exact-step continuation witness. Load only self-produced, verified checkpoints.
No assertion of cross-device, CUDA, MLX or pretrained optimizer compatibility.
"""
import argparse, hashlib, json, os, platform, random, shutil, tempfile
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from train import Decoder, split_data, predict, metrics, canonical, sha, write_json

def identity(seed,manifest):
    return {"schema":"exact-step-cpu/v1","seed":seed,"dataset":manifest,
            "torch":str(torch.__version__),"numpy":np.__version__,"python":platform.python_version(),
            "architecture":platform.machine(),"threads":2,"device":"cpu","batch":64,"lr":.002,"weight_decay":.01,
            "source":sha(Path(__file__).read_bytes()),"decoder_source":sha(Path(__file__).with_name("train.py").read_bytes())}
def digest_tree(obj):
    h=hashlib.sha256()
    def visit(x):
        if torch.is_tensor(x):
            h.update(b"tensor\0"+str(x.dtype).encode()+b"\0"+canonical(list(x.shape)).encode()+b"\0")
            h.update(x.detach().cpu().contiguous().reshape(-1).view(torch.uint8).numpy().tobytes())
        elif isinstance(x,dict):
            h.update(b"dict\0")
            for k,v in sorted(x.items(),key=lambda kv:str(kv[0])):
                h.update(canonical(k).encode()+b"\0");visit(v)
            h.update(b"enddict\0")
        elif isinstance(x,(tuple,list)):
            h.update(b"tuple\0" if isinstance(x,tuple) else b"list\0")
            for v in x:visit(v)
            h.update(b"endseq\0")
        else:h.update(canonical(x).encode()+b"\0")
    visit(obj);return h.hexdigest()
def save(out,state,ident):
    if out.exists():raise FileExistsError(out)
    out.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".resume-",dir=out.parent))
    try:
        f=stage/"state.pt";torch.save(state,f)
        with f.open("rb") as s:os.fsync(s.fileno())
        manifest={"identity":ident,"step":state["step"],"state_sha256":sha(f.read_bytes()),"state_size":f.stat().st_size,
                  "semantic_sha256":digest_tree(state)}
        write_json(stage/"manifest.json",manifest)
        with (stage/"manifest.json").open("rb") as s:os.fsync(s.fileno())
        # New directory only; the witness deliberately never overwrites a checkpoint.
        if out.exists():raise FileExistsError(out)
        os.rename(stage,out)
    finally:
        if stage.exists():shutil.rmtree(stage)
def load(root,ident):
    if root.is_symlink() or set(x.name for x in root.iterdir())!={"state.pt","manifest.json"}:raise ValueError("checkpoint file set")
    f=root/"state.pt";mp=root/"manifest.json"
    if f.is_symlink() or mp.is_symlink() or not f.is_file() or not mp.is_file():raise ValueError("checkpoint type")
    if f.stat().st_size>64*1024*1024 or mp.stat().st_size>65536:raise ValueError("checkpoint cap")
    meta=json.loads(mp.read_text())
    if meta["identity"]!=ident:raise ValueError("checkpoint identity mismatch")
    if f.stat().st_size!=meta["state_size"] or sha(f.read_bytes())!=meta["state_sha256"]:raise ValueError("checkpoint bytes mismatch")
    state=torch.load(f,map_location="cpu",weights_only=True)
    if state["step"]!=meta["step"] or digest_tree(state)!=meta["semantic_sha256"]:raise ValueError("checkpoint semantic mismatch")
    return state
def train(args):
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True);torch.manual_seed(args.seed)
    data,manifest=split_data(args.seed,(1024,128,128));ident=identity(args.seed,manifest)
    m=Decoder();o=torch.optim.AdamW(m.parameters(),lr=.002,weight_decay=.01)
    g=torch.Generator().manual_seed(args.seed+1);step=0;history=[]
    if args.resume is not None:
        state=load(args.resume,ident);m.load_state_dict(state["model"]);o.load_state_dict(state["optimizer"])
        g.set_state(state["sampler_rng"]);torch.set_rng_state(state["torch_rng"]);step=state["step"];history=state["history"]
    if not 0<=step<args.steps<=1000:raise ValueError("invalid step interval")
    x,y=data["train"]
    for i in range(step,args.steps):
        m.train();ix=torch.randperm(len(x),generator=g)[:64]
        o.zero_grad(set_to_none=True);loss=F.cross_entropy(m(x[ix],y[ix]).reshape(-1,8),y[ix].reshape(-1))
        if not torch.isfinite(loss):raise RuntimeError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.0);o.step()
        history.append(float(loss.detach()))
    state={"step":args.steps,"model":m.state_dict(),"optimizer":o.state_dict(),"sampler_rng":g.get_state(),
           "torch_rng":torch.get_rng_state(),"history":history}
    save(args.out,state,ident)
    print(canonical({"step":args.steps,"semantic_sha256":digest_tree(state),"last_loss":history[-1]}),flush=True)
def compare(args):
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    data,manifest=split_data(args.seed,(1024,128,128));ident=identity(args.seed,manifest)
    a=load(args.first,ident);b=load(args.second,ident)
    results={k:digest_tree(a[k])==digest_tree(b[k]) for k in ("model","optimizer","sampler_rng","torch_rng","history","step")}
    m=Decoder();m.load_state_dict(a["model"]);pred=predict(m,data["test"][0],torch.device("cpu"))
    m.load_state_dict(b["model"]);results["inference_equal"]=bool(torch.equal(pred,predict(m,data["test"][0],torch.device("cpu"))))
    results["entire_semantic_state"]=digest_tree(a)==digest_tree(b)
    report={"scope":"separate-process CPU resume; same environment, dataset and source only","results":results,
            "full_state_sha256":digest_tree(a),"resumed_state_sha256":digest_tree(b),"steps":a["step"],"metrics":metrics(pred,data["test"][1]),
            "passed":all(results.values())}
    write_json(args.out,report);print(json.dumps(report,indent=2))
    if not report["passed"]:raise SystemExit(2)
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="action",required=True)
    t=sub.add_parser("train");t.add_argument("--out",type=Path,required=True);t.add_argument("--resume",type=Path);t.add_argument("--steps",type=int,required=True);t.add_argument("--seed",type=int,default=173)
    c=sub.add_parser("compare");c.add_argument("--first",type=Path,required=True);c.add_argument("--second",type=Path,required=True);c.add_argument("--out",type=Path,required=True);c.add_argument("--seed",type=int,default=173)
    a=p.parse_args();(train if a.action=="train" else compare)(a)
if __name__=="__main__":main()
