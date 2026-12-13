#!/usr/bin/env python3
"""Frozen synthetic causal scoring; no optimizer or product-quality claim."""
import argparse, hashlib, io, json, math, sys
from pathlib import Path
import torch
from PIL import Image
from train import canonical, write_json
from vlm_sft import rows, model_snapshot, encode
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"vlm_context"))
from vlm_frozen_decode import artifact, DATA_SHA, suffix_body, paired_interval, generate

def tensor_hash(t):
    return hashlib.sha256(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes()).hexdigest()

def select_scores(logits, ids, n, length):
    if n < 1 or length < 1 or logits.shape[:2] != ids.shape or n+length > ids.shape[1]:
        raise ValueError("causal score shape")
    scores = logits[0,n-1:n+length-1].float().log_softmax(-1)
    target = ids[0,n:n+length]
    result = scores.gather(1,target[:,None]).squeeze(1)
    if not torch.isfinite(result).all():
        raise ValueError("nonfinite target scores")
    return result.tolist()

def self_test():
    ids=torch.tensor([[0,1,2,3]])
    logits=torch.zeros((1,4,4))
    logits[0,1,2]=5
    logits[0,2,3]=5
    scores=select_scores(logits,ids,2,2)
    assert all(abs(v+math.log(1+3*math.exp(-5)))<1e-6 for v in scores)
    assert select_scores(logits,ids,1,1)[0] < -1
    try: select_scores(logits,ids,0,2)
    except ValueError: pass
    else: raise AssertionError("invalid causal offset accepted")

@torch.no_grad()
def score(model,proc,root,r,eos):
    device=torch.device("cpu")
    x=encode(proc,root,r,False,device,torch.float32)
    y=encode(proc,root,r,True,device,torch.float32)
    prefix=x["input_ids"][0].tolist()
    body,stop,trailer=suffix_body(proc.tokenizer,prefix,y["input_ids"][0].tolist(),canonical(r["target"]),eos)
    labels=y.pop("labels")
    if labels[0,:len(prefix)].ne(-100).any() or labels[0,len(prefix):len(prefix)+len(body)].tolist()!=body:
        raise ValueError("supervision boundary")
    if "pixel_values" not in y or not torch.equal(x["pixel_values"],y["pixel_values"]):
        raise ValueError("prompt/answer image tensor mismatch")
    pixels=tensor_hash(y["pixel_values"])
    mask=tensor_hash(y["pixel_attention_mask"]) if "pixel_attention_mask" in y else None
    result=model(**y,use_cache=False)
    scores=select_scores(result.logits,y["input_ids"],len(prefix),len(body))
    return {"tokens":body,"token_logp":scores,"mean_logp":sum(scores)/len(scores),
            "pixel_sha256":pixels,"pixel_mask_sha256":mask,"prefix_sha256":tensor_hash(x["input_ids"])}

def blank(r):
    with Image.open(io.BytesIO(r["_image_bytes"])) as im:
        b=io.BytesIO()
        Image.new("RGB",im.size,(0,0,0)).save(b,format="PNG")
    return dict(r,_image_bytes=b.getvalue())

