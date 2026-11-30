"""Independent consumer of the frozen public synthetic bake-off outputs."""
import hashlib
import io
import json
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

import pyarrow
import pyarrow.parquet as pq

PRODUCER = "92d412d82a9196df2313cd6d5d286b5abf216033"
PINS = {
    "sqlite": (470038, "a64b77e07a774bf8f2c39d9c657550ce77fbed0e9d8a77554b7f9d74dd76b0e4"),
    "parquet": (257652, "121889d138a7717fbb97eeb22a8dd7f6b66a8b2e141803038e3a02f3c481c9e3"),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")) + "\n").encode()


def require_pin(raw, mode):
    if (len(raw), sha(raw)) != PINS[mode]:
        raise ValueError("frozen ZIP identity mismatch")


def load_zip(path, mode):
    raw = path.read_bytes()
    require_pin(raw, mode)
    z = zipfile.ZipFile(io.BytesIO(raw))
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist()))
    receipt = json.loads(z.read("receipt.json"))
    assert receipt["source_commit"] == PRODUCER and receipt["mode"] == mode and receipt["status"] == "PASS"
    count = 0
    for measured in receipt["measurements"]:
        for rep, row in zip("ab", measured["repetitions"], strict=True):
            for f in row["files"]:
                data = z.read(f'{measured["nodes"]}-{rep}/{f["name"]}')
                assert (len(data), sha(data)) == (f["bytes"], f["sha256"])
                count += 1
    return z, receipt, count


def read_parquet(z, prefix):
    nodes = pq.ParquetFile(pyarrow.BufferReader(z.read(prefix+"/nodes.parquet"))).read()
    edges = pq.ParquetFile(pyarrow.BufferReader(z.read(prefix+"/edges.parquet"))).read()
    assert nodes.schema.names == ["id","digest"] and edges.schema.names == ["child","parent"]
    assert all(c.null_count == 0 for t in (nodes,edges) for c in t.columns)
    return sorted((r["id"],r["digest"]) for r in nodes.to_pylist()), sorted((r["child"],r["parent"]) for r in edges.to_pylist())


def read_sqlite(z, prefix):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)/"fixture.db"
        p.write_bytes(z.read(prefix+"/lineage.sqlite"))
        db = sqlite3.connect(p.as_uri()+"?mode=ro",uri=True)
        try:
            assert db.execute("pragma integrity_check").fetchone() == ("ok",)
            return db.execute("select id,digest from nodes order by id").fetchall(), db.execute("select child,parent from edges order by child,parent").fetchall()
        finally:
            db.close()


def assert_source(nodes, edges, n, stable):
    expected_nodes = [(i,sha(json_bytes(["synthetic-object",i]))) for i in range(n)]
    expected_edges = set()
    for i in range(16,n):
        for p in (i-16,i-17 if i>16 else 0,i//2):
            expected_edges.add((i,p))
    if nodes != expected_nodes or edges != sorted(expected_edges):
        raise ValueError("source rows differ")
    assert sha(json_bytes([nodes,edges])) == stable["source_sha256"]
    answers=[]
    # Fixed-point set expansion, independent of the producer's queue and SQL.
    for key in sorted({0,15,n//4,n//2,3*n//4,n-1}):
        for down in (False,True):
            seen={key}
            while True:
                grown=seen | {c if down else p for c,p in edges if (p if down else c) in seen}
                if grown == seen:
                    break
                seen=grown
            answers.append([key,down,sorted(seen-{key})])
    assert sha(json_bytes(answers)) == stable["query_sha256"]
    return len(answers)


def rejected(fn):
    try:
        fn()
    except ValueError:
        return True
    raise AssertionError("negative was accepted")


def main():
    folder=Path(sys.argv[1])
    output=Path(sys.argv[2])
    sz,sr,sc=load_zip(folder/"sqlite.zip","sqlite")
    pz,pr,pc=load_zip(folder/"parquet.zip","parquet")
    assert sr["stable"] == pr["stable"] and (sc,pc)==(6,12)
    results=[]
    controls=0
    for mode in PINS:
        raw=(folder/(mode+".zip")).read_bytes()
        changed=raw[:-1]+bytes([raw[-1]^1])
        controls+=rejected(lambda: require_pin(changed,mode))
    for stable in sr["stable"]:
        n=stable["nodes"]
        for rep in "ab":
            prefix=f"{n}-{rep}"
            nodes,edges=read_parquet(pz,prefix)
            assert (nodes,edges)==read_sqlite(sz,prefix)
            queries=assert_source(nodes,edges,n,stable)
            results.append({"nodes":n,"edges":len(edges),"repeat":rep,"queries":queries,"source_sha256":stable["source_sha256"],"query_sha256":stable["query_sha256"]})
            controls+=rejected(lambda: assert_source(nodes,edges[:-1],n,stable))
    assert len(results)==6
    receipt={"schema":"synthetic-lineage-independent-readback/v1","status":"PASS","producer":PRODUCER,"consumer":sys.argv[3],"pyarrow":pyarrow.__version__,"sqlite":sqlite3.sqlite_version,"zip_pins":PINS,"verified_files":{"sqlite":sc,"parquet":pc},"negative_controls":controls,"results":results}
    output.write_bytes(json_bytes(receipt))
    print(json.dumps(receipt,indent=2))


if __name__ == "__main__":
    main()
