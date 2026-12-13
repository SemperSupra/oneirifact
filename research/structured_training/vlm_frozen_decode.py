#!/usr/bin/env python3
"""Frozen synthetic VLM diagnostic. No optimizer, private inputs or source commits."""
import argparse, hashlib, io, itertools, json, random, time, zipfile
from pathlib import Path
import numpy as np
import torch
from PIL import Image
from train import DOMAIN, canonical, program, parse, metrics, oracle, sha, write_json
from vlm_sft import rows, model_snapshot, encode, generate

ARTIFACT_SHA = "3cd685d8297e1aff53539833f60bbfdca4ab96d02d27c7a1b1744d9e6de02333"
ADAPTER_SHA = "7380b3e853e69feefe41cf94c2be576e25c6fb2411f2217774be98b00b338d27"
DATA_SHA = "a5082d7435d222af3dabb88f21577cfb5b996e6467f684e72177e4e4970a8c89"

def strict_json(s):
    def pairs(xs):
        d = {}
        for k,v in xs:
            if k in d: raise ValueError("duplicate key")
            d[k] = v
        return d
    return json.loads(s, object_pairs_hook=pairs)

class Trie:
    def __init__(self):
        self.edges = [{}]
        self.final = {}
        self.maxlen = 0
    def add(self, seq, value):
        if not seq: raise ValueError("empty token sequence")
        n = 0
        for t in seq:
            if t not in self.edges[n]:
                self.edges[n][t] = len(self.edges)
                self.edges.append({})
            n = self.edges[n][t]
        if n in self.final: raise ValueError("duplicate token sequence")
        self.final[n] = value
        self.maxlen = max(self.maxlen, len(seq))
    def node(self, seq):
        n = 0
        for t in seq:
            if t not in self.edges[n]: raise ValueError("off-trie prefix")
            n = self.edges[n][t]
        return n
    def allowed(self, seq, eos):
        n = self.node(seq)
        return sorted(set(self.edges[n]) | ({eos} if n in self.final else set()))
    def value(self, seq):
        n = self.node(seq)
        if n not in self.final: raise ValueError("incomplete sequence")
        return self.final[n]

def self_test():
    t = Trie()
    t.add([1], "short"); t.add([1,2], "long"); t.add([3], "other")
    assert t.allowed([],9) == [1,3]
    assert t.allowed([1],9) == [2,9]
    assert t.allowed([1,2],9) == [9]
    assert t.value([1,2]) == "long"
    for fn in (lambda:t.value([]), lambda:t.allowed([8],9), lambda:t.add([1],"dup"),
               lambda:strict_json('{"x":1,"x":2}')):
        try: fn()
        except ValueError: pass
        else: raise AssertionError("adverse control accepted")

def artifact(path, out):
    raw = path.read_bytes()
    if sha(raw) != ARTIFACT_SHA: raise ValueError("artifact SHA256")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None: raise ValueError("artifact CRC")
        def member(suffix):
            names = [n for n in z.namelist() if n == suffix or n.endswith("/"+suffix)]
            if len(names) != 1: raise ValueError("ambiguous artifact member: "+suffix)
            return z.read(names[0])
        out.mkdir()
        for name in ("adapter_config.json","adapter_model.safetensors"):
            b = member("adapter/"+name)
            if name.endswith(".safetensors") and sha(b) != ADAPTER_SHA: raise ValueError("adapter SHA256")
            (out/name).write_bytes(b)
        return json.loads(member("predictions.json"))

def language(tok, eos):
    t = Trie()
    for vals in itertools.product(*DOMAIN):
        s = canonical(program(list(vals)))
        ids = tok.encode(s, add_special_tokens=False)
        if eos in ids or tok.decode(ids, skip_special_tokens=False, clean_up_tokenization_spaces=False) != s:
            raise ValueError("noncanonical tokenizer roundtrip")
        if parse(strict_json(s)) != list(vals): raise ValueError("program roundtrip")
        t.add(ids, list(vals))
    if len(t.final) != 16000: raise ValueError("domain cardinality")
    return t

@torch.no_grad()
def constrained(model, proc, root, samples, trie, eos):
    result=[]; raw=[]
    for r in samples:
        x=encode(proc,root,r,False,torch.device("cpu"),torch.float32)
        n=x["input_ids"].shape[-1]
        def allowed(batch_id, ids):
            if batch_id != 0: raise ValueError("unexpected batch")
            return trie.allowed(ids[n:].tolist(),eos)
        output=model.generate(**x, max_new_tokens=trie.maxlen+1, do_sample=False,
                              eos_token_id=eos, prefix_allowed_tokens_fn=allowed)
        ids=output[0,n:].tolist()
        if not ids or ids[-1]!=eos or eos in ids[:-1]: raise ValueError("termination")
        text=proc.tokenizer.decode(ids[:-1],skip_special_tokens=False,clean_up_tokenization_spaces=False)
        v=trie.value(ids[:-1])
        if parse(strict_json(text))!=v: raise ValueError("independent decode mismatch")
        result.append(v);raw.append({"id":r["id"],"raw":text,"tokens":ids})
    return result,raw

def actual_image_oracle(r):
    with Image.open(io.BytesIO(r["_image_bytes"])) as im:
        a=np.asarray(im.convert("L"))[4::8,4::8]
    if a.shape!=(16,34): raise ValueError("montage dimensions")
    return oracle(np.stack((a[:,:16],a[:,18:])))

