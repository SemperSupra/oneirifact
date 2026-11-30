"""Independent public construction pack consumer; no producer or product mutations."""
import argparse
import copy
import hashlib
import json
import re
import sqlite3
import struct
import zipfile
from pathlib import Path
from graphlib import TopologicalSorter, CycleError

PACK_SHA = "8c478e069122d2536165c6aa4ff02b29fbf95ae63e3b0762805d6a8ff9a28571"
PACK_BYTES = 10286696
CASES = {"brick_bridge", "log_cabin", "rod_hub_frame"}
ROOT = Path(__file__).resolve().parents[2]


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def encode(v):
    return (json.dumps(v, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))+"\n").encode()


def unique(pairs):
    d = {}
    for key, value in pairs:
        require(key not in d, "duplicate JSON field")
        d[key] = value
    return d


def load(b):
    return json.loads(b, object_pairs_hook=unique)


def read_pack(path):
    raw = path.read_bytes()
    require(len(raw) == PACK_BYTES and sha(raw) == PACK_SHA, "archive pin")
    lock = load((ROOT/"gallery/construction-release-lock.json").read_bytes())
    require(lock["sha256"] == PACK_SHA and lock["bytes"] == PACK_BYTES, "release lock")
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        require(len(infos) == lock["files"] and sum(i.file_size for i in infos) == lock["unpacked_bytes"], "archive limits")
        require(len({i.filename for i in infos}) == len(infos), "duplicate archive name")
        require(all(re.fullmatch(r"[-a-z0-9_]+\.(json|png|glb)", i.filename) and not i.is_dir() and (i.external_attr >> 16) & 0o170000 in (0, 0o100000) for i in infos), "archive member scope")
        require(z.testzip() is None, "CRC")
        files = {i.filename: z.read(i) for i in infos}
    require(sha(files["catalog.json"]) == lock["catalog_sha256"], "catalog digest")
    cat = load(files["catalog.json"])
    validate_members(files, cat)
    return raw, files, cat


def validate_members(files, cat):
    require(cat["schema"] == "oneirifact.construction-browser-catalog/v1", "catalog schema")
    require(set(cat["files"]) == set(files)-{"catalog.json"}, "inventory")
    require({r["id"] for r in cat["recipes"]} == CASES and len(cat["recipes"]) == 3, "recipe set")
    for name, spec in cat["files"].items():
        require(len(files[name]) == spec["bytes"] and sha(files[name]) == spec["sha256"], "member pin: "+name)


def glb(raw):
    require(len(raw) >= 20 and struct.unpack_from("<4sII", raw) == (b"glTF", 2, len(raw)), "GLB header")
    i, chunks = 12, {}
    while i < len(raw):
        require(i+8 <= len(raw), "chunk header")
        n, kind = struct.unpack_from("<I4s", raw, i)
        i += 8
        require(n % 4 == 0 and i+n <= len(raw) and kind not in chunks, "GLB chunk")
        chunks[kind] = raw[i:i+n]
        i += n
    require(i == len(raw) and list(chunks)[0] == b"JSON" and b"BIN\0" in chunks, "GLB layout")
    doc = load(chunks[b"JSON"])
    require(doc["asset"]["version"] == "2.0" and len(doc["buffers"]) == 1 and "uri" not in doc["buffers"][0], "embedded buffer only")
    limit = doc["buffers"][0]["byteLength"]
    require(0 <= limit <= len(chunks[b"BIN\0"]) <= limit+3, "binary size")
    require(all(v["buffer"] == 0 and 0 <= v.get("byteOffset",0) <= limit and 0 <= v["byteLength"] <= limit-v.get("byteOffset",0) for v in doc["bufferViews"]), "buffer view bounds")
    return doc


def verify_instances(doc, scene, scene_sha):
    expected = {p["id"]:p for p in scene["instances"]}
    require(len(expected) == len(scene["instances"]), "duplicate source instance")
    actual = {}
    for node in doc["nodes"]:
        x = node.get("extras", {})
        if "oneirifact_instance_id" not in x:
            require("mesh" not in node, "unbound mesh")
            continue
        k = x["oneirifact_instance_id"]
        require(k not in actual and k in expected and "mesh" in node and 0 <= node["mesh"] < len(doc["meshes"]), "mesh instance identity")
        p = expected[k]
        require(x["oneirifact_definition_id"] == p["definition_id"] and x["oneirifact_definition_hash"] == p["definition_hash"] and x["oneirifact_source_scene_sha256"] == scene_sha, "mesh/source pin")
        actual[k] = node["mesh"]
    require(set(actual) == set(expected), "missing instance")
    return sorted(actual)


