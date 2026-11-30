"""Qualify the integrated worker and checkpoint from the durable public release, not Actions artifacts."""
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = json.loads(Path(__file__).with_name("manifest.json").read_bytes())
P = MANIFEST["results"]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    release, out, head = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
    out.mkdir()
    assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip() == head
    for path, pin in MANIFEST["source_blobs"].items():
        assert subprocess.check_output(["git", "rev-parse", "HEAD:"+path], cwd=ROOT).decode().strip() == pin, path
        # Independently check worktree bytes, accounting for Windows checkout newline conversion.
        actual = (ROOT/path).read_bytes()
        def gitblob(data):
            return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
        assert pin in (gitblob(actual), gitblob(actual.replace(b"\r\n",b"\n"))), path
    commands = []
    def run(label, args, cwd=ROOT, timeout=180, expected=0):
        proc = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, timeout=timeout)
        (out/(label+".stdout")).write_bytes(proc.stdout)
        (out/(label+".stderr")).write_bytes(proc.stderr)
        commands.append({"label":label,"exit":proc.returncode,"stdout_sha256":hashlib.sha256(proc.stdout).hexdigest(),"stderr_sha256":hashlib.sha256(proc.stderr).hexdigest()})
        print(label, proc.returncode, flush=True)
        if expected == 0:
            assert proc.returncode == 0, (label,proc.returncode,proc.stderr[-3000:])
        else:
            assert proc.returncode != 0, label
        return proc
    restore = ROOT/"experiments/xwave6-release-worker-continuity/restore.py"
    builder = ROOT/"experiments/xwave3-construction-lineage/lineage.py"
    changed = out/"mutated.zip"
    changed.write_bytes(release.read_bytes()+b"x")
    rejected = out/"rejected.json"
    bad = run("reject-changed-release",[sys.executable,restore,builder,changed,rejected],expected=1)
    assert b"ValueError: archive pin" in bad.stderr and not rejected.exists()
    changed.unlink()
    graph = out/"graph.json"
    run("restore-exact-graph",[sys.executable,restore,builder,release,graph])
    assert digest(graph) == MANIFEST["graph_sha256"]
    g = json.loads(graph.read_bytes())
    assert len(g["nodes"]) == 36 and len(g["edges"]) == 70
    worker = ROOT/"experiments/xwave4-lineage-worker"
    exe = out.parent/("xwave7-worker.exe" if os.name=="nt" else "xwave7-worker")
    run("worker-vet",["go","vet","./..."],worker)
    run("worker-build",["go","build","-trimpath","-o",exe,"."],worker)
    for mode in ("all","checked"):
        dest = out/("worker-"+mode)
        run("worker-"+mode,[exe,"run",mode,graph,dest],worker)
        run("independent-worker-"+mode,[sys.executable,worker/"oracle.py","verify",graph,dest,mode,head],worker)
        assert digest(dest/"queries.json") == P[mode]
    exe.unlink()
    assert not exe.exists()
    recovery = out/"checkpoint"
    run("strict-or-scoped-recovery",[sys.executable,ROOT/"experiments/xwave6-windows-process-recovery/verify.py",graph,recovery,head],timeout=480)
    receipt = json.loads((recovery/"receipt.json").read_bytes())
    assert receipt["source_commit"] == head and receipt["executable_cleanup"] == "PASS"
    assert len(receipt["cases"]) == 2
    for case in receipt["cases"]:
        assert case["result_sha256"] == P[case["mode"]]
        assert case["process_interruption"] == "PASS"
        if os.name=="nt":
            assert case["strict_directory_sync"]=="HELD" and case["strict_no_result"]
        else:
            assert case["strict_directory_sync"]=="PASS" and case["inapplicable_opt_in_rejected"]
    final = {"status":"PASS_SCOPED_NATIVE_LINEAGE","source_commit":head,"platform":platform.platform(),"graph_sha256":digest(graph),"source_blobs":len(MANIFEST["source_blobs"]),"worker_result_sha256":P,"checkpoint_cases":receipt["cases"],"commands":commands,"scope":MANIFEST["scope"]}
    (out/"receipt.json").write_text(json.dumps(final,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps(final,indent=2))
if __name__=="__main__":
    main()
