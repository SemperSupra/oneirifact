"""Original synthetic lineage storage experiment. No product or private inputs."""
import argparse
import hashlib
import json
import platform
import sqlite3
import time
from collections import deque
from pathlib import Path


def encode(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fixture(n):
    nodes = [(i, sha(encode(["synthetic-object", i]))) for i in range(n)]
    edges = sorted({(i, p) for i in range(16, n) for p in (i-16, max(0, i-17), i//2) if p < i})
    return nodes, edges


def validate(nodes, edges, expected):
    if sha(encode([nodes, edges])) != expected:
        raise ValueError("source digest")
    ids = {n[0] for n in nodes}
    if len(ids) != len(nodes) or len(set(edges)) != len(edges):
        raise ValueError("duplicate identity")
    if any(d != sha(encode(["synthetic-object", i])) for i, d in nodes):
        raise ValueError("object digest")
    if any(c not in ids or p not in ids for c, p in edges):
        raise ValueError("dangling edge")
    # Synthetic corpus has an explicitly declared topological order.
    if any(c <= p for c, p in edges):
        raise ValueError("non-topological edge")


def controls():
    nodes, edges = fixture(32)
    bads = [
        (nodes, edges, "0"*64),
        (nodes+nodes[:1], edges, None),
        ([(0, "0"*64)]+nodes[1:], edges, None),
        (nodes, edges+[(31, 999)], None),
        (nodes, edges+[(0, 31)], None),
        (nodes, edges+edges[:1], None),
    ]
    for ns, es, pin in bads:
        try:
            validate(ns, es, pin or sha(encode([ns, es])))
        except ValueError:
            continue
        raise AssertionError("negative was admitted")
    return len(bads)


def expected_reach(edges, key, down):
    adjacent = {}
    for child, parent in edges:
        a, b = (parent, child) if down else (child, parent)
        adjacent.setdefault(a, []).append(b)
    pending, seen = deque(adjacent.get(key, [])), set()
    while pending:
        i = pending.popleft()
        if i not in seen:
            seen.add(i)
            pending.extend(adjacent.get(i, []))
    return sorted(seen)


def query(db, key, down):
    src, dst = ("parent", "child") if down else ("child", "parent")
    sql = f"WITH RECURSIVE walk(id) AS (SELECT {dst} FROM edges WHERE {src}=? UNION SELECT e.{dst} FROM edges e JOIN walk w ON e.{src}=w.id) SELECT id FROM walk ORDER BY id"
    return [r[0] for r in db.execute(sql, (key,)).fetchall()]


def populate(db, nodes, edges):
    db.execute("CREATE TABLE nodes(id INTEGER PRIMARY KEY,digest VARCHAR NOT NULL)")
    db.execute("CREATE TABLE edges(child INTEGER NOT NULL,parent INTEGER NOT NULL,PRIMARY KEY(child,parent))")
    db.executemany("INSERT INTO nodes VALUES (?,?)", nodes)
    db.executemany("INSERT INTO edges VALUES (?,?)", edges)


def quote(path):
    return "'" + str(path).replace("'", "''") + "'"


def connect_duck():
    import duckdb
    return duckdb.connect(":memory:", config={"threads": "1", "autoload_known_extensions": "false", "autoinstall_known_extensions": "false"})


def build(mode, folder, nodes, edges):
    folder.mkdir()
    if mode == "sqlite":
        path = folder / "lineage.sqlite"
        with sqlite3.connect(path) as db:
            populate(db, nodes, edges)
            db.execute("CREATE INDEX edges_parent ON edges(parent)")
        db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        return db, [path]
    db = connect_duck()
    populate(db, nodes, edges)
    paths = [folder / (name+".parquet") for name in ("nodes", "edges")]
    for name, path, order in zip(("nodes", "edges"), paths, ("id", "child,parent")):
        db.execute(f"COPY (SELECT * FROM {name} ORDER BY {order}) TO {quote(path)} (FORMAT PARQUET, COMPRESSION ZSTD)")
    db.close()
    reopened = connect_duck()
    for name, path in zip(("nodes", "edges"), paths):
        reopened.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet({quote(path)})")
    return reopened, paths


def one(mode, folder, n):
    nodes, edges = fixture(n)
    source = encode([nodes, edges])
    pin = sha(source)
    validate(nodes, edges, pin)
    t = time.perf_counter_ns()
    db, paths = build(mode, folder, nodes, edges)
    build_ns = time.perf_counter_ns()-t
    assert db.execute("SELECT * FROM nodes ORDER BY id").fetchall() == nodes
    assert db.execute("SELECT * FROM edges ORDER BY child,parent").fetchall() == edges
    answers, timings = [], []
    for key in sorted({0, 15, n//4, n//2, 3*n//4, n-1}):
        for down in (False, True):
            t = time.perf_counter_ns()
            actual = query(db, key, down)
            timings.append(time.perf_counter_ns()-t)
            assert actual == expected_reach(edges, key, down)
            answers.append([key, down, actual])
    db.close()
    stable = {"nodes":n,"edges":len(edges),"source_sha256":pin,"queries":len(answers),"query_sha256":sha(encode(answers))}
    files = [{"name":p.name,"bytes":p.stat().st_size,"sha256":sha(p.read_bytes())} for p in paths]
    return stable, {"build_ns":build_ns,"query_ns":timings,"files":files}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("sqlite","parquet"))
    ap.add_argument("output", type=Path)
    ap.add_argument("--source", required=True)
    args = ap.parse_args()
    args.output.mkdir(parents=True)
    stable, samples = [], []
    for n in (128,512,2048):
        a, ma = one(args.mode, args.output/f"{n}-a", n)
        b, mb = one(args.mode, args.output/f"{n}-b", n)
        assert a == b
        stable.append(a)
        samples.append({"nodes":n,"repetitions":[ma,mb]})
    result = {"schema":"synthetic-lineage-bakeoff/v1","status":"PASS","negative_controls":controls(),"mode":args.mode,"source_commit":args.source,"python":platform.python_version(),"sqlite":sqlite3.sqlite_version,"stable":stable,"measurements":samples}
    if args.mode == "parquet":
        import duckdb
        result["duckdb"] = duckdb.__version__
    (args.output/"receipt.json").write_bytes(encode(result))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
