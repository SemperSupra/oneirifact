#!/usr/bin/env python3
"""Offline supervised LoRA RDTE against an explicitly verified hydrated VLM."""
import argparse, gc, hashlib, io, json, os, random, shutil, tempfile, time
from contextlib import contextmanager
from pathlib import Path
os.environ["HF_HUB_OFFLINE"]="1"
os.environ["TRANSFORMERS_OFFLINE"]="1"
os.environ["TOKENIZERS_PARALLELISM"]="false"
import torch
from PIL import Image
from train import SCHEMA, PROMPT, canonical, parse, metrics, sha, write_json, render, montage

# Complete identity from the prior independently acquired public candidate.
MODEL_MANIFEST_SHA256 = "6c0d3f852ec7055cffbdc67c10bbac80b68429427f881eb4221531d65ac23e0b"
MODEL_WEIGHT_SHA256 = "74dea5904032e5ae99a2e0eef5179e6ac0f1dedc3ab0c7c2a5d4d387c843203e"

def rows(root, expected_sha):
    result={}; seen=set(); images=set()
    raw_manifest=(root/"manifest.json").read_bytes()
    if sha(raw_manifest)!=expected_sha: raise ValueError("dataset manifest pin")
    manifest=json.loads(raw_manifest)
    splits=("train","valid","test")
    if manifest["schema"]!=SCHEMA or set(manifest["splits"])!=set(splits) or set(manifest["files"])!={s+".jsonl" for s in splits}: raise ValueError("dataset contract")
    for split in splits:
        path=root/(split+".jsonl")
        raw=path.read_bytes()
        if sha(raw)!=manifest["files"][path.name]: raise ValueError("dataset manifest mismatch")
        spec=manifest["splits"][split]
        if type(spec["count"]) is not int or spec["count"]<1: raise ValueError("split count")
        result[split]=[]; programs=[]; pixel_hashes=[]
        for line in raw.splitlines():
            r=json.loads(line); tokens=parse(r["target"])
            ident=sha(canonical(r["target"]).encode())
            if r["id"]!=ident or ident in seen or r["image"]!="images/"+ident+".png" or r["prompt"]!=PROMPT: raise ValueError("identity/split")
            im=root/r["image"]
            if im.is_symlink(): raise ValueError("image symlink")
            image_bytes=im.read_bytes()
            if sha(image_bytes)!=r["image_sha256"] or r["image_sha256"] in images: raise ValueError("image integrity/leakage")
            with Image.open(io.BytesIO(image_bytes)) as decoded:
                expected=montage(tokens)
                if decoded.size!=expected.size or decoded.convert("RGB").tobytes()!=expected.tobytes(): raise ValueError("image/program mismatch")
            programs.append(tokens)
            pixel_hashes.append(sha(render(tokens).astype("uint8").tobytes()))
            seen.add(ident);images.add(r["image_sha256"])
            r["_image_bytes"]=image_bytes;result[split].append(r)
        if len(programs)!=spec["count"] or sha(canonical(programs).encode())!=spec["program_sha256"] or sha(canonical(pixel_hashes).encode())!=spec["image_sha256"]: raise ValueError("split identity")
    return result

def verify_model(root):
    m=json.loads((root/"manifest.json").read_text())
    if m.get("content_manifest_sha256")!=MODEL_MANIFEST_SHA256: raise ValueError("model manifest pin")
    if m["schema"]!="maf-vlm-candidate/v1" or m["state"]!="candidate-unapproved": raise ValueError("candidate receipt")
    body={k:v for k,v in m.items() if k!="content_manifest_sha256"}
    if hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":")).encode()).hexdigest()!=m["content_manifest_sha256"]: raise ValueError("receipt digest")
    if m["repository"]!="HuggingFaceTB/SmolVLM-256M-Instruct" or m["revision"]!="2eecbc5556835a7624b2a918cfee2ce19a4d871f" or m["license"]!="Apache-2.0": raise ValueError("unapproved identity")
    if m["files"]["model.safetensors"]["sha256"]!=MODEL_WEIGHT_SHA256: raise ValueError("weight identity")
    model=root/"model"
    if set(m["files"])!=set(x.name for x in model.iterdir()): raise ValueError("file set")
    for name,v in m["files"].items():
        if Path(name).name!=name: raise ValueError("path")
        p=model/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size!=v["size"]: raise ValueError("model file")
        h=hashlib.sha256()
        with p.open("rb") as f:
            for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
        if h.hexdigest()!=v["sha256"]: raise ValueError("model hash")
    return m,model

