#!/usr/bin/env python3
"""Candidate-only local CPU VLM pilot. Never author source or admit a model."""
import argparse
import hashlib
import io
import json
import time
from pathlib import Path

MODES=("rgb","structured","combined")
LABELS={"PASS","FAIL","ABSTAIN"}
MODEL_REV="2eecbc5556835a7624b2a918cfee2ce19a4d871f"
MANIFEST="6c0d3f852ec7055cffbdc67c10bbac80b68429427f881eb4221531d65ac23e0b"

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def write(p,x):
    with p.open("x",encoding="utf-8") as f:
        json.dump(x,f,indent=2,sort_keys=True)
        f.write("\n")

def parse(raw):
    x=raw.strip().upper()
    return (x,False) if x in LABELS else ("ABSTAIN",True)

def infer(args):
    import torch
    from PIL import Image,ImageDraw
    from transformers import AutoProcessor,AutoModelForImageTextToText
    torch.set_num_threads(4)
    torch.manual_seed(0)
    candidate=read(args.candidate/"manifest.json")
    if (candidate["revision"]!=MODEL_REV or
        candidate["content_manifest_sha256"]!=MANIFEST or
        candidate["state"]!="candidate-unapproved"):
        raise ValueError("unexpected Foundry candidate")
    model_dir=args.candidate/"model"
    proc=AutoProcessor.from_pretrained(model_dir,local_files_only=True,trust_remote_code=False)
    model=AutoModelForImageTextToText.from_pretrained(model_dir,local_files_only=True,
        trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32,
        attn_implementation="eager").to("cpu").eval()
    args.out.mkdir(parents=True,exist_ok=False)
    results=[]
    for folder in sorted(args.inputs.iterdir()):
        if not folder.is_dir():
            raise ValueError("unexpected input")
        task=read(folder/"task.json")
        if folder.name!=task["id"]:
            raise ValueError("case identity")
        for mode in MODES:
            start=time.monotonic()
            prompt="Judge only this requirement: "+task["requirement"]+"\n"
            content=[]
            mosaic=None
            if mode in ("rgb","combined"):
                mosaic=Image.new("RGB",(576,216),(255,255,255))
                draw=ImageDraw.Draw(mosaic)
                for i,view in enumerate(("front","top","side")):
                    with Image.open(folder/(view+".png")) as im:
                        mosaic.paste(im.convert("RGB"),(i*192,24))
                    draw.text((i*192+4,4),view,fill=(0,0,0))
                content.append({"type":"image"})
                prompt+="The three orthographic views are front, top and side. Gray line marks z=0 when visible.\n"
            if mode in ("structured","combined"):
                scene=read(folder/"scene.json")
                prompt+="Coordinates are right-handed, z up. Objects with axis-aligned lower and upper bounds: "+json.dumps(scene["objects"],sort_keys=True,separators=(",",":"))+"\n"
            prompt+="Answer exactly one word: PASS if requirement is satisfied, FAIL if violated, ABSTAIN if evidence is insufficient."
            content.append({"type":"text","text":prompt})
            h=hashlib.sha256(prompt.encode())
            if mosaic:
                b=io.BytesIO();mosaic.save(b,format="PNG");h.update(b.getvalue())
            raw="";error=None
            try:
                template=proc.apply_chat_template([{"role":"user","content":content}],tokenize=False,add_generation_prompt=True)
                x=proc(text=[template],images=[[mosaic]] if mosaic else None,return_tensors="pt")
                with torch.inference_mode():
                    tokens=model.generate(**x,max_new_tokens=12,do_sample=False)
                raw=proc.tokenizer.decode(tokens[0,x["input_ids"].shape[-1]:],skip_special_tokens=True)
            except Exception as exc:
                error=type(exc).__name__+": "+str(exc)[:500]
            decision,malformed=parse(raw)
            row={"id":folder.name,"mode":mode,"input_sha256":h.hexdigest(),
                 "raw":raw,"decision":decision,"malformed":malformed,
                 "error":error,"elapsed_ms":round((time.monotonic()-start)*1000)}
            results.append(row)
            print(json.dumps(row,sort_keys=True),flush=True)
    write(args.out/"responses.json",{"model_revision":MODEL_REV,
        "candidate_manifest_sha256":MANIFEST,"results":results})

def metrics(truth,rows):
    n=len(truth)
    if n==0 or len(rows)!=n or {r["id"] for r in rows}!=set(truth):
        raise ValueError("missing, duplicate or unexpected cases")
    for r in rows:
        if r["decision"] not in LABELS or parse(r["raw"])!=(r["decision"],r["malformed"]):
            raise ValueError("unverifiable prediction")
    pos=sum(truth.values());neg=n-pos
    return {"cases":n,"valid":pos,"invalid":neg,
        "correct":sum(r["decision"]==("PASS" if truth[r["id"]] else "FAIL") for r in rows),
        "false_approvals":sum(r["decision"]=="PASS" and not truth[r["id"]] for r in rows),
        "false_rejections":sum(r["decision"]=="FAIL" and truth[r["id"]] for r in rows),
        "defects_detected":sum(r["decision"]=="FAIL" and not truth[r["id"]] for r in rows),
        "abstentions":sum(r["decision"]=="ABSTAIN" for r in rows),
        "malformed":sum(r["malformed"] for r in rows),
        "errors":sum(bool(r["error"]) for r in rows),
        "elapsed_ms":sum(r["elapsed_ms"] for r in rows)}

def score(args):
    truth={r["id"]:r["valid"] for r in read(args.truth)}
    result=read(args.responses)
    rows=result["results"]
    if len(truth)!=12 or sum(truth.values())!=6 or len(rows)!=36 or set(r["mode"] for r in rows)!=set(MODES):
        raise ValueError("unexpected pilot dimensions")
    report={"scope":"development smoke; no promotion","model_revision":result["model_revision"],
            "candidate_manifest_sha256":result["candidate_manifest_sha256"],
            "conditions":{m:metrics(truth,[r for r in rows if r["mode"]==m]) for m in MODES}}
    write(args.out,report)
    print(json.dumps(report,sort_keys=True),flush=True)
    if any(v["errors"] for v in report["conditions"].values()):
        raise RuntimeError("runtime errors; candidate held")

def selftest():
    assert parse("PASS")==("PASS",False)
    assert parse("PASS\nFAIL")==("ABSTAIN",True)
    assert parse("abstain")==("ABSTAIN",False)
    def row(i,raw):
        d,m=parse(raw);return {"id":i,"raw":raw,"decision":d,"malformed":m,"error":None,"elapsed_ms":0}
    truth={"valid":True,"bad":False}
    v=metrics(truth,[row("valid","PASS"),row("bad","PASS")])
    assert v["false_approvals"]==1 and v["correct"]==1
    v=metrics(truth,[row("valid","bad output"),row("bad","FAIL")])
    assert v["abstentions"]==1 and v["malformed"]==1 and v["defects_detected"]==1
    try: metrics(truth,[row("valid","PASS"),row("valid","PASS")])
    except ValueError: pass
    else: raise AssertionError("duplicate admitted")

def main():
    p=argparse.ArgumentParser()
    s=p.add_subparsers(dest="action",required=True)
    s.add_parser("selftest")
    q=s.add_parser("infer")
    for arg in ("candidate","inputs","out"):q.add_argument("--"+arg,type=Path,required=True)
    q=s.add_parser("score")
    for arg in ("truth","responses","out"):q.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    {"infer":lambda:infer(a),"score":lambda:score(a),"selftest":selftest}[a.action]()

if __name__=="__main__":
    main()
