#!/usr/bin/env python3
"""Separate-process, same-device MLX optimizer and explicit RNG continuation."""
import argparse, ctypes, hashlib, importlib.metadata, json, os, platform, shutil, tempfile
from pathlib import Path
import numpy as np
import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten,tree_unflatten
import mlx_witness as w

def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def flatten(model,opt,key):
    mx.eval(model.parameters(),opt.state,key)
    d={"model."+k:v for k,v in tree_flatten(model.parameters())}
    d.update({"optimizer."+k:v for k,v in tree_flatten(opt.state)});d["rng.key"]=key
    return d
def tensor_digest(tensors):
    h=hashlib.sha256()
    for k,v in sorted(tensors.items()):
        arr=np.array(v);h.update(canonical([k,str(arr.dtype),list(arr.shape)]).encode()+b"\0"+arr.tobytes())
    return h.hexdigest()
def setup(a):
    if platform.system()!="Darwin" or platform.machine()!="arm64":raise RuntimeError("native Apple ARM64 required")
    if a.device=="gpu" and not mx.metal.is_available():raise RuntimeError("Metal unavailable; no fallback")
    mx.set_default_device(mx.gpu if a.device=="gpu" else mx.cpu);mx.random.seed(a.seed)
    mask=np.zeros((7,8),dtype=bool)
    for i,d in enumerate(w.DOMAIN):mask[i,list(d)]=True
    w.MASK=mx.array(mask)
    manifest,data=w.rows(a.data)
    ident={"schema":"mlx-exact-resume/v1","device":a.device,"seed":a.seed,"architecture":platform.machine(),
           "platform":platform.platform(),"python":platform.python_version(),"versions":{k:importlib.metadata.version(k) for k in ("mlx","numpy","Pillow")},
           "source_sha256":sha(Path(__file__).read_bytes()),"witness_sha256":sha(Path(w.__file__).read_bytes()),
           "dataset_manifest_sha256":sha((a.data/"manifest.json").read_bytes()),
           "optimizer":"AdamW","lr":.002,"weight_decay":.01,"batch":64,"noise_amplitude":.02}
    m=w.Model();o=optim.AdamW(learning_rate=.002,weight_decay=.01);o.init(m.trainable_parameters())
    key=mx.random.key(a.seed+9);rng=np.random.default_rng(a.seed+1)
    return ident,data,m,o,key,rng
def publish(stage,out):
    fn=ctypes.CDLL(None,use_errno=True).renamex_np
    fn.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint];fn.restype=ctypes.c_int
    if fn(os.fsencode(stage),os.fsencode(out),4)!=0:
        e=ctypes.get_errno();raise OSError(e,os.strerror(e),str(out))
def save(out,ident,m,o,key,rng,history):
    if os.path.lexists(out):raise FileExistsError(out)
    out.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".mlx-checkpoint-",dir=out.parent))
    try:
        tensors=flatten(m,o,key);f=stage/"state.safetensors";mx.save_safetensors(str(f),tensors)
        meta={"identity":ident,"step":len(history),"sampler_state":rng.bit_generator.state,"history":history,
              "tensor_digest":tensor_digest(tensors),"file_sha256":sha(f.read_bytes()),"file_size":f.stat().st_size}
        write(stage/"manifest.json",meta);publish(stage,out)
    finally:
        if stage.exists():shutil.rmtree(stage)
def load(root,ident,template):
    if root.is_symlink() or set(x.name for x in root.iterdir())!={"state.safetensors","manifest.json"}:raise ValueError("checkpoint file set")
    f=root/"state.safetensors";mp=root/"manifest.json"
    if any(p.is_symlink() or not p.is_file() for p in (f,mp)):raise ValueError("checkpoint file type")
    if f.stat().st_size>64*1024*1024 or mp.stat().st_size>1024*1024:raise ValueError("checkpoint cap")
    meta=json.loads(mp.read_text())
    if meta["identity"]!=ident:raise ValueError("checkpoint identity")
    if f.stat().st_size!=meta["file_size"] or sha(f.read_bytes())!=meta["file_sha256"]:raise ValueError("checkpoint bytes")
    t=mx.load(str(f))
    if set(t)!=set(template):raise ValueError("checkpoint tensor names")
    for k,v in t.items():
        if v.shape!=template[k].shape or v.dtype!=template[k].dtype or not np.isfinite(np.array(v)).all():raise ValueError("checkpoint tensor type")
    if tensor_digest(t)!=meta["tensor_digest"]:raise ValueError("checkpoint tensor digest")
    if len(meta["history"])!=meta["step"] or int(t["optimizer.step"].item())!=meta["step"] or not 1<=meta["step"]<=1000:raise ValueError("checkpoint step")
    if not all(np.isfinite(v) for v in meta["history"]):raise ValueError("history")
    return meta,t
