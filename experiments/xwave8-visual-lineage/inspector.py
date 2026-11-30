"""Reconstruct the admitted graph and execute actual worker queries into a portable inspector."""
import hashlib,html,importlib.util,json,os,subprocess,sys
from pathlib import Path
archive,donor,out,head=Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve(),sys.argv[4]
out.mkdir()
pin="3d1c7c1cb71fe52558c9d69c2ec7a4265bd17e56cca35656ff939911a6bbffa1"
pins={"all":"61e3fe1118f69d0a12c5f66398be3cf706fb02734bddf36ab31de0fc16cdcab6","checked":"128f0cf32ddfae1b168d424170091adbe51dd8bbf2d6bdfa4cfb544ca47a74db"}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
spec=importlib.util.spec_from_file_location("builder",donor/"experiments/xwave3-construction-lineage/lineage.py")
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
bad=out/"mutated.zip";bad.write_bytes(archive.read_bytes()+b"x")
try:builder.read_pack(bad)
except ValueError as e:assert str(e)=="archive pin"
else:raise AssertionError("changed release accepted")
bad.unlink()
raw,files,cat=builder.read_pack(archive);nodes,edges,_,_=builder.build_graph(raw,files,cat)
assert (len(nodes),len(edges))==(36,70)
g=out/"graph.json";g.write_bytes(builder.encode({"nodes":nodes,"edges":edges}));assert sha(g)==pin
worker=donor/"experiments/xwave4-lineage-worker";exe=out.parent/"xwave8-worker"
env=dict(os.environ,GOWORK="off",GOPROXY="off",GOSUMDB="off",GOTOOLCHAIN="local")
subprocess.run(["go","vet","./..."],cwd=worker,env=env,check=True)
subprocess.run(["go","build","-trimpath","-o",str(exe),"."],cwd=worker,env=env,check=True)
results={}
for mode in pins:
    dest=out/mode
    subprocess.run([str(exe),"run",mode,str(g),str(dest)],cwd=worker,env=env,check=True)
    subprocess.run([sys.executable,str(worker/"oracle.py"),"verify",str(g),str(dest),mode,head],check=True)
    assert sha(dest/"queries.json")==pins[mode]
    results[mode]=json.loads((dest/"queries.json").read_bytes())
oracle_spec=importlib.util.spec_from_file_location("query_oracle",worker/"oracle.py")
oracle_module=importlib.util.module_from_spec(oracle_spec);oracle_spec.loader.exec_module(oracle_module)
data=json.dumps({"nodes":nodes,"edges":edges,"checked":sorted(oracle_module.CHECKED),"queries":results},separators=(",",":"),ensure_ascii=True).replace("<","\\u003c")
page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Oneirifact lineage inspector</title><style>*{box-sizing:border-box}body{font:16px system-ui;width:100%;max-width:1100px;margin:auto;padding:1rem;background:#171b23;color:#f3f4f6}label{display:block;margin-top:1rem}select{display:block;width:100%;min-width:0;max-width:100%;padding:.5rem;font:inherit}table{width:100%;table-layout:fixed;border-collapse:collapse}td,th{padding:.45rem;text-align:left;border-bottom:1px solid #4d5664;overflow-wrap:anywhere;word-break:break-word;white-space:normal}p,code{overflow-wrap:anywhere;word-break:break-word}small{color:#b5c2d2}@media(max-width:600px){body{padding:.75rem}table{font-size:.86rem}td,th{padding:.3rem}}</style><h1>Oneirifact construction lineage inspector</h1><p>36 actual nodes, 70 edges. Reconstructed from the immutable public construction release; 72 traversals per mode validated by an independent oracle. Catalog declarations are not independently proven physical causality. The selected evidence mode filters both tables.</p><p>Graph <code>'''+pin+'''</code></p><label for="node">Artifact/source node</label><select id="node"></select><label for="mode">Relationship mode</label><select id="mode"><option value="checked">Independently checked relationships</option><option value="all">All recorded relationships (including catalog declarations)</option></select><label for="direction">Traversal direction</label><select id="direction"><option value="false">Dependencies</option><option value="true">Dependents</option></select><p id="meta"></p><h2>Transitive lineage</h2><table><thead><tr><th>Node</th><th>Type</th><th>Bytes</th></tr></thead><tbody id="rows"></tbody></table><h2>Immediate relationships</h2><table><thead><tr><th>Child</th><th>Parent</th><th>Relationship</th></tr></thead><tbody id="edges"></tbody></table><script type="application/json" id="data">'''+data+'''</script><script>const D=JSON.parse(document.getElementById("data").textContent),n=document.getElementById("node"),m=document.getElementById("mode"),d=document.getElementById("direction");const nodes=new Map(D.nodes.map(x=>[x[0],x]));for(const x of D.nodes){const o=document.createElement("option");o.value=x[0];o.textContent=x[0];n.append(o)}n.value="release:construction-v1";function table(id,rows){const t=document.getElementById(id);t.replaceChildren();for(const r of rows){const tr=document.createElement("tr");for(const v of r){const td=document.createElement("td");td.textContent=String(v);tr.append(td)}t.append(tr)}}function render(){const key=n.value,v=nodes.get(key),q=D.queries[m.value].find(x=>x[0]===key&&x[1]===(d.value==="true"));document.getElementById("meta").textContent=v[1]+" | SHA-256 "+v[2]+" | "+v[3]+" bytes | "+q[2].length+" reachable";table("rows",q[2].map(k=>{const r=nodes.get(k);return[r[0],r[1],r[3]]}));table("edges",D.edges.filter(x=>(x[0]===key||x[1]===key)&&(m.value==="all"||D.checked.includes(x[2]))))}for(const el of [n,m,d])el.addEventListener("change",render);render()</script></html>'''
(out/"index.html").write_text(page,encoding="utf-8")
(out/"receipt.json").write_text(json.dumps({"status":"PASS_REAL_WORKER_AND_INDEPENDENT_ORACLE","source_commit":head,"donor_commit":subprocess.check_output(["git","-C",str(donor),"rev-parse","HEAD"]).decode().strip(),"graph":pin,"results":pins,"nodes":36,"edges":70,"archive_tamper_rejected":True,"html_sha256":sha(out/"index.html")},indent=2,sort_keys=True)+"\n")
print("XWAVE8_INSPECTOR_PASS",pin)