@contextmanager
def model_snapshot(root):
    # A private per-invocation directory, not the caller's mutable model path.
    # Reverify copied bytes before either processor or model consumes them.
    m,source=verify_model(root)
    with tempfile.TemporaryDirectory(prefix="oneirifact-vlm-") as tmp:
        snapshot=Path(tmp)
        dest=snapshot/"model";dest.mkdir()
        (snapshot/"manifest.json").write_text(json.dumps(m))
        for name in m["files"]:
            shutil.copyfile(source/name,dest/name)
        verified,model_dir=verify_model(snapshot)
        yield verified,model_dir

def encode(proc,root,r,answer,device,dtype):
    with Image.open(io.BytesIO(r["_image_bytes"])) as im: im=im.convert("RGB")
    msg=[{"role":"user","content":[{"type":"image"},{"type":"text","text":r["prompt"]}]}]
    prompt=proc.apply_chat_template(msg,tokenize=False,add_generation_prompt=True)
    inputs=proc(text=[prompt],images=[[im]],return_tensors="pt")
    if answer:
        full=proc.apply_chat_template(msg+[{"role":"assistant","content":[{"type":"text","text":canonical(r["target"])}]}],tokenize=False,add_generation_prompt=False)
        complete=proc(text=[full],images=[[im]],return_tensors="pt")
        n=inputs["input_ids"].shape[-1]
        ids=complete["input_ids"]
        if ids.shape[-1]<=n or not torch.equal(ids[:,:n],inputs["input_ids"]): raise ValueError("assistant token prefix mismatch")
        labels=ids.clone(); labels[:,:n]=-100
        labels[complete["attention_mask"]==0]=-100
        if int((labels!=-100).sum())<3: raise ValueError("empty assistant supervision")
        complete["labels"]=labels;inputs=complete
    return {k:v.to(device=device,dtype=dtype if v.is_floating_point() else v.dtype) for k,v in inputs.items()}

def paramhash(model,trainable):
    h=hashlib.sha256()
    for name,p in model.named_parameters():
        if p.requires_grad==trainable:
            h.update(name.encode());h.update(p.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
    return h.hexdigest()

@torch.no_grad()
def loss_on(model,proc,root,samples,device,dtype):
    model.eval()
    return sum(float(model(**encode(proc,root,r,True,device,dtype),use_cache=False).loss) for r in samples)/len(samples)

@torch.no_grad()
def generate(model,proc,root,samples,device,dtype):
    model.eval();pred=[];truth=[];outputs=[]
    for r in samples:
        x=encode(proc,root,r,False,device,dtype)
        ids=model.generate(**x,max_new_tokens=96,do_sample=False)
        text=proc.tokenizer.decode(ids[0,x["input_ids"].shape[-1]:],skip_special_tokens=True).strip()
        try: t=parse(json.loads(text))
        except (ValueError,TypeError,KeyError): t=[-1]*7
        pred.append(t);truth.append(parse(r["target"]))
        outputs.append({"id":r["id"],"raw":text,"target":r["target"],"valid":t[0]>=0})
    return metrics(torch.tensor(pred),torch.tensor(truth)),outputs

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",type=Path,required=True);p.add_argument("--data",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--data-manifest-sha256",required=True)
    p.add_argument("--device",choices=("cpu","cuda","mps"),default="cpu");p.add_argument("--steps",type=int,default=24)
    p.add_argument("--eval-count",type=int,default=4);p.add_argument("--seed",type=int,default=37);p.add_argument("--lr",type=float,default=0.0003)
    a=p.parse_args()
    if not 1<=a.steps<=10000 or not 1<=a.eval_count<=128 or not 0<a.lr<=0.01: raise ValueError("budget")
    if a.device=="cuda" and not torch.cuda.is_available(): raise RuntimeError("CUDA unavailable; no fallback")
    if a.device=="mps" and not torch.backends.mps.is_available(): raise RuntimeError("MPS unavailable; no fallback")
    data=rows(a.data,a.data_manifest_sha256)
    with model_snapshot(a.candidate) as (m,model_dir):
        run(a,m,model_dir,data)