def paired_interval(a,b):
    # Descriptive paired bootstrap; not a population-wide inference claim.
    delta=[x-y for x,y in zip(a,b)]
    rng=random.Random(37)
    n=len(delta)
    samples=sorted(sum(delta[rng.randrange(n)] for _ in range(n))/n for _ in range(4096))
    return {"mean":sum(delta)/n,"percentile_95":[samples[102],samples[3993]],"n":n,"resamples":4096}

def main():
    p=argparse.ArgumentParser()
    for name in ("candidate","data","artifact","out"): p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    report={"scope":"frozen synthetic primitive-only diagnostic, no training or production claim","stages":{}}
    def record(stage,value):
        report["stages"][stage]=value;write_json(a.out/"report.json",report)
    try:
        self_test();record("trie_controls","PASS")
        historical=artifact(a.artifact,a.out/"restored-adapter")
        data=rows(a.data,DATA_SHA)
        samples=data["test"]
        if len(samples)!=16: raise ValueError("held-out count")
        record("input_identity",{"artifact":ARTIFACT_SHA,"adapter":ADAPTER_SHA,"dataset":DATA_SHA})
        torch.manual_seed(37);torch.set_num_threads(2)
        from transformers import AutoProcessor,AutoModelForImageTextToText
        from peft import PeftModel
        with model_snapshot(a.candidate) as (m,model_dir):
            proc=AutoProcessor.from_pretrained(model_dir,local_files_only=True,trust_remote_code=False)
            base=AutoModelForImageTextToText.from_pretrained(model_dir,local_files_only=True,
                 trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32,attn_implementation="eager")
            model=PeftModel.from_pretrained(base,a.out/"restored-adapter",is_trainable=False).eval()
            if any(x.requires_grad for x in model.parameters()): raise ValueError("unfrozen weights")
            device=torch.device("cpu")
            score,replay=generate(model,proc,a.data,samples[:4],device,torch.float32)
            write_json(a.out/"historical-replay.json",replay)
            exact=replay==historical["reloaded"]
            record("historical_replay",{"exact":exact,"metrics":score})
            if not exact: raise ValueError("historical output drift; no comparable inference")
            tok=proc.tokenizer
            eos_ids=model.generation_config.eos_token_id
            eos_ids=[eos_ids] if isinstance(eos_ids,int) else list(eos_ids or [])
            # Derive the actual supervised assistant terminator, not an assumed EOS.
            terminators=set()
            for r in samples:
                x=encode(proc,a.data,r,False,device,torch.float32)
                y=encode(proc,a.data,r,True,device,torch.float32)
                n=x["input_ids"].shape[-1]
                target=tok.encode(canonical(r["target"]),add_special_tokens=False)
                suffix=y["input_ids"][0,n:].tolist()
                if suffix[:len(target)]!=target or len(suffix)<=len(target):
                    record("context_failure",{"id":r["id"],"target":target,"suffix":suffix})
                    raise ValueError("assistant context tokenization mismatch")
                terminators.add(suffix[len(target)])
            if len(terminators)!=1 or not terminators.issubset(eos_ids):
                record("terminator_failure",{"supervised":sorted(terminators),"generation":eos_ids})
                raise ValueError("assistant terminator mismatch")
            eos=next(iter(terminators))
            trie=language(tok,eos)
            record("language",{"programs":len(trie.final),"nodes":len(trie.edges),
                               "max_tokens":trie.maxlen,"eos":eos,"context_cases":16})
            baseline,raw_baseline=generate(model,proc,a.data,samples,device,torch.float32)
            write_json(a.out/"unconstrained.json",raw_baseline)
            record("unconstrained",baseline)
            pred,raw=constrained(model,proc,a.data,samples,trie,eos)
            write_json(a.out/"constrained.json",raw)
            truth=torch.tensor([parse(r["target"]) for r in samples])
            pt=torch.tensor(pred)
            record("constrained",metrics(pt,truth))
            shuffled=[dict(r,_image_bytes=samples[(i-1)%len(samples)]["_image_bytes"]) for i,r in enumerate(samples)]
            perm,raw_perm=constrained(model,proc,a.data,shuffled,trie,eos)
            write_json(a.out/"permuted.json",raw_perm)
            perm_t=torch.tensor(perm)
            train=torch.tensor([parse(r["target"]) for r in data["train"]])
            prior=torch.stack([train[:,i].mode().values for i in range(7)]).expand_as(truth)
            analytic=torch.tensor([actual_image_oracle(r) for r in samples])
            learned=metrics(pt,truth); shuffled_m=metrics(perm_t,truth)
            per=lambda x:[metrics(x[i:i+1],truth[i:i+1])["voxel_iou"] for i in range(len(truth))]
            record("controls",{"shuffled":shuffled_m,"prior":metrics(prior,truth),
                               "analytic":metrics(analytic,truth),"paired_iou":paired_interval(per(pt),per(perm_t))})
            report["quality_gate"]=learned["valid_rate"]==1 and learned["voxel_iou"]>=0.85 and learned["voxel_iou"]>baseline["voxel_iou"]
            report["image_conditioning_diagnostic"]=learned["voxel_iou"]>shuffled_m["voxel_iou"]
            report["independent_seed_group_qualification"]="NOT_RUN"
            write_json(a.out/"report.json",report)
    except Exception as e:
        report["failure"]={"type":type(e).__name__,"message":str(e)}
        write_json(a.out/"report.json",report)
        raise
    print(json.dumps(report,indent=2))
if __name__=="__main__": main()
