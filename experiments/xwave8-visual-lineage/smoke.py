"""Use real Chromium to exercise every offline lineage selector and capture actual UI."""
import hashlib,html,json,re,shutil,subprocess,sys,tempfile
from pathlib import Path

out=Path(sys.argv[1]).resolve();head=sys.argv[2]
page=out/"index.html";raw=page.read_text(encoding="utf-8")
receipt=json.loads((out/"receipt.json").read_bytes());assert receipt["source_commit"]==head
assert hashlib.sha256(page.read_bytes()).hexdigest()==receipt["html_sha256"]
graph=json.loads((out/"graph.json").read_bytes())
expected={m:json.loads((out/m/"queries.json").read_bytes()) for m in ("all","checked")}
checked=["contains_verified_catalog","source_lock_sha256_verified","pack_member_sha256_verified","scene_member_sha256_verified","glb_extras_source_pin_verified","mesh_member_sha256_verified"]
# Use actual independently verified worker outputs for traversal comparison;
# derive checked labels from the pinned oracle's admitted page data, then test the UI filter.
match=re.search(r'<script type="application/json" id="data">(.*?)</script>',raw,re.S)
embedded=json.loads(match.group(1));assert embedded["nodes"]==graph["nodes"] and embedded["edges"]==graph["edges"] and embedded["queries"]==expected
assert 0<len(embedded["checked"])<len({x[2] for x in graph["edges"]})
checked=embedded["checked"]
fixture=json.dumps({"graph":graph,"queries":expected,"checked":checked},separators=(",",":")).replace("<","\\u003c")
test='''<script>try{const E='''+fixture+''';let tested=0;const node=document.getElementById("node"),mode=document.getElementById("mode"),dir=document.getElementById("direction");const rows=id=>Array.from(document.querySelectorAll("#"+id+" tr")).map(r=>Array.from(r.cells).map(c=>c.textContent));function eq(a,b){if(JSON.stringify(a)!==JSON.stringify(b))throw Error(JSON.stringify({actual:a,expected:b}))}for(const m of ["checked","all"]){for(const r of E.queries[m]){node.value=r[0];mode.value=m;dir.value=String(r[1]);dir.dispatchEvent(new Event("change"));eq(rows("rows").map(x=>x[0]),r[2]);eq(rows("edges"),E.graph.edges.filter(x=>(x[0]===r[0]||x[1]===r[0])&&(m==="all"||E.checked.includes(x[2]))));tested++}}if(tested!==144)throw Error("wrong count");const result=document.createElement("pre");result.id="test-result";result.textContent=JSON.stringify({status:"PASS",cases:tested,scrollWidth:document.documentElement.scrollWidth,innerWidth:innerWidth,userAgent:navigator.userAgent});document.body.append(result)}catch(e){const result=document.createElement("pre");result.id="test-result";result.textContent=JSON.stringify({status:"FAIL",error:String(e)});document.body.append(result)}</script>'''
chrome=next((shutil.which(n) for n in ("google-chrome","chromium","chromium-browser") if shutil.which(n)),None)
assert chrome,"actual Chromium required"
with tempfile.TemporaryDirectory(prefix="xwave8-browser-") as td:
    root=Path(td);probe=root/"probe.html";probe.write_text(raw.replace("</html>",test+"</html>"),encoding="utf-8")
    common=[chrome,"--headless","--disable-gpu","--no-sandbox","--disable-dev-shm-usage","--disable-background-networking","--no-first-run","--virtual-time-budget=5000"]
    reports={}
    for name,w,h in (("desktop",1440,1000),("phone",390,844)):
        profile=root/("profile-"+name)
        flags=[*common,"--user-data-dir="+str(profile),f"--window-size={w},{h}"]
        if name=="phone":flags.append("--force-device-scale-factor=1")
        # Chrome's headless desktop minimum outer width can exceed 390; report observed innerWidth, don't claim physical device.
        p=subprocess.run([*flags,"--dump-dom",probe.as_uri()],capture_output=True,text=True,timeout=60,check=True)
        m=re.search(r'<pre id="test-result">(.*?)</pre>',p.stdout,re.S);assert m,p.stdout[-2500:]
        report=json.loads(html.unescape(m.group(1)));assert report["status"]=="PASS" and report["cases"]==144,report
        assert report["scrollWidth"]<=report["innerWidth"]+1,report
        reports[name]=report
        shot=out/("inspector-"+name+".png")
        subprocess.run([*flags,"--screenshot="+str(shot),page.as_uri()],capture_output=True,timeout=60,check=True)
        assert shot.stat().st_size>1000 and shot.read_bytes()[:8]==b"\x89PNG\r\n\x1a\n"
        report["screenshot_sha256"]=hashlib.sha256(shot.read_bytes()).hexdigest()
(out/"browser-receipt.json").write_text(json.dumps({"status":"PASS_ACTUAL_CHROMIUM","source_commit":head,"views":reports,"scope":"offline local file, hosted desktop Chromium window sizes; not physical device"},indent=2,sort_keys=True)+"\n")
print("BROWSER_PASS",reports)
