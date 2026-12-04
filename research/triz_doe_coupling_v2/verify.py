"""Independent stdlib Decimal tridiagonal oracle; no import of experiment."""
import hashlib,json,math,os,sys,collections
from pathlib import Path
from decimal import Decimal as D,localcontext
p=Path("evidence")
d=json.loads((p/"design.json").read_text());o=json.loads((p/"observations.json").read_text());r=json.loads((p/"receipt.json").read_text());negs=json.loads((p/"negative-controls.json").read_text())
assert r["source_sha"]==os.environ["SOURCE_REVISION"] and r["cell"]==d["cell"]
for name in ["design","observations","negative-controls"]:assert hashlib.sha256((p/(name+".json")).read_bytes()).hexdigest()==r[name+"_sha256"]
assert d["tolerance"]==1e-4 and len(d["fixtures"])==16 and len({f["id"] for f in d["fixtures"]})==16
assert len(o)==16*3*len(d["methods"]) and len({(x["fixture"],x["load"],x["method"]) for x in o})==len(o)
fs={f["id"]:f for f in d["fixtures"]};reference={};margins={}
with localcontext() as ctx:
    ctx.prec=60
    for fx in fs.values():
        n=fx["n"];a=list(map(D.from_float,fx["diag"]));c=list(map(D.from_float,fx["edge"]))
        margin=min(a[i]-(c[i-1] if i else 0)-(c[i] if i<n-1 else 0) for i in range(n));assert margin>0;margins[fx["id"]]=margin
        for load in fx["loads"]:
            diag=a.copy();b=list(map(D.from_float,load["f"]))
            for i in range(1,n):
                q=-c[i-1]/diag[i-1];diag[i]-=q*(-c[i-1]);b[i]-=q*b[i-1]
            x=[D(0)]*n;x[-1]=b[-1]/diag[-1]
            for i in range(n-2,-1,-1):x[i]=(b[i]+c[i]*x[i+1])/diag[i]
            reference[(fx["id"],load["id"])]=[float(v) for v in x]
def residual(fx,load,x):
    n=fx["n"];diag=fx["diag"];c=fx["edge"];f=next(a["f"] for a in fx["loads"] if a["id"]==load)
    return max(abs(math.fsum([diag[i]*v,-f[i],-c[i-1]*x[i-1] if i else 0.,-c[i]*x[i+1] if i<n-1 else 0.])) for i,v in enumerate(x))
worst=0.;false_cert=0;counts=collections.Counter();max_delta=0.
for x in o:
    fx=fs[x["fixture"]];v=x["vector"];assert len(v)==fx["n"] and all(map(math.isfinite,v))
    assert x["method"] in d["methods"] and 0<D.from_float(x["margin"])<=margins[x["fixture"]]
    res=residual(fx,x["load"],v);err=max(abs(a-b) for a,b in zip(v,reference[(x["fixture"],x["load"])]))
    max_delta=max(max_delta,abs(res-x["residual"]))
    assert abs(res-x["residual"])<1e-9 and abs(x["bound"]-x["residual"]/x["margin"])<1e-12
    ok=x["residual"]<=d["tolerance"] and x["bound"]<=d["tolerance"];assert ok==x["accepted"]
    # Allow roundoff of numerical residual and Decimal-to-float conversion, not a changed gate.
    if err>x["bound"]+1e-8:false_cert+=1
    if ok:assert err<=d["tolerance"]+1e-8;worst=max(worst,err)
    counts[(fx["split"],x["method"],ok)]+=1
    assert x["work_dof"]>=0 and x["matrix_bytes"]>=0 and x["solve_ns"]>=0
assert false_cert==0
for n in negs:
    res=residual(fs[n["fixture"]],n["load"],n["vector"])
    assert n["detected"] and res>d["tolerance"] and abs(res-n["global_residual"])<1e-9
    if n["id"]=="local-only-residual-false-accept":assert n["local_residual"]<d["tolerance"]
for s in r["summary"]:assert s["passed"]==counts[(s["split"],s["method"],True)] and s["n"]==counts[(s["split"],s["method"],True)]+counts[(s["split"],s["method"],False)]
report=dict(rows=len(o),accepted=sum(x["accepted"] for x in o),held=sum(not x["accepted"] for x in o),max_independent_accepted_error=worst,max_residual_recompute_delta=max_delta,false_certificates=false_cert,negative_controls=len(negs),scope="independent Decimal analytical tridiagonal reference; synthetic only")
(p/"independent-verification.json").write_text(json.dumps(report,indent=2,sort_keys=True));print("INDEPENDENT",json.dumps(report,sort_keys=True))
