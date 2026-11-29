"""Real process/file round trips on each standard host."""
import base64
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

binary=pathlib.Path(sys.argv[1]).resolve()
out=pathlib.Path(sys.argv[2])
out.mkdir(parents=True,exist_ok=True)
report={"scope":"ORIGINAL_NATIVE_CLI_NOT_STUDIO_GUI_OR_FOUNDRY","checks":{},"result":"FAIL"}
def sha(b):return hashlib.sha256(b).hexdigest()
def run(*args, good=True):
    p=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=30)
    assert (p.returncode==0)==good, (p.returncode,p.stdout,p.stderr)
    return json.loads(p.stdout)
try:
    with tempfile.TemporaryDirectory() as d:
        root=pathlib.Path(d)
        raw=b'{"a":1,"a":2,"name":"Deutsch / '+ "ไทย".encode()+b'"}\n'
        envelope={"schema":"oneirifact.synthetic-portable/v1","encoding":"base64",
                  "source_b64":base64.b64encode(raw).decode(),"sha256":sha(raw),"required_ops":["future-tool"]}
        exact=(json.dumps(envelope,indent=2)+"\n").encode()
        source=root/"source.json";source.write_bytes(exact)
        export=root/"export.json"
        first=run("-input",source,"-export",export)
        assert first["state"]=="READ_ONLY" and first["missing"]==["future-tool"]
        assert first["source_sha256"]==sha(raw) and first["envelope_sha256"]==sha(exact)
        assert export.read_bytes()==exact and source.read_bytes()==exact
        report["checks"]["real_native_open_export_exact"]=first
        again=run("-input",export)
        assert again["source_sha256"]==sha(raw) and again["envelope_sha256"]==sha(exact)
        assert not again["exported"]
        report["checks"]["separate_process_reopen"]=again
        occupied=run("-input",source,"-export",export,good=False)
        assert occupied["state"]=="REJECTED" and export.read_bytes()==exact
        report["checks"]["occupied_destination_preserved"]=True
        unknown=root/"unknown.json";unknown.write_bytes(b'{"schema":"future/v9","extra":42}\n')
        unknown_export=root/"unknown-export.json"
        u=run("-input",unknown,"-export",unknown_export)
        assert u["state"]=="READ_ONLY" and u["reason"]=="UNKNOWN_SCHEMA"
        assert unknown_export.read_bytes()==unknown.read_bytes()
        report["checks"]["unknown_schema_exact_readonly"]=True
        for name,data in [("duplicate",b'{"schema":"future/v9","Schema":"other"}'),
                          ("badutf8",b'\xff'),("empty",b''),("oversize",b'x'*(512*1024+1)),
                          ("digest",exact.replace(sha(raw).encode(),b'0'*64))]:
            bad=root/(name+".json");bad.write_bytes(data)
            dest=root/(name+"-out.json")
            result=run("-input",bad,"-export",dest,good=False)
            assert result["state"]=="REJECTED" and not dest.exists()
            report["checks"][name+"_no_output"]=True
        envelope["required_ops"]=[]
        source.write_bytes(json.dumps(envelope).encode())
        r=run("-input",source)
        assert r["state"]=="READ_ONLY" and r["reason"]=="NO_CANONICAL_GRAPH_AUTHORITY"
        assert r["renderer"]=="NOT_QUALIFIED" and r["graph_cas"]=="NOT_IMPLEMENTED"
        report["checks"]["no_false_edit_or_renderer"]=True
        report["result"]="PASS"
finally:
    (out/"desktop-roundtrip.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
