"""Qualify the exact offline inspector in real Chrome at explicit iframe viewport sizes."""
import hashlib,html,json,re,shutil,subprocess,sys,tempfile,threading
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

out=Path(sys.argv[1]).resolve();head=sys.argv[2]
page=out/"index.html";raw=page.read_bytes();receipt=json.loads((out/"receipt.json").read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
assert receipt["source_commit"]==head and sha(raw)==receipt["html_sha256"]
graph=json.loads((out/"graph.json").read_bytes());assert sha((out/"graph.json").read_bytes())==receipt["graph"]
expected={}
for mode in ("all","checked"):
    b=(out/mode/"queries.json").read_bytes();assert sha(b)==receipt["results"][mode];expected[mode]=json.loads(b)
checked=sorted(["contains_verified_catalog","inventory_sha256_verified","source_lock_sha256_verified","scene_projection_verified","plan_families_projection_verified","glb_extras_source_pin_verified"])
data=json.dumps({"graph":graph,"queries":expected,"checked":checked},separators=(",",":")).replace("<","\\u003c")
test=r'''<script>function exercise(){try{const E=DATA,F=document.getElementById("inspector"),W=F.contentWindow,D=F.contentDocument;const A=JSON.parse(D.getElementById("data").textContent);const n=D.getElementById("node"),m=D.getElementById("mode"),d=D.getElementById("direction");const rows=id=>Array.from(D.querySelectorAll("#"+id+" tr")).map(r=>Array.from(r.cells).map(c=>c.textContent));function eq(a,b){if(JSON.stringify(a)!==JSON.stringify(b))throw Error(JSON.stringify({actual:a,expected:b}))}eq(A.nodes,E.graph.nodes);eq(A.edges,E.graph.edges);eq(A.queries,E.queries);eq([...A.checked].sort(),E.checked);let tested=0,maxScroll=0;for(const mode of ["checked","all"]){for(const r of E.queries[mode]){n.value=r[0];m.value=mode;d.value=String(r[1]);d.dispatchEvent(new W.Event("change"));eq(rows("rows").map(x=>x[0]),r[2]);eq(rows("edges"),E.graph.edges.filter(x=>(x[0]===r[0]||x[1]===r[0])&&(mode==="all"||E.checked.includes(x[2]))));maxScroll=Math.max(maxScroll,D.documentElement.scrollWidth);tested++}}n.value="pack:brick_bridge.glb";m.value="all";d.value="false";n.dispatchEvent(new W.Event("change"));const result=document.createElement("pre");result.id="test-result";result.textContent=JSON.stringify({status:"PASS",cases:tested,scrollWidth:maxScroll,innerWidth:W.innerWidth,labels:[...D.querySelectorAll("label")].map(x=>x.htmlFor),userAgent:W.navigator.userAgent});document.body.append(result)}catch(e){const result=document.createElement("pre");result.id="test-result";result.textContent=JSON.stringify({status:"FAIL",error:String(e)});document.body.append(result)}}</script>'''.replace("DATA",data,1)
select=r'''<script>function exercise(){const W=document.getElementById("inspector").contentWindow,D=W.document;const n=D.getElementById("node"),m=D.getElementById("mode"),d=D.getElementById("direction");n.value="pack:brick_bridge.glb";m.value="all";d.value="false";n.dispatchEvent(new W.Event("change"))}</script>'''
def harness(w,h,script):
    return '<!doctype html><meta charset="utf-8"><title>Inspector real Chromium viewport witness</title><style>body{margin:0;background:#171b23}iframe{display:block;border:0}pre{white-space:pre-wrap;overflow-wrap:anywhere;color:white}</style>'+script+'<iframe id="inspector" src="/index.html" width="'+str(w)+'" height="'+str(h)+'" onload="exercise()"></iframe>'
chrome=next((shutil.which(n) for n in ("google-chrome","chromium","chromium-browser") if shutil.which(n)),None);assert chrome,"actual Chromium required"
report={"status":"RUNNING","source_commit":head,"views":{},"scope":"Actual Chromium same-origin frame at exact desktop/phone viewport; not a physical device"}
try:
    with tempfile.TemporaryDirectory(prefix="xwave8-browser-") as td:
        root=Path(td);(root/"index.html").write_bytes(raw)
        handler=partial(SimpleHTTPRequestHandler,directory=str(root))
        with ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            url="http://127.0.0.1:"+str(server.server_port)
            try:
                for name,w,h in (("desktop",1440,1000),("phone",390,844)):
                    (root/"test.html").write_text(harness(w,h,test),encoding="utf-8")
                    (root/"screenshot.html").write_text(harness(w,h,select),encoding="utf-8")
                    common=[chrome,"--headless","--disable-gpu","--no-sandbox","--disable-dev-shm-usage","--disable-background-networking","--no-first-run","--virtual-time-budget=10000",f"--window-size={max(w,500)},{h}"]
                    flags=[*common,"--user-data-dir="+str(root/("test-"+name))]
                    p=subprocess.run([*flags,"--dump-dom",url+"/test.html"],capture_output=True,text=True,timeout=75,check=True)
                    (out/("browser-"+name+".log")).write_text(p.stderr[-12000:],encoding="utf-8")
                    m=re.search(r'<pre id="test-result">(.*?)</pre>',p.stdout,re.S);assert m,p.stdout[-2500:]
                    row=json.loads(html.unescape(m.group(1)));report["views"][name]=row
                    assert row["status"]=="PASS" and row["cases"]==144,row
                    assert row["innerWidth"]==w and row["scrollWidth"]<=w+1,row
                    assert row["labels"]==["node","mode","direction"],row
                    shot=out/("inspector-"+name+".png")
                    flags=[*common,"--user-data-dir="+str(root/("shot-"+name))]
                    subprocess.run([*flags,"--screenshot="+str(shot),url+"/screenshot.html"],capture_output=True,timeout=75,check=True)
                    assert shot.stat().st_size>1000 and shot.read_bytes()[:8]==b"\x89PNG\r\n\x1a\n"
                    row.update({"width":w,"height":h,"screenshot_sha256":sha(shot.read_bytes())})
            finally:
                server.shutdown();t.join(timeout=5)
    report["status"]="PASS_ACTUAL_CHROMIUM";print("XWAVE8_BROWSER_PASS",json.dumps(report["views"],sort_keys=True))
except Exception as e:
    report["status"]="FAIL";report["error"]=repr(e);raise
finally:
    (out/"browser-receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