def run(a,m,model_dir,data):
    from transformers import AutoProcessor, AutoModelForImageTextToText
    from peft import LoraConfig, get_peft_model, PeftModel
    a.out.mkdir(parents=True,exist_ok=False); start=time.monotonic()
    torch.manual_seed(a.seed);torch.set_num_threads(2);rng=random.Random(a.seed)
    device=torch.device(a.device)
    dtype=torch.bfloat16 if a.device=="cuda" and torch.cuda.is_bf16_supported() else torch.float32
    proc=AutoProcessor.from_pretrained(model_dir,local_files_only=True,trust_remote_code=False)
    def base():
        return AutoModelForImageTextToText.from_pretrained(model_dir,local_files_only=True,trust_remote_code=False,use_safetensors=True,torch_dtype=dtype,attn_implementation="eager").to(device)
    b=base()
    targets=[n for n,_ in b.named_modules() if "text_model" in n and n.rsplit(".",1)[-1] in ("q_proj","v_proj")]
    if not targets: raise RuntimeError("no text attention LoRA targets")
    model=get_peft_model(b,LoraConfig(r=8,lora_alpha=16,lora_dropout=0,target_modules=targets,bias="none"))
    del b
    params=[p for p in model.parameters() if p.requires_grad]
    if not params or not all("lora_" in n for n,p in model.named_parameters() if p.requires_grad): raise RuntimeError("unexpected training scope")
    frozen=paramhash(model,False);initial=paramhash(model,True)
    valid=data["valid"][:a.eval_count];test=data["test"][:a.eval_count]
    before=loss_on(model,proc,a.data,valid,device,dtype)
    btest,bpred=generate(model,proc,a.data,test,device,dtype)
    opt=torch.optim.AdamW(params,lr=a.lr)
    trace=[];order=[]
    for step in range(a.steps):
        if not order: order=list(range(len(data["train"])));rng.shuffle(order)
        r=data["train"][order.pop()]
        model.train();opt.zero_grad(set_to_none=True)
        loss=model(**encode(proc,a.data,r,True,device,dtype),use_cache=False).loss
        if not torch.isfinite(loss): raise RuntimeError("nonfinite")
        loss.backward();norm=torch.nn.utils.clip_grad_norm_(params,1.0)
        if not torch.isfinite(norm): raise RuntimeError("nonfinite gradient")
        opt.step();trace.append(float(loss.detach()));print(json.dumps({"step":step+1,"loss":trace[-1]}),flush=True)
    after=loss_on(model,proc,a.data,valid,device,dtype)
    learned,lpred=generate(model,proc,a.data,test,device,dtype)
    final=paramhash(model,True);unchanged=paramhash(model,False)==frozen
    count=sum(p.numel() for p in params)
    model.save_pretrained(a.out/"adapter",safe_serialization=True)
    del model,params,opt;gc.collect()
    if a.device=="cuda": torch.cuda.empty_cache()
    restored=PeftModel.from_pretrained(base(),a.out/"adapter",is_trainable=False)
    replay,rpred=generate(restored,proc,a.data,test,device,dtype)
    replay_loss=loss_on(restored,proc,a.data,valid,device,dtype)
    gates={"adapter_updated":initial!=final,"base_frozen":unchanged,"finite_training":bool(torch.isfinite(torch.tensor(trace)).all()),"reload_exact_outputs":rpred==lpred,"reload_loss":abs(after-replay_loss)<0.02}
    report={"scope":"pretrained LoRA pipeline smoke; not human/native reconstruction","model":m["content_manifest_sha256"],"data":a.data_manifest_sha256,"source_sha256":sha(Path(__file__).read_bytes()),"device":a.device,"dtype":str(dtype),"trainable_parameters":count,"steps":a.steps,"validation_loss_before":before,"validation_loss_after":after,"validation_loss_reloaded":replay_loss,"baseline":btest,"adapted":learned,"reloaded":replay,"training_loss":trace,"gates":gates,"smoke_passed":all(gates.values()),"quality_passed":learned["valid_rate"]==1 and learned["voxel_iou"]>=0.85 and learned["voxel_iou"]>btest["voxel_iou"],"seconds":time.monotonic()-start}
    if a.device=="cuda":report["cuda_peak_allocated_bytes"]=torch.cuda.max_memory_allocated()
    write_json(a.out/"report.json",report);write_json(a.out/"predictions.json",{"baseline":bpred,"adapted":lpred,"reloaded":rpred})
    write_json(a.out/"candidate-manifest.json",m)
    (a.out/"LICENSE.base-model").write_bytes((model_dir/"LICENSE").read_bytes())
    print(json.dumps(report,indent=2))
    if not report["smoke_passed"]: raise SystemExit(2)
if __name__=="__main__":main()
