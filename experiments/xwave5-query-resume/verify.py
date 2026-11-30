"""Independent SQLite closure and checkpoint/journal readback."""
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

GRAPH="3d1c7c1cb71fe52558c9d69c2ec7a4265bd17e56cca35656ff939911a6bbffa1"
PINS={"all":"61e3fe1118f69d0a12c5f66398be3cf706fb02734bddf36ab31de0fc16cdcab6","checked":"128f0cf32ddfae1b168d424170091adbe51dd8bbf2d6bdfa4cfb544ca47a74db"}
CHECKED={"contains_verified_catalog","inventory_sha256_verified","source_lock_sha256_verified","scene_projection_verified","plan_families_projection_verified","glb_extras_source_pin_verified"}
def sha(x):return hashlib.sha256(x).hexdigest()
def enc(x):return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True)+"\n").encode()
def main():
    graph,directory=map(Path,sys.argv[1:3]);mode,source=sys.argv[3:]
    raw=graph.read_bytes();assert sha(raw)==GRAPH
    g=json.loads(raw)
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE edges(child TEXT,parent TEXT)")
        db.executemany("INSERT INTO edges VALUES(?,?)",((c,p) for c,p,r in g["edges"] if mode=="all" or r in CHECKED))
        expected=[]
        for key in sorted(n[0] for n in g["nodes"]):
            for reverse in (False,True):
                src,dst=("parent","child") if reverse else ("child","parent")
                rows=db.execute(f"WITH RECURSIVE walk(id) AS (SELECT {dst} FROM edges WHERE {src}=? UNION SELECT e.{dst} FROM edges e JOIN walk w ON e.{src}=w.id) SELECT id FROM walk ORDER BY id",(key,)).fetchall()
                expected.append([key,reverse,[r[0] for r in rows]])
    receipt=json.loads((directory/"worker-receipt.json").read_bytes())
    cpraw=(directory/"checkpoint.json").read_bytes();cp=json.loads(cpraw)
    suffix=json.loads((directory/"suffix.json").read_bytes())
    cut=17 if mode=="all" else 31
    assert receipt["status"]=="PASS" and receipt["checkpoint_sha256"]==sha(cpraw)
    assert cp["source_sha256"]==GRAPH and cp["mode"]==mode and cp["job"]=="query" and cp["lease_epoch"]==1 and cp["next_query"]==cut
    assert cp["rows"]==expected[:cut] and suffix==expected[cut:]
    assert len(suffix)==receipt["resumed_queries"]==72-cut and receipt["prefix_queries"]==cut
    output=(directory/"queries.json").read_bytes()
    assert output==enc(expected) and sha(output)==PINS[mode]==receipt["result_sha256"]
    assert json.loads((directory/"cancelled-prefix.json").read_bytes())==expected[:3]
    journal=directory/"journal";prev="";snaps=sorted(journal.glob("snapshot-*.json"))
    for i,path in enumerate(snaps,1):
        row=json.loads(path.read_bytes());assert row["revision"]==i and row["prev_sha256"]==prev
        prev=row["sha256"];row["sha256"]=""
        assert sha(json.dumps(row,separators=(",",":"),ensure_ascii=True).encode())==prev
    assert len(snaps)==receipt["journal_revision"]==7
    jobs={j["id"]:j for j in row["jobs"]}
    assert jobs["query"]["operation"]=="lineage-resume-"+mode and jobs["query"]["state"]=="COMPLETE" and jobs["query"]["lease_epoch"]==2
    assert jobs["query"]["output_sha256"]==sha(output) and jobs["cancel"]["state"]=="CANCELLED" and not jobs["cancel"].get("output_sha256")
    assert (journal/"objects"/GRAPH).read_bytes()==raw and (journal/"objects"/sha(output)).read_bytes()==output
    report={"status":"PASS","source_commit":source,"mode":mode,"graph_sha256":GRAPH,"checkpoint_sha256":sha(cpraw),"result_sha256":sha(output),"prefix_queries":cut,"resumed_queries":len(suffix),"cancelled_queries":3,"verified_queries":72,"journal_snapshots":len(snaps),"controls":receipt["controls"],"scope":"checkpoint at completed query boundary; no parent crash or distributed authority"}
    (directory/"independent-receipt.json").write_bytes(enc(report));print(json.dumps(report,indent=2))
if __name__=="__main__":main()
