#!/usr/bin/env python3
"""Local launcher and MLX dataset translation, without automatic downloads."""
import argparse, hashlib, json, os, platform, shutil, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def canonical(x): return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def validate_target(t):
    if set(t)!={"schema","op","origin","size"} or t["schema"]!="primitive-program/v1" or t["op"] not in ("box","elliptic-cylinder"): raise ValueError("schema")
    for k,lo,hi in (("origin",1,5),("size",4,7)):
        if type(t[k])!=list or len(t[k])!=3 or any(type(v)!=int or not lo<=v<=hi for v in t[k]): raise ValueError("domain")
def publish_new_directory(stage,out):
    """Atomic no-replace rename on supported local filesystems. Fail closed."""
    import ctypes
    if os.name=="nt":
        # Windows rename rejects an existing destination, including empty directories.
        os.rename(stage,out)
        return
    lib=ctypes.CDLL(None,use_errno=True)
    src,dst=os.fsencode(stage),os.fsencode(out)
    if sys.platform=="linux":
        fn=getattr(lib,"renameat2",None)
        if fn is None: raise RuntimeError("atomic no-replace rename unavailable")
        fn.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
        fn.restype=ctypes.c_int
        rc=fn(-100,src,-100,dst,1)
    elif sys.platform=="darwin":
        fn=getattr(lib,"renamex_np",None)
        if fn is None: raise RuntimeError("atomic no-replace rename unavailable")
        fn.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint]
        fn.restype=ctypes.c_int
        rc=fn(src,dst,4)
    else:
        raise RuntimeError("unsupported atomic directory publication platform")
    if rc!=0:
        err=ctypes.get_errno()
        raise OSError(err,os.strerror(err),str(out))

def read_regular(path):
    if path.is_symlink() or not path.is_file(): raise ValueError("nonregular dataset file")
    return path.read_bytes()

def export_mlx(data,out):
    """Stage privately; never publish an incomplete or overwritten dataset."""
    import tempfile
    data=data.resolve(strict=True)
    if not data.is_dir(): raise ValueError("dataset root")
    out=out.absolute()
    out.parent.mkdir(parents=True,exist_ok=True)
    out=out.parent.resolve()/out.name
    if os.path.lexists(out): raise FileExistsError(out)
    if data==out or data in out.parents: raise ValueError("destination inside source")
    if (data/"images").is_symlink() or not (data/"images").is_dir(): raise ValueError("image directory")
    raw=read_regular(data/"manifest.json");m=json.loads(raw)
    if m.get("schema")!="primitive-program/v1" or set(m["files"])!={"train.jsonl","valid.jsonl","test.jsonl"} or set(m["splits"])!={"train","valid","test"}:
        raise ValueError("dataset manifest schema")
    stage=Path(tempfile.mkdtemp(prefix=".mlx-stage-",dir=out.parent))
    try:
        (stage/"images").mkdir()
        seen=set();images=set();counts={}
        for split in ("train","valid","test"):
            name=split+".jsonl";payload=read_regular(data/name)
            if hashlib.sha256(payload).hexdigest()!=m["files"][name]: raise ValueError("dataset manifest")
            tokens=[];count=0
            with (stage/name).open("x",encoding="utf-8",newline="\n") as f:
                for line in payload.decode("utf-8").splitlines():
                    r=json.loads(line);t=r["target"];validate_target(t)
                    ident=hashlib.sha256(canonical(t).encode()).hexdigest()
                    rel="images/"+ident+".png";src=data/rel
                    if ident!=r["id"] or ident in seen or r["image"]!=rel or r["image_sha256"] in images or not isinstance(r["prompt"],str):
                        raise ValueError("split or image integrity")
                    content=read_regular(src)
                    if hashlib.sha256(content).hexdigest()!=r["image_sha256"]: raise ValueError("image integrity")
                    seen.add(ident);images.add(r["image_sha256"])
                    (stage/rel).write_bytes(content)
                    tokens.append([int(t["op"]=="elliptic-cylinder")]+t["origin"]+t["size"])
                    row={"images":[rel],"messages":[{"role":"user","content":r["prompt"]},{"role":"assistant","content":canonical(t)}]}
                    f.write(canonical(row)+"\n");count+=1
            if count==0 or count!=m["splits"][split]["count"]: raise ValueError("split count")
            if hashlib.sha256(canonical(tokens).encode()).hexdigest()!=m["splits"][split]["program_sha256"]:
                raise ValueError("split program digest")
            counts[split]=count
        receipt={"source_manifest_sha256":hashlib.sha256(raw).hexdigest(),"counts":counts,
                 "files":{p.name:sha(p) for p in sorted(stage.glob("*.jsonl"))},
                 "status":"translated-not-MLX-trained"}
        (stage/"translation-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
        publish_new_directory(stage,out)
        return receipt
    finally:
        if stage.exists():shutil.rmtree(stage)
def run(argv,env):
    print(json.dumps({"command":list(map(str,argv))}),flush=True)
    subprocess.run(list(map(str,argv)),check=True,env=env)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--backend",choices=("cpu","cuda","mps","mlx","export-mlx"),required=True)
    p.add_argument("--candidate",type=Path);p.add_argument("--foundry",type=Path)
    p.add_argument("--data",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--steps",type=int,default=24);p.add_argument("--eval-count",type=int,default=4)
    p.add_argument("--python",default=sys.executable)
    a=p.parse_args()
    if not 1<=a.steps<=10000 or not 1<=a.eval_count<=128: raise ValueError("budget")
    if a.backend=="export-mlx": print(json.dumps(export_mlx(a.data,a.out),indent=2));return
    if a.candidate is None or a.foundry is None: p.error("candidate and Foundry checkout required")
    if a.out.exists(): raise ValueError("output must be new")
    env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",WANDB_MODE="disabled")
    run([sys.executable,a.foundry/"tools/intake_smolvlm.py","verify","--out",a.candidate],env)
    if a.backend=="mlx":
        if platform.system()!="Darwin" or platform.machine()!="arm64": raise RuntimeError("native Apple Silicon required")
        a.out.mkdir(parents=True,exist_ok=False)
        translated=a.out/"mlx-data";export_mlx(a.data,translated)
        (a.out/"adapter").mkdir()
        run([a.python,"-m","mlx_vlm.train","--model",a.candidate/"model","--data",translated,"--algorithm","sft","--train-on-completions","--batch-size","1","--gradient-accumulation-steps","1","--iters",a.steps,"--learning-rate","0.0003","--adapter-file",a.out/"adapter/weights.safetensors"],env)
        if not (a.out/"adapter/weights.safetensors").is_file(): raise RuntimeError("missing adapter")
        (a.out/"status.json").write_text(json.dumps({"state":"trained-not-independently-evaluated","candidate_manifest_sha256":sha(a.candidate/"manifest.json"),"data_manifest_sha256":sha(a.data/"manifest.json"),"adapter_sha256":sha(a.out/"adapter/weights.safetensors")},indent=2)+"\n")
    else:
        run([a.python,HERE/"vlm_sft.py","--candidate",a.candidate,"--data",a.data,"--out",a.out,"--device",a.backend,"--steps",a.steps,"--eval-count",a.eval_count],env)
if __name__=="__main__":main()
