import json,math,hashlib,os,collections
from pathlib import Path
P=Path("evidence");rd=lambda n:json.loads((P/(n+".json")).read_text());d,o,r=rd("design"),rd("observations"),rd("receipt")
assert r["source_sha"]==os.environ["SOURCE_REVISION"]
for n in ["design","observations"]:assert hashlib.sha256((P/(n+".json")).read_bytes()).hexdigest()==r[n+"_sha256"]
fs={f["id"]:f for f in d["cases"]};assert len(fs)==90 and len(o)==360 and len({(x["case"],x["method"]) for x in o})==360
dot=lambda a,b:math.fsum(u*v for u,v in zip(a,b))
norm=lambda a:math.sqrt(dot(a,a))
counts=collections.Counter();maxerr=0.
for x in o:
    f=fs[x["case"]];l,k,D,s=f["l"],f["r"],f["d"],f["branch"];u=[z[0] for z in f["frame"]];v=[z[1] for z in f["frame"]];origin=f["origin"]
    assert abs(norm(u)-1)<1e-12 and abs(norm(v)-1)<1e-12 and abs(dot(u,v))<1e-12
    feasible=abs(l-k)<=D<=l+k and f["mode"]!="inconsistent"
    if x["q"] is None:
        assert not feasible and x["status"]==("INCONSISTENT" if f["mode"]=="inconsistent" else "UNREACHABLE") and x["gate_pass"]
        counts[(x["method"],True)]+=1;continue
    a,b=x["q"];p=[z+l*(math.cos(a)*i+math.sin(a)*j) for z,i,j in zip(origin,u,v)];q=[z+D*i+k*(math.cos(b)*i+math.sin(b)*j) for z,i,j in zip(origin,u,v)]
    assert norm([a-b for a,b in zip(p,x["p"])])<1e-12 and norm([a-b for a,b in zip(q,x["q_endpoint"])])<1e-12
    z=[a-b for a,b in zip(p,q)];res=max(map(abs,z))
    if f["mode"]=="inconsistent":res=max(res,max(abs(a+.002*b) for a,b in zip(z,u)))
    assert abs(res-x["residual_m"])<1e-12
    err=None
    if feasible:
        # Circle intersection from Heron's formula, distinct from candidate evaluation.
        xc=(D*D+l*l-k*k)/(2*D);yc=s*math.sqrt(max(0,(l+k+D)*(l+k-D)*(D+l-k)*(D-l+k)))/(2*D)
        ref=[z+xc*i+yc*j for z,i,j in zip(origin,u,v)];err=norm([a-b for a,b in zip(p,ref)]);assert abs(err-x["reference_error_m"])<1e-10
    by=dot([a-b for a,b in zip(p,origin)],v);ok=feasible and res<=d["closure_tol_m"] and by*s>=-d["branch_tol_m"] and err<=d["reference_tol_m"]
    passed=bool((x["claimed_accept"] and ok) or (not x["claimed_accept"] and not feasible))
    assert passed==x["gate_pass"] and x["jacobian_fd_error"]<1e-8
    if x["claimed_accept"] and not passed:counts[(x["method"],"false_accept")]+=1
    counts[(x["method"],passed)]+=1
    if ok:maxerr=max(maxerr,err)
for m in r["summary"]:assert m["passes"]==counts[(m["method"],True)] and m["false_accept"]==counts[(m["method"],"false_accept")]
report=dict(rows=len(o),passed=sum(x["gate_pass"] for x in o),false_accept=sum(x["claimed_accept"] and not x["gate_pass"] for x in o),max_feasible_error_m=maxerr,scope="independent circle intersection, residual and branch verification")
(P/"independent-verification.json").write_text(json.dumps(report,sort_keys=True));print("INDEPENDENT",json.dumps(report,sort_keys=True))
