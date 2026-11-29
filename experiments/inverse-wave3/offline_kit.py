"""Bounded offline depth execution kit; original/source-safe research only.
Lock records exact observed wheel bytes, not an independent publisher security
attestation. No cache, weight or third-party binary redistribution in output.
"""
import argparse,hashlib,json,os,platform,re,signal,subprocess,sys,time,zipfile
from pathlib import Path
from email.parser import BytesParser
PIN="3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70"
MODEL={
 "model.safetensors":PIN,
 "config.json":"c56698d3643dde1f83ea2212759e6b31a22b8f827246a36dd007ee8a22b3ff75",
 "preprocessor_config.json":"d41175c0d889477ca8fc67191e540faef14baf6275157b3fdecf78469e6bbf84",
 "README.md":"319566441daaac0c5ed83e75a8fd19bae0863f3275e23f147c06fe0906edf6fb"}
ARCHIVE="cbde6aaf71cbb3b931260aeb13e226677e75d6cf4138e7551fdc2c1aa463b41a"
def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False)+"\n")
def canon(n):return re.sub(r"[-_.]+","-",n).lower()
def regular(p):
    return p.is_file() and not p.is_symlink()
def verify_model(root):
    if root.is_symlink():raise ValueError("symlink cache directory")
    for n,h in MODEL.items():
        p=root/n
        if not regular(p) or sha(p)!=h:raise ValueError("model cache mismatch: "+n)
    if (root/"model.safetensors").stat().st_size!=99173660:raise ValueError("weight size mismatch")
def lock_wheels(wheels,out,expected):
    wanted={}
    for row in expected.read_text().splitlines():
        if not row.strip():continue
        n,v=row.split("==",1);wanted[canon(n)]=v
    got={}
    for p in sorted(wheels.iterdir()):
        if p.suffix!=".whl" or not regular(p):raise ValueError("wheel-only cache required")
        with zipfile.ZipFile(p) as z:
            names=[n for n in z.namelist() if n.count("/")==1 and n.endswith(".dist-info/METADATA")]
            if len(names)!=1:raise ValueError("wheel root metadata invalid: "+p.name+" candidates="+repr(names))
            info=BytesParser().parsebytes(z.read(names[0]))
        n,v=canon(info["Name"]),info["Version"]
        if n in got or wanted.get(n)!=v:raise ValueError("unexpected/duplicate dependency "+n+" "+v)
        got[n]={"name":n,"version":v,"file":p.name,"sha256":sha(p),"bytes":p.stat().st_size}
    assert set(got)==set(wanted),(set(wanted)-set(got),set(got)-set(wanted))
    rows=list(got.values())
    dump(out/"wheel-lock.json",{"schema":"oneirifact.research-wheel-lock/v1","platform":platform.platform(),"arch":platform.machine(),"python":platform.python_version(),"wheels":rows})
    (out/"requirements-hashed.txt").write_text("".join(r["name"]+"=="+r["version"]+" --hash=sha256:"+r["sha256"]+"\n" for r in rows))
    return rows
def verify_wheels(wheels,lock):
    rows=json.loads(lock.read_text())["wheels"]
    assert {p.name for p in wheels.iterdir()}=={r["file"] for r in rows}
    for r in rows:
        p=wheels/r["file"]
        if not regular(p) or p.stat().st_size!=r["bytes"] or sha(p)!=r["sha256"]:raise ValueError("wheel cache mismatch: "+r["file"])
def bounded(args,timeout,env=None):
    t=time.monotonic()
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,start_new_session=True,env=env) as child:
        try:
            log,_=child.communicate(timeout=timeout)
            return {"returncode":child.returncode,"elapsed_s":time.monotonic()-t,"timeout":False,"log":log[-12000:]}
        except subprocess.TimeoutExpired:
            os.killpg(child.pid,signal.SIGKILL);log,_=child.communicate()
            return {"returncode":child.returncode,"elapsed_s":time.monotonic()-t,"timeout":True,"log":log[-12000:]}
def worker(root,archive,out):
    import numpy as np
    import torch
    from PIL import Image
    from transformers import AutoImageProcessor,AutoModelForDepthEstimation
    verify_model(root)
    assert sha(archive)==ARCHIVE
    assert os.environ.get("HF_HUB_OFFLINE")=="1" and os.environ.get("TRANSFORMERS_OFFLINE")=="1"
    torch.set_num_threads(2);torch.manual_seed(29)
    import io
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        rgb=Image.open(io.BytesIO(z.read("compound/input.png"))).convert("RGB")
        data=np.load(io.BytesIO(z.read("compound/depth.npz")))
    proc=AutoImageProcessor.from_pretrained(root,local_files_only=True)
    model=AutoModelForDepthEstimation.from_pretrained(root,local_files_only=True,use_safetensors=True).eval()
    with torch.inference_mode():
        p=model(**proc(images=rgb,return_tensors="pt")).predicted_depth
        pred=torch.nn.functional.interpolate(p[:,None],size=(256,256),mode="bicubic",align_corners=False)[0,0].cpu().numpy()
    ref=data["relative"];anchor=data["anchor"];gt=data["reference"];held=data["mask"]&~anchor
    coef=np.linalg.lstsq(np.column_stack([pred[anchor],np.ones(anchor.sum())]),1/gt[anchor],rcond=None)[0]
    inv=coef[0]*pred+coef[1];valid=held&(inv>1e-6)
    rel=float(np.mean(np.abs(pred-ref))/max(1e-9,np.mean(np.abs(ref))))
    error=float(np.mean(np.abs(1/inv[valid]-gt[valid])/gt[valid])) if valid.any() else None
    ok=bool(np.isfinite(pred).all() and rel<=.002 and coef[0]>0 and valid.sum()==held.sum() and error is not None and error<=.05)
    np.savez_compressed(out/"offline-depth.npz",relative=pred,reference_relative=ref)
    dump(out/"offline-smoke.json",{"device":"cpu","torch":torch.__version__,"relative_prediction_normalized_mae":rel,"held_absrel":error,"held_coverage":float(valid.sum()/held.sum()),"screen":ok})
    if not ok:raise RuntimeError("offline replay quality screen held")