def png(raw):
    require(raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR", "PNG header")
    w,h = struct.unpack_from(">II", raw, 16)
    require(0 < w <= 8192 and 0 < h <= 8192, "PNG dimensions")
    return [w,h]


def validate_graph(nodes, edges):
    ids = {x[0] for x in nodes}
    require(len(ids) == len(nodes) and len(set(edges)) == len(edges), "duplicate graph identity")
    require(all(c in ids and p in ids and c != p for c,p,rel in edges), "dangling or self edge")
    parents = {x:set() for x in ids}
    for c,p,rel in edges:
        parents[c].add(p)
    tuple(TopologicalSorter(parents).static_order())


def build_graph(raw, files, cat):
    nodes, edges, report, contexts = [], [], {}, []
    def node(key, kind, data):
        nodes.append((key,kind,sha(data),len(data)))
        return key
    def edge(c,p,rel):
        edges.append((c,p,rel))
    archive = node("release:construction-v1","archive",raw)
    keys = {name:node("pack:"+name,"member",data) for name,data in sorted(files.items())}
    edge(archive,keys["catalog.json"],"contains_verified_catalog")
    for name in cat["files"]:
        edge(keys["catalog.json"],keys[name],"inventory_sha256_verified")
    fixture_root = ROOT/"gallery/construction-sources"
    lock_raw = (fixture_root/"compiled-lock.json").read_bytes()
    source_lock = load(lock_raw)
    lock_key = node("git:compiled-lock","source_lock",lock_raw)
    require(source_lock["public_source_commit"] == "87c7efaed752f6d0492e71805df72c7f180b94f5", "producer source lock")
    for recipe in sorted(cat["recipes"],key=lambda x:x["id"]):
        case = recipe["id"]
        def source(relative):
            path = "fixtures/"+case+"/"+relative
            data = (fixture_root/path).read_bytes()
            require(sha(data) == source_lock["files"][path], "source fixture digest")
            key = node("git:"+path,"source_fixture",data)
            edge(lock_key,key,"source_lock_sha256_verified")
            return key,data,load(data)
        scene_key, scene_raw, scene = source("spec.json")
        plan_key, _, plan = source("assembly-plan.json")
        baseline = load(files[recipe["source"]])
        require(baseline["scene"] == scene and baseline["source_scene_sha256"] == sha(scene_raw) and baseline["families"] == plan["families"], "baseline source projection")
        require(recipe["producer"]["public_source_commit"] == source_lock["public_source_commit"], "catalog producer revision")
        comp_ids = {p["definition_id"] for p in scene["instances"]}
        require(set(baseline["components"]) == comp_ids, "component inventory")
        for identity in sorted(comp_ids):
            key,_,comp = source("components/"+identity+".json")
            require(baseline["components"][identity] == comp, "baseline component projection")
            edge(scene_key,key,"scene_declares_component")
        edge(keys[recipe["source"]],scene_key,"scene_projection_verified")
        edge(keys[recipe["source"]],plan_key,"plan_families_projection_verified")
        model = glb(files[recipe["model"]])
        instances = verify_instances(model,scene,sha(scene_raw))
        edge(keys[recipe["model"]],scene_key,"glb_extras_source_pin_verified")
        for name in (recipe["poster"],recipe["exploded_poster"]):
            png(files[name])
            edge(keys[name],scene_key,"catalog_declared_scene_correspondence")
        edge(keys[recipe["mesh_receipt"]],scene_key,"catalog_declared_mesh_evidence")
        for name in (recipe["model"],recipe["poster"],recipe["exploded_poster"]):
            edge(keys[recipe["render_receipt"]],keys[name],"catalog_declared_render_evidence")
        load(files[recipe["mesh_receipt"]]); load(files[recipe["render_receipt"]])
        report[case] = {"scene_sha256":sha(scene_raw),"glb_sha256":sha(files[recipe["model"]]),"instance_count":len(instances),"instances":instances,"posters":[png(files[recipe["poster"]]),png(files[recipe["exploded_poster"]])],"qualification":recipe["qualification"]}
        contexts.append((model,scene,sha(scene_raw)))
    nodes,edges=sorted(nodes),sorted(edges)
    validate_graph(nodes,edges)
    return nodes,edges,report,contexts


def reach(edges,key,down):
    adj={}
    for c,p,_ in edges:
        a,b=(p,c) if down else (c,p)
        adj.setdefault(a,set()).add(b)
    seen,pending=set(),list(adj.get(key,()))
    while pending:
        v=pending.pop()
        if v not in seen:
            seen.add(v)
            pending.extend(adj.get(v,()))
    return sorted(seen)


def verify_sql(db,nodes,edges):
    require(db.execute("SELECT * FROM nodes ORDER BY id").fetchall() == nodes,"SQL node rows")
    require(db.execute("SELECT * FROM edges ORDER BY child,parent,relation").fetchall() == edges,"SQL edge rows")
    results=[]
    for key,*_ in nodes:
        for down in (False,True):
            src,dst=("parent","child") if down else ("child","parent")
            sql=f"WITH RECURSIVE walk(id) AS (SELECT {dst} FROM edges WHERE {src}=? UNION SELECT e.{dst} FROM edges e JOIN walk w ON e.{src}=w.id) SELECT id FROM walk ORDER BY id"
            got=[x[0] for x in db.execute(sql,(key,)).fetchall()]
            require(got == reach(edges,key,down),"query oracle")
            results.append([key,down,got])
    return results


def tables(db,nodes,edges):
    db.execute("CREATE TABLE nodes(id VARCHAR PRIMARY KEY,kind VARCHAR NOT NULL,digest VARCHAR NOT NULL,bytes BIGINT NOT NULL)")
    db.execute("CREATE TABLE edges(child VARCHAR NOT NULL,parent VARCHAR NOT NULL,relation VARCHAR NOT NULL,PRIMARY KEY(child,parent,relation))")
    db.executemany("INSERT INTO nodes VALUES(?,?,?,?)",nodes)
    db.executemany("INSERT INTO edges VALUES(?,?,?)",edges)


def negative_controls(files,cat,nodes,edges,contexts):
    checks=[]
    def reject(name,func):
        try:
            func()
        except (ValueError,CycleError):
            checks.append(name)
            return
        raise AssertionError("admitted negative "+name)
    bad=dict(files); name=next(iter(cat["files"])); bad[name]=bad[name]+b"x"
    reject("changed member",lambda:validate_members(bad,cat))
    bad=dict(files); del bad[name]
    reject("missing member",lambda:validate_members(bad,cat))
    doc,scene,pin=contexts[0]
    changed=copy.deepcopy(doc)
    next(n for n in changed["nodes"] if "oneirifact_instance_id" in n.get("extras",{}))["extras"]["oneirifact_source_scene_sha256"]="0"*64
    reject("stale scene pin",lambda:verify_instances(changed,scene,pin))
    changed=copy.deepcopy(doc)
    next(n for n in changed["nodes"] if "oneirifact_instance_id" in n.get("extras",{}))["extras"]["oneirifact_definition_hash"]="sha256:"+"0"*64
    reject("wrong component pin",lambda:verify_instances(changed,scene,pin))
    reject("malformed GLB",lambda:glb(files[next(r["model"] for r in cat["recipes"])][:-1]))
    reject("duplicate node",lambda:validate_graph(nodes+nodes[:1],edges))
    reject("dangling edge",lambda:validate_graph(nodes,edges+[(nodes[0][0],"missing","test")]))
    c,p,_=edges[0]
    reject("cycle",lambda:validate_graph(nodes,edges+[(p,c,"test")]))
    return checks


def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path);p.add_argument("output",type=Path);p.add_argument("--source",required=True)
    a=p.parse_args()
    raw,files,cat=read_pack(a.archive)
    nodes,edges,report,contexts=build_graph(raw,files,cat)
    neg=negative_controls(files,cat,nodes,edges,contexts)
    a.output.mkdir()
    graph={"nodes":nodes,"edges":edges}
    (a.output/"graph.json").write_bytes(encode(graph))
    db=sqlite3.connect(a.output/"lineage.sqlite")
    tables(db,nodes,edges);db.commit();db.close()
    db=sqlite3.connect((a.output/"lineage.sqlite").resolve().as_uri()+"?mode=ro",uri=True)
    require(db.execute("PRAGMA integrity_check").fetchone()==("ok",),"SQLite integrity")
    expected=verify_sql(db,nodes,edges);db.close()
    import duckdb
    import pyarrow.parquet as pq
    def connect():
        return duckdb.connect(":memory:",config={"threads":"1","autoload_known_extensions":"false","autoinstall_known_extensions":"false"})
    def q(path):
        return "'"+str(path.resolve()).replace("'","''")+"'"
    db=connect();tables(db,nodes,edges)
    for name,order in (("nodes","id"),("edges","child,parent,relation")):
        db.execute(f"COPY (SELECT * FROM {name} ORDER BY {order}) TO {q(a.output/(name+'.parquet'))} (FORMAT PARQUET, COMPRESSION ZSTD)")
    db.close()
    db=connect()
    for name,rows in (("nodes",nodes),("edges",edges)):
        file=a.output/(name+".parquet")
        arrow=pq.read_table(file)
        require([tuple(row.values()) for row in arrow.to_pylist()]==rows,"independent Parquet readback")
        db.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet({q(file)})")
    require(verify_sql(db,nodes,edges)==expected,"cross-backend parity");db.close()
    receipt={"status":"PASS","schema":"construction-lineage-research/v1","source_commit":a.source,"release_sha256":PACK_SHA,"pack_members":len(files),"nodes":len(nodes),"edges":len(edges),"queries_per_backend":len(expected),"query_sha256":sha(encode(expected)),"graph_sha256":sha(encode(graph)),"negative_controls":neg,"cases":report,"limits":["catalog correspondence is not proof of physical causality","no native source regeneration, structural safety, contact, or product adoption"],"artifact_files":{f.name:{"bytes":f.stat().st_size,"sha256":sha(f.read_bytes())} for f in sorted(a.output.iterdir())}}
    (a.output/"receipt.json").write_bytes(encode(receipt));print(json.dumps(receipt,indent=2))


if __name__=="__main__":
    main()
