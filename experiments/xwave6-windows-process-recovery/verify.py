"""Strict-vs-explicit process-only Windows recovery; preserve all acceptance negatives."""
import hashlib,json,os,platform,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 graph,out,head=Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]
 assert sha(graph.read_bytes())=="3d1c7c1cb71fe52558c9d69c2ec7a4265bd17e56cca35656ff939911a6bbffa1"
 assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT).decode().strip()==head
 out.mkdir()
 home=ROOT/"experiments/xwave5-query-resume"
 exe=out.parent/("checkpoint-portable.exe" if os.name=="nt" else "checkpoint-portable")
 commands=[];cases=[]
 def run(label,args,timeout=150):
  try:
   p=subprocess.run([str(x) for x in args],cwd=home,capture_output=True,timeout=timeout)
   rc,stdout,stderr=p.returncode,p.stdout,p.stderr
  except subprocess.TimeoutExpired as e:
   rc,stdout,stderr=124,e.stdout or b"",e.stderr or b""
  (out/(label+".stdout")).write_bytes(stdout);(out/(label+".stderr")).write_bytes(stderr)
  commands.append({"label":label,"exit_code":rc,"stdout_sha256":sha(stdout),"stderr_sha256":sha(stderr)})
  print(label,rc,flush=True)
  return rc,stdout,stderr
 assert run("go-vet",["go","vet","./..."])[0]==0
 assert run("build",["go","build","-trimpath","-o",exe,"."])[0]==0
 for mode in ("all","checked"):
  strict=out/("strict-"+mode)
  rc,_,err=run("strict-"+mode,[exe,"run",mode,graph,strict])
  if os.name=="nt":
   assert rc!=0 and rc!=124 and b"DIRECTORY_SYNC_REQUIRED" in err and not (strict/"queries.json").exists()
   snap=sorted((strict/"journal").glob("snapshot-*.json"))
   jobs={j["id"]:j for j in json.loads(snap[-1].read_bytes())["jobs"]}
   assert jobs["query"]["state"]=="RUNNING" and jobs["query"]["lease_epoch"]==1 and not jobs["query"].get("output_sha256")
   cases.append({"mode":mode,"strict_directory_sync":"HELD","strict_exit":rc,"strict_no_result":True})
   dest=out/("process-only-"+mode)
   assert run("process-only-"+mode,[exe,"run-process-only",mode,graph,dest])[0]==0
   assert run("oracle-"+mode,[sys.executable,home/"verify.py",graph,dest,mode,head])[0]==0
   report=json.loads((dest/"worker-receipt.json").read_bytes())
   assert report["directory_sync"]=="FILE_SYNC_LINK_READBACK_DIRECTORY_SYNC_DENIED"
   assert report["strict_directory_sync_gate"]=="HELD" and report["requested_process_only"] is True
   cases[-1]["process_interruption"]="PASS"
   cases[-1]["result_sha256"]=report["result_sha256"]
  else:
   assert rc==0
   assert run("oracle-"+mode,[sys.executable,home/"verify.py",graph,strict,mode,head])[0]==0
   report=json.loads((strict/"worker-receipt.json").read_bytes())
   assert report["directory_sync"]=="FILE_AND_DIRECTORY_SYNC"
   assert report["strict_directory_sync_gate"]=="PASS" and report["requested_process_only"] is False
   rejected=out/("unsupported-process-only-"+mode)
   rc,_,err=run("deny-process-only-"+mode,[exe,"run-process-only",mode,graph,rejected])
   assert rc!=0 and b"PROCESS_ONLY_WINDOWS_REQUIRED" in err and not rejected.exists()
   cases.append({"mode":mode,"strict_directory_sync":"PASS","process_interruption":"PASS","result_sha256":report["result_sha256"],"inapplicable_opt_in_rejected":True})
 # Windows denies deleting a still-running executable. Require successful unlink, not a hidden cleanup error.
 exe.unlink()
 assert not exe.exists()
 receipt={"status":"PASS_SCOPED_PROCESS_INTERRUPTION","source_commit":head,"os":platform.platform(),"machine":platform.machine(),"cases":cases,"commands":commands,"executable_cleanup":"PASS","scope":"trusted controlling parent; no power-loss or parent-crash guarantee; Windows strict directory sync explicitly held"}
 (out/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8")
 print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
