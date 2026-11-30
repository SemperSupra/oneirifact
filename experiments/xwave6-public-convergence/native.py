"""Run unchanged worker and checkpoint consumers on native hosted desktop OSes."""
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
GRAPH="3d1c7c1cb71fe52558c9d69c2ec7a4265bd17e56cca35656ff939911a6bbffa1"
PINS={"all":"61e3fe1118f69d0a12c5f66398be3cf706fb02734bddf36ab31de0fc16cdcab6","checked":"128f0cf32ddfae1b168d424170091adbe51dd8bbf2d6bdfa4cfb544ca47a74db"}

def digest(b):return hashlib.sha256(b).hexdigest()

def main():
    graph,out,source=Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]
    assert digest(graph.read_bytes())==GRAPH
    assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT).decode().strip()==source
    out.mkdir()
    commands=[]
    def run(label,args,cwd,timeout=100):
        try:
            p=subprocess.run([str(a) for a in args],cwd=cwd,capture_output=True,timeout=timeout)
            status,stdout,stderr=p.returncode,p.stdout,p.stderr
        except subprocess.TimeoutExpired as e:
            status,stdout,stderr=124,e.stdout or b"",e.stderr or b""
        (out/(label+".stdout")).write_bytes(stdout)
        (out/(label+".stderr")).write_bytes(stderr)
        commands.append({"label":label,"exit_code":status,"stdout_sha256":digest(stdout),"stderr_sha256":digest(stderr)})
        print(label,status,flush=True)
        return status
    run("go-version",["go","version"],ROOT)
    run("ledger-test",["go","test","-count=1","./..."],ROOT/"experiments/tier-matrix",180)
    run("ledger-vet",["go","vet","./..."],ROOT/"experiments/tier-matrix",100)
    results=[]
    for kind,folder,oracle in [
        ("worker","xwave4-lineage-worker","oracle.py"),
        ("checkpoint","xwave5-query-resume","verify.py"),
    ]:
        home=ROOT/"experiments"/folder
        exe=out/(kind+(".exe" if os.name=="nt" else ".bin"))
        build=run(kind+"-build",["go","build","-trimpath","-o",exe,"."],home,180)
        for mode in ("all","checked"):
            label=kind+"-"+mode
            if build:
                results.append({"case":label,"status":"BLOCKED_BUILD","exit_code":build});continue
            dest=out/label
            rc=run(label,[exe,"run",mode,graph,dest],home,90)
            if rc:
                results.append({"case":label,"status":"FAIL_RUNTIME","exit_code":rc});continue
            args=[sys.executable,home/oracle]
            if kind=="worker":args+=["verify"]
            args += [graph,dest,mode,source]
            rc=run(label+"-oracle",args,home,60)
            if rc:
                results.append({"case":label,"status":"FAIL_ORACLE","exit_code":rc});continue
            data=(dest/"queries.json").read_bytes()
            assert digest(data)==PINS[mode]
            results.append({"case":label,"status":"PASS","result_sha256":digest(data),"queries":72})
        if exe.exists():exe.unlink()
    success=all(x["exit_code"]==0 for x in commands) and all(x["status"]=="PASS" for x in results)
    receipt={"status":"PASS" if success else "FAIL","source_commit":source,"graph_sha256":GRAPH,"os":platform.platform(),"machine":platform.machine(),"python":platform.python_version(),"commands":commands,"cases":results,"scope":"actual native public hosted OS, frozen fixture, no product HIL or distributed acceptance"}
    (out/"portability-receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps(receipt,indent=2))
    if not success:sys.exit(1)
if __name__=="__main__":main()
