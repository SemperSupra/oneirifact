#!/usr/bin/env python3
"""Resume only missing frozen synthetic score rows, with overlap and atomic checkpoints."""
import argparse, hashlib, json, os, sys, tempfile, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"vlm_causal"))
from score import score, blank, self_test, artifact, DATA_SHA, rows, model_snapshot, generate
import torch

SHARDS={"a":(0,5,6,7,8,9,10),"b":(4,11,12,13,14,15)}
TREATMENTS=("actual","rotated","blank","wrong_label")
PRIOR_SHA="c3c9489b96c3abb8dd14ff61704eb21a72369ecfc49c90e6cd8db74dea2748da"

def atomic_json(path, value):
    path=Path(path)
    fd,tmp=tempfile.mkstemp(prefix=".checkpoint-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(value,f,sort_keys=True,allow_nan=False)
            f.write("\n"); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
        d=os.open(path.parent,os.O_RDONLY)
        try: os.fsync(d)
        finally: os.close(d)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def read_prior(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=PRIOR_SHA:
        raise ValueError("prior archive identity")
    with zipfile.ZipFile(path) as z:
        if sorted(z.namelist())!=["adapted.json","base.json","report.json"] or z.testzip():
            raise ValueError("prior archive members")
        b,ad=[json.loads(z.read(n)) for n in ("base.json","adapted.json")]
    if len(b)!=16 or len(ad)!=5 or len({v["id"] for v in b})!=16:
        raise ValueError("prior case count/identity")
    if [v["id"] for v in ad]!=[v["id"] for v in b[:5]]:
        raise ValueError("prior adaptation order")
    return b,ad

def compare_identity(a,b):
    if (a["id"],a["rotated_id"])!=(b["id"],b["rotated_id"]):
        raise ValueError("case identity drift")
    for label in TREATMENTS:
        for k in ("tokens","pixel_sha256","pixel_mask_sha256","prefix_sha256"):
            if a[label][k]!=b[label][k]:
                raise ValueError("input identity drift: "+label+"/"+k)

def compare_overlap(a,b):
    compare_identity(a,b)
    import math
    diffs=[]
    for label in TREATMENTS:
        x,y=a[label]["token_logp"],b[label]["token_logp"]
        if len(x)!=len(y) or not x or not all(math.isfinite(v) for v in x+y):
            raise ValueError("overlap score identity")
        diffs.extend(abs(i-j) for i,j in zip(x,y))
    drift=max(diffs)
    if drift>1e-5: raise ValueError("overlap score drift: "+str(drift))
    return drift

def controls():
    self_test()
    assert sorted(i for s in SHARDS.values() for i in s if i>=5)==list(range(5,16))
    assert set(SHARDS["a"]).isdisjoint(SHARDS["b"])
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"row.json"
        atomic_json(p,{"v":1}); assert json.loads(p.read_text())=={"v":1}
        try: atomic_json(p,{"v":float("nan")})
        except ValueError: pass
        else: raise AssertionError("nonfinite admitted")
        assert json.loads(p.read_text())=={"v":1} and len(list(Path(d).iterdir()))==1
    v={"tokens":[1],"pixel_sha256":"a","pixel_mask_sha256":None,"prefix_sha256":"b","token_logp":[-1.]}
    row={"id":"a","rotated_id":"b",**{k:dict(v) for k in TREATMENTS}}
    assert compare_overlap(row,row)==0
    import copy
    for field,val in (("tokens",[2]),("token_logp",[-2.]),("pixel_sha256","c")):
        bad=copy.deepcopy(row);bad["actual"][field]=val
        try: compare_overlap(row,bad)
        except ValueError: pass
        else: raise AssertionError("drift admitted")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    for name in ("candidate","data","artifact","prior","out"): p.add_argument("--"+name,type=Path)
    p.add_argument("--shard",choices=tuple(SHARDS))
    a=p.parse_args()
    controls()
    if a.self_test: print("resume controls PASS");return
    if not all(getattr(a,k) is not None for k in ("candidate","data","artifact","prior","out","shard")):
        p.error("all execution arguments required")
    a.out.mkdir(parents=True,exist_ok=False)
    b,ad=read_prior(a.prior)
    samples=rows(a.data,DATA_SHA)["test"]
    if [x["id"] for x in samples]!=[x["id"] for x in b]: raise ValueError("dataset order drift")
    historical=artifact(a.artifact,a.out/"restored-adapter")
    torch.manual_seed(37);torch.set_num_threads(2)
    from transformers import AutoProcessor,AutoModelForImageTextToText
    from peft import PeftModel
    with model_snapshot(a.candidate) as (m,model_dir):
        proc=AutoProcessor.from_pretrained(model_dir,local_files_only=True,trust_remote_code=False)
        base=AutoModelForImageTextToText.from_pretrained(model_dir,local_files_only=True,
            trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32,attn_implementation="eager")
        model=PeftModel.from_pretrained(base,a.out/"restored-adapter",is_trainable=False).eval()
        if any(t.requires_grad for t in model.parameters()):raise ValueError("unfrozen weights")
        _,replay=generate(model,proc,a.data,samples[:4],torch.device("cpu"),torch.float32)
        if replay!=historical["reloaded"]:raise ValueError("historical replay mismatch")
        eos=model.generation_config.eos_token_id
        eos=[eos] if isinstance(eos,int) else list(eos or [])
        done=[]
        for i in SHARDS[a.shard]:
            r,other=samples[i],samples[(i-1)%16]
            cases={"actual":r,"rotated":dict(r,_image_bytes=other["_image_bytes"]),
                   "blank":blank(r),"wrong_label":dict(r,target=other["target"])}
            row={"id":r["id"],"rotated_id":other["id"]}
            for label in TREATMENTS:row[label]=score(model,proc,a.data,cases[label],eos)
            compare_identity(row,b[i])
            if i<5:row["overlap_max_abs"]=compare_overlap(row,ad[i])
            atomic_json(a.out/f"case-{i:02}.json",row)
            done.append(i)
            atomic_json(a.out/"progress.json",{"shard":a.shard,"completed":done,"planned":list(SHARDS[a.shard]),
                "prior_sha256":PRIOR_SHA,"historical_replay":"4/4 exact","quality":"NOT_EVALUATED"})
    print("resume shard complete",a.shard,done)

if __name__=="__main__":main()
