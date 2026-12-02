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
def export_mlx(data,out):
    m=json.loads((data/"manifest.json").read_text())
    out.mkdir(parents=True,exist_ok=False);(out/"images").mkdir()
    seen=set();images=set();counts={}
    for split in ("train","valid","test"):
        p=data/(split+".jsonl")
        if sha(p)!=m["files"][p.name]: raise ValueError("dataset manifest")
        count=0
        with (out/p.name).open("x") as f:
            for line in p.read_text().splitlines():
                r=json.loads(line);validate_target(r["target"])
                ident=hashlib.sha256(canonical(r["target"]).encode()).hexdigest()
                rel="images/"+ident+".png";src=data/rel
                if ident!=r["id"] or ident in seen or r["image"]!=rel or src.is_symlink() or sha(src)!=r["image_sha256"] or r["image_sha256"] in images: raise ValueError("split or image integrity")
                seen.add(ident);images.add(r["image_sha256"]);shutil.copyfile(src,out/rel)
                row={"images":[rel],"messages":[{"role":"user","content":r["prompt"]},{"role":"assistant","content":canonical(r["target"])}]}
                f.write(canonical(row)+"\n");count+=1
        if not count: raise ValueError("empty split")
        counts[split]=count
    receipt={"source_manifest_sha256":sha(data/"manifest.json"),"counts":counts,"files":{p.name:sha(p) for p in out.glob("*.jsonl")},"status":"translated-not-MLX-trained"}
    (out/"translation-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
    return receipt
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