def main():
    p=argparse.ArgumentParser()
    for name in ("candidate","data","artifact","out"): p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    report={"scope":"frozen teacher-forced synthetic held-out causal score; no geometry or production qualification","stages":{}}
    def record(k,v):
        report["stages"][k]=v
        write_json(a.out/"report.json",report)
    try:
        self_test()
        record("causal_shift_control","PASS")
        historical=artifact(a.artifact,a.out/"restored-adapter")
        samples=rows(a.data,DATA_SHA)["test"]
        if len(samples)!=16: raise ValueError("held-out count")
        torch.manual_seed(37);torch.set_num_threads(2)
        from transformers import AutoProcessor,AutoModelForImageTextToText
        from peft import PeftModel
        with model_snapshot(a.candidate) as (m,model_dir):
            proc=AutoProcessor.from_pretrained(model_dir,local_files_only=True,trust_remote_code=False)
            base=AutoModelForImageTextToText.from_pretrained(model_dir,local_files_only=True,
                trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32,attn_implementation="eager")
            model=PeftModel.from_pretrained(base,a.out/"restored-adapter",is_trainable=False).eval()
            if any(p.requires_grad for p in model.parameters()): raise ValueError("unfrozen weights")
            _,replay=generate(model,proc,a.data,samples[:4],torch.device("cpu"),torch.float32)
            if replay!=historical["reloaded"]: raise ValueError("historical replay mismatch")
            record("historical_replay","4/4 exact")
            eos=model.generation_config.eos_token_id
            eos=[eos] if isinstance(eos,int) else list(eos or [])
            all_rows={}
            def run_mode(name):
                result=[]
                for i,r in enumerate(samples):
                    other=samples[(i-1)%len(samples)]
                    cases={"actual":r,"rotated":dict(r,_image_bytes=other["_image_bytes"]),
                        "blank":blank(r),"wrong_label":dict(r,target=other["target"])}
                    row={"id":r["id"],"rotated_id":other["id"]}
                    for label,case in cases.items():
                        row[label]=score(model,proc,a.data,case,eos)
                    v=row["actual"]
                    for label in ("rotated","blank"):
                        w=row[label]
                        if v["tokens"]!=w["tokens"] or v["prefix_sha256"]!=w["prefix_sha256"]:
                            raise ValueError("paired text changed")
                        if v["pixel_sha256"]==w["pixel_sha256"]: raise ValueError("image treatment ineffective")
                    w=row["wrong_label"]
                    if v["pixel_sha256"]!=w["pixel_sha256"] or v["tokens"]==w["tokens"]:
                        raise ValueError("wrong-label treatment ineffective")
                    if i<4:
                        rep=score(model,proc,a.data,r,eos)
                        if rep["tokens"]!=v["tokens"] or rep["pixel_sha256"]!=v["pixel_sha256"]:
                            raise ValueError("repeat identity")
                        row["repeat_max_abs"]=max(abs(x-y) for x,y in zip(rep["token_logp"],v["token_logp"]))
                        if row["repeat_max_abs"]>1e-5: raise ValueError("repeat score drift")
                    result.append(row)
                    write_json(a.out/(name+".json"),result)
                all_rows[name]=result
                summary={}
                for label in ("rotated","blank","wrong_label"):
                    summary[label]=paired_interval([v["actual"]["mean_logp"] for v in result],
                        [v[label]["mean_logp"] for v in result])
                summary["actual_mean_logp"]=sum(v["actual"]["mean_logp"] for v in result)/len(result)
                summary["max_repeat_abs"]=max(v["repeat_max_abs"] for v in result[:4])
                record(name,summary)
            with model.disable_adapter():
                run_mode("base")
            run_mode("adapted")
            b,ad=all_rows["base"],all_rows["adapted"]
            for x,y in zip(b,ad):
                if x["id"]!=y["id"]: raise ValueError("mode identity")
                for label in ("actual","rotated","blank","wrong_label"):
                    if x[label]["tokens"]!=y[label]["tokens"] or x[label]["pixel_sha256"]!=y[label]["pixel_sha256"]:
                        raise ValueError("mode inputs changed")
            record("adapted_minus_base_actual",paired_interval([v["actual"]["mean_logp"] for v in ad],
                [v["actual"]["mean_logp"] for v in b]))
            record("adapted_minus_base_image_contrast",paired_interval(
                [v["actual"]["mean_logp"]-v["rotated"]["mean_logp"] for v in ad],
                [v["actual"]["mean_logp"]-v["rotated"]["mean_logp"] for v in b]))
            record("quality_gate","NOT_EVALUATED: scoring only; previous reconstruction RED unchanged")
    except Exception as e:
        record("failure",{"type":type(e).__name__,"message":str(e)})
        raise
    print(json.dumps(report,indent=2))
if __name__=="__main__": main()