def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["qualify","worker","verify"]);p.add_argument("model",type=Path);p.add_argument("archive",type=Path);p.add_argument("out",type=Path);p.add_argument("--wheels",type=Path);p.add_argument("--expected",type=Path);p.add_argument("--offline-python",type=Path);a=p.parse_args()
    if a.mode=="worker":worker(a.model,a.archive,a.out);return
    if a.mode=="verify":
        verify_model(a.model);verify_wheels(a.wheels,a.out/"wheel-lock.json");return
    a.out.mkdir(parents=True,exist_ok=True);start=time.monotonic()
    verify_model(a.model);assert sha(a.archive)==ARCHIVE
    rows=lock_wheels(a.wheels,a.out,a.expected);verify_wheels(a.wheels,a.out/"wheel-lock.json")
    dump(a.out/"model-lock.json",{"revision":"5426e4f0f36572d16453bbda7a8389317b1bef99","sha256":MODEL,"scope":"Depth Anything V2 Small only, Apache 2.0; observed previous exact config digests"})
    # Negative controls on cache bytes and missing/extra files. Restore every
    # modified file in finally blocks; never mutate admitted upstream source.
    checks={}
    conf=a.model/"config.json";b=conf.read_bytes()
    try:
        conf.write_bytes(b+b"\n")
        try:verify_model(a.model);checks["config_tamper_rejected"]=False
        except ValueError:checks["config_tamper_rejected"]=True
    finally:conf.write_bytes(b)
    weight=a.model/"model.safetensors";withheld=weight.with_suffix(".held")
    weight.rename(withheld)
    try:
        try:verify_model(a.model);checks["missing_weight_rejected"]=False
        except ValueError:checks["missing_weight_rejected"]=True
    finally:withheld.rename(weight)
    smallest=min(rows,key=lambda r:r["bytes"]);wp=a.wheels/smallest["file"];b=wp.read_bytes()
    try:
        wp.write_bytes(b[:-1]+bytes([b[-1]^1]))
        try:verify_wheels(a.wheels,a.out/"wheel-lock.json");checks["wheel_tamper_rejected"]=False
        except ValueError:checks["wheel_tamper_rejected"]=True
    finally:wp.write_bytes(b)
    verify_model(a.model);verify_wheels(a.wheels,a.out/"wheel-lock.json")
    env=os.environ.copy();env.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",PIP_NO_INDEX="1",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="2")
    install=bounded([str(a.offline_python),"-m","pip","install","--no-index","--find-links",str(a.wheels),"--require-hashes","-r",str(a.out/"requirements-hashed.txt")],150,env)
    dump(a.out/"install-receipt.json",install);assert install["returncode"]==0 and not install["timeout"]
    check=bounded([str(a.offline_python),"-m","pip","check"],30,env);assert check["returncode"]==0
    freeze=bounded([str(a.offline_python),"-m","pip","freeze"],30,env);assert freeze["returncode"]==0
    (a.out/"offline-environment.txt").write_text(freeze["log"])
    timeout=bounded([str(a.offline_python),"-c","import time;time.sleep(60)"],.4,env)
    checks["timeout_killed_and_reaped"]=bool(timeout["timeout"] and timeout["returncode"]<0)
    smoke=bounded([str(a.offline_python),str(Path(__file__).resolve()),"worker",str(a.model),str(a.archive),str(a.out)],120,env)
    dump(a.out/"worker-receipt.json",smoke)
    checks["offline_model_replay"]=bool(smoke["returncode"]==0 and not smoke["timeout"])
    result={"scope":"Linux x86_64 CPython 3.12 CPU depth kit; wheel bytes verified, no-index installation and local-only model load; not OS network sandbox, local machine, CUDA/MPS or private input acceptance","checks":checks,"wheel_count":len(rows),"wheel_bytes":sum(x["bytes"] for x in rows),"model_bytes":99173660,"platform":platform.platform(),"elapsed_s":time.monotonic()-start,"pip_check":check,"timeout":timeout,"native_admission":False}
    dump(a.out/"receipt.json",result);print("OFFLINE_KIT",json.dumps(result),flush=True);assert all(checks.values())
if __name__=="__main__":main()