def tree(t,prefix):
    return tree_unflatten({k[len(prefix):]:v for k,v in t.items() if k.startswith(prefix)})
def train(a):
    if os.path.lexists(a.out):raise FileExistsError(a.out)
    ident,data,m,o,key,rng=setup(a);hist=[];step=0
    if a.resume:
        meta,t=load(a.resume,ident,flatten(m,o,key));m.update(tree(t,"model."));o.state=tree(t,"optimizer.")
        key=t["rng.key"];rng.bit_generator.state=meta["sampler_state"];hist=meta["history"];step=meta["step"]
    if not 0<=step<a.steps<=1000:raise ValueError("step cap")
    tx,ty=data["train"];grad=nn.value_and_grad(m,w.loss);m.train()
    for i in range(step,a.steps):
        ix=rng.permutation(len(tx))[:64];x=mx.array(tx[ix]);y=mx.array(ty[ix])
        keys=mx.random.split(key);key=keys[0]
        noise=mx.random.uniform(low=-.02,high=.02,shape=x.shape,key=keys[1])
        v,g=grad(m,x+noise,y);o.update(m,g);mx.eval(m.parameters(),o.state,key,v)
        loss=float(v.item())
        if not np.isfinite(loss):raise RuntimeError("nonfinite")
        hist.append(loss)
    save(a.out,ident,m,o,key,rng,hist);print(canonical({"device":a.device,"step":len(hist),"tensor_digest":tensor_digest(flatten(m,o,key))}),flush=True)
def compare(a):
    ident,data,m,o,key,rng=setup(a);template=flatten(m,o,key)
    ma,ta=load(a.first,ident,template);mb,tb=load(a.second,ident,template)
    def subset(prefix,t):return {k:v for k,v in t.items() if k.startswith(prefix)}
    gates={k:tensor_digest(subset(prefix,ta))==tensor_digest(subset(prefix,tb)) for k,prefix in (("model_equal","model."),("optimizer_equal","optimizer."),("explicit_prng_key_equal","rng."))}
    gates.update({"sampler_state_equal":ma["sampler_state"]==mb["sampler_state"],"loss_history_equal":ma["history"]==mb["history"],"step_equal":ma["step"]==mb["step"]==120,
                  "all_tensors_equal":ma["tensor_digest"]==mb["tensor_digest"]})
    x,y=data["test"];m.update(tree(ta,"model."));pa=w.predict(m,x);m.update(tree(tb,"model."));pb=w.predict(m,x)
    gates["heldout_inference_equal"]=bool(np.array_equal(pa,pb))
    maxdiff={prefix:max(float(np.max(np.abs(np.array(ta[k],dtype=np.float64)-np.array(tb[k],dtype=np.float64)))) for k in ta if k.startswith(prefix)) for prefix in ("model.","optimizer.")}
    report={"scope":"same-host/backend MLX primitive training continuation, explicit PRNG key and NumPy sampler state; not cross-device or pretrained VLM",
            "device":a.device,"metal_available":bool(mx.metal.is_available()),"identity":ident,"gates":gates,"passed":all(gates.values()),
            "full_tensor_digest":ma["tensor_digest"],"resumed_tensor_digest":mb["tensor_digest"],"max_abs_differences":maxdiff,
            "heldout_metrics":w.metrics(pa,y)}
    write(a.out,report);print(json.dumps(report,indent=2),flush=True)
    if not report["passed"]:raise SystemExit(2)
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="action",required=True)
    for name in ("train","compare"):
        q=sub.add_parser(name);q.add_argument("--data",type=Path,required=True);q.add_argument("--device",choices=("cpu","gpu"),required=True);q.add_argument("--seed",type=int,default=173);q.add_argument("--out",type=Path,required=True)
        if name=="train":q.add_argument("--steps",type=int,required=True);q.add_argument("--resume",type=Path)
        else:q.add_argument("--first",type=Path,required=True);q.add_argument("--second",type=Path,required=True)
    a=p.parse_args();(train if a.action=="train" else compare)(a)
if __name__=="__main__":main()
