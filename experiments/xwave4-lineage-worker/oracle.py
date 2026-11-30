"""Independent fixed-point oracle and immutable archive admission."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ZIP = "b8096018458bc608f8ea579bd97cf55805c7e9d52b290920ff6cc5d8f65b2181"
GRAPH = "3d1c7c1cb71fe52558c9d69c2ec7a4265bd17e56cca35656ff939911a6bbffa1"
ALL = "61e3fe1118f69d0a12c5f66398be3cf706fb02734bddf36ab31de0fc16cdcab6"
CHECKED = {
    "contains_verified_catalog", "inventory_sha256_verified",
    "source_lock_sha256_verified", "scene_projection_verified",
    "plan_families_projection_verified", "glb_extras_source_pin_verified",
}

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def encode(v):
    return (json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=True)+"\n").encode()

def extract(archive, dest):
    raw = archive.read_bytes()
    assert len(raw)==13857 and sha(raw)==ZIP
    with zipfile.ZipFile(archive) as z:
        assert len(z.infolist())==5 and len(set(z.namelist()))==5
        assert z.testzip() is None
        graph=z.read("graph.json")
        receipt=json.loads(z.read("receipt.json"))
        assert receipt["source_commit"]=="82118d4380c8e24bd4db608820d38b7248fa16d2"
        assert receipt["graph_sha256"]==GRAPH and receipt["query_sha256"]==ALL
        assert sha(graph)==GRAPH
        for name, meta in receipt["artifact_files"].items():
            raw=z.read(name)
            assert len(raw)==meta["bytes"] and sha(raw)==meta["sha256"]
    with dest.open("xb") as f:
        f.write(graph)

def oracle(g, mode):
    ids=sorted(n[0] for n in g["nodes"])
    assert len(ids)==len(set(ids))==36 and len(g["edges"])==70
    edges=[(c,p) for c,p,rel in g["edges"] if mode=="all" or rel in CHECKED]
    result=[]
    for key in ids:
        for reverse in (False,True):
            pairs=[(b,a) if reverse else (a,b) for a,b in edges]
            reached={key}
            for _ in ids:
                expanded=reached|{b for a,b in pairs if a in reached}
                if expanded==reached: break
                reached=expanded
            result.append([key,reverse,sorted(reached-{key})])
    return result

def verify(graph, directory, mode, source):
    raw=graph.read_bytes()
    assert sha(raw)==GRAPH
    g=json.loads(raw)
    expected=encode(oracle(g,mode))
    actual=(directory/"queries.json").read_bytes()
    assert expected==actual
    if mode=="all": assert sha(actual)==ALL
    if mode=="checked":
        inclusive=oracle(g,"all")
        restricted=json.loads(actual)
        assert all(set(b[2])<=set(a[2]) and a[:2]==b[:2] for a,b in zip(inclusive,restricted))
        assert any(a!=b for a,b in zip(inclusive,restricted))
    receipt=json.loads((directory/"worker-receipt.json").read_bytes())
    assert receipt["status"]=="PASS" and receipt["source_sha256"]==GRAPH and receipt["result_sha256"]==sha(actual) and receipt["mode"]==mode
    journal=directory/"journal"
    snaps=sorted(journal.glob("snapshot-*.json"))
    prev=""
    for i,s in enumerate(snaps,1):
        row=json.loads(s.read_bytes())
        assert row["revision"]==i and row["prev_sha256"]==prev
        prev=row["sha256"]
        row["sha256"]=""
        assert sha(json.dumps(row,separators=(",",":"),ensure_ascii=True).encode())==prev
    assert len(snaps)==receipt["journal_revision"]
    jobs={j["id"]:j for j in row["jobs"]}
    assert jobs["query"]["operation"]=="lineage-"+mode and jobs["query"]["state"]=="COMPLETE"
    assert jobs["query"]["output_sha256"]==sha(actual) and jobs["query"]["lease_epoch"]==2
    assert jobs["cancel"]["state"]=="CANCELLED" and not jobs["cancel"].get("output_sha256")
    assert (journal/"objects"/GRAPH).read_bytes()==raw
    assert (journal/"objects"/sha(actual)).read_bytes()==actual
    report={"status":"PASS","source_commit":source,"mode":mode,"graph_sha256":GRAPH,"result_sha256":sha(actual),"queries":72,"journal_snapshots":len(snaps),"reachable_pairs":sum(len(x[2]) for x in json.loads(actual)),"included_edges":sum(mode=="all" or rel in CHECKED for _,_,rel in g["edges"]),"controls":receipt["controls"],"scope":"verified edge labels are metadata verification, not causality; caller policy not authentication"}
    (directory/"independent-receipt.json").write_bytes(encode(report))
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    if sys.argv[1]=="extract":
        extract(Path(sys.argv[2]),Path(sys.argv[3]))
    elif sys.argv[1]=="verify":
        verify(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],sys.argv[5])
    else: raise ValueError("command")
