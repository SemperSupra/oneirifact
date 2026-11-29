"""Local preflight / exact offline-cache verifier. No network or device fallback.
A preflight PASS is dependency readiness, not local inference qualification."""
import argparse,hashlib,json,os,platform,shutil,sys
from pathlib import Path
PINS={"sam2":("7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69",156008466),"depth-small":("3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70",99173660)}
def verify(p,pin,size):
    if not p.is_file():return False
    if p.stat().st_size!=size:return False
    h=hashlib.sha256()
    with p.open("rb") as f:
        for c in iter(lambda:f.read(1024*1024),b""):h.update(c)
    return h.hexdigest()==pin
def main():
    p=argparse.ArgumentParser();p.add_argument("--cache",type=Path,required=True);p.add_argument("--model",choices=PINS,required=True);p.add_argument("--device",choices=["cpu","mps","cuda"],required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    pin,size=PINS[a.model];file=a.cache/pin/("sam2.1_hiera_tiny.pt" if a.model=="sam2" else "model.safetensors")
    report={"schema":"oneirifact.research-offline-preflight/v1","model":a.model,"device_requested":a.device,"host":{"os":platform.system(),"arch":platform.machine(),"python":platform.python_version()},"model_sha256":pin,"exact_cache_match":verify(file,pin,size),"cache_file":str(file),"offline":True,"native_admission":False}
    try:
        import torch
        report["torch"]=torch.__version__;report["mps_available"]=bool(torch.backends.mps.is_available());report["cuda_available"]=bool(torch.cuda.is_available())
        report["backend_available"]=a.device=="cpu" or (a.device=="mps" and report["mps_available"] and os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK")=="0") or (a.device=="cuda" and report["cuda_available"])
        if a.device=="cuda" and report["cuda_available"]:
            report["cuda_devices"]=[{"id":i,"name":torch.cuda.get_device_name(i),"total_memory":torch.cuda.get_device_properties(i).total_memory} for i in range(torch.cuda.device_count())]
    except ImportError:
        report["backend_available"]=False
    if a.model=="depth-small":
        report["config_present"]=all((file.parent/k).is_file() for k in ("config.json","preprocessor_config.json"))
    else:report["config_present"]=True
    report["free_disk_bytes"]=shutil.disk_usage(a.cache if a.cache.exists() else a.cache.parent).free
    report["status"]="PASS_PREFLIGHT_ONLY" if report["exact_cache_match"] and report["backend_available"] and report["config_present"] else "HELD"
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,indent=2));print(json.dumps(report));sys.exit(0 if report["status"].startswith("PASS") else 2)
if __name__=="__main__":main()
