"""Verify exact additive union and all original qualified blobs."""
import ast
import json
import subprocess
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent

def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)

def tree(ref):
    out={}
    for raw in git("ls-tree","-r","-z",ref).split(b"\0"):
        if not raw:continue
        header,path=raw.split(b"\t",1)
        mode,kind,digest=header.decode().split()
        out[path.decode()]=(mode,kind,digest)
    return out

def main():
    output=Path(sys.argv[1]);expected_head=sys.argv[2]
    m=json.loads((HERE/"manifest.json").read_bytes())
    assert git("rev-parse","HEAD").decode().strip()==expected_head
    if subprocess.run(["git","cat-file","-e",m["base"]+"^{commit}"],cwd=ROOT).returncode:
        subprocess.run(["git","fetch","--no-tags","--depth=1","origin",m["base"]],cwd=ROOT,check=True)
    assert git("rev-parse",m["base"]+"^{tree}").decode().strip()==m["base_tree"]
    before,after=tree(m["base"]),tree(expected_head)
    expected={x["path"]:x["sha"] for x in m["qualified_blobs"]}
    assert len(expected)==22
    assert all(after.get(k)==v for k,v in before.items()),"preexisting source changed"
    assert set(after)-set(before)==set(expected)|set(m["new_paths"]),"unexpected path"
    for name,sha in expected.items():
        assert after[name]==("100644","blob",sha),name
    for name in [*expected,*m["new_paths"]]:
        if name.endswith(".py"):
            ast.parse(git("show",expected_head+":"+name),filename=name)
    for b in m["branches"]:
        for f in b["files"]:
            assert expected[f["path"]]==f["sha"]
    receipt={"status":"PASS","source_commit":expected_head,"base":m["base"],"preexisting_blobs_preserved":len(before),"original_qualified_blobs":len(expected),"new_qualification_paths":len(m["new_paths"]),"python_ast_checks":sum(x.endswith(".py") for x in [*expected,*m["new_paths"]]),"scope":"source union only; no release or runtime acceptance"}
    output.mkdir(parents=True,exist_ok=True)
    (output/"composite-receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
    print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
