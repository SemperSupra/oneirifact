"""Independent stdlib-only readback. Recompute the analytical solution and global residual."""
import hashlib,json,math
from pathlib import Path
p=Path("evidence")
d=json.loads((p/"design.json").read_text());obs=json.loads((p/"observations.json").read_text());rec=json.loads((p/"receipt.json").read_text())
assert d["gate"]==1e-4 and d["repeats"]==3 and len(d["cases"])==28
assert d["methods"]==["dense","sparse","local4","local8","local16","local32"]
assert hashlib.sha256((p/"design.json").read_bytes()).hexdigest()==rec["design_sha256"]
assert hashlib.sha256((p/"observations.json").read_bytes()).hexdigest()==rec["observations_sha256"]
assert len(obs)==168 and len({(o["case"],o["method"]) for o in obs})==168
cases={c["id"]:c for c in d["cases"]}
refs={}
for k,c in cases.items():
    n,b,load=c["n"],c["c"],c["load"]
    # Independent scalar sine-series formula, unit load.
    angles=[math.pi*j/(n+1) for j in range(1,n+1)]
    weights=[2/(n+1)*math.sin((load+1)*a)/(1+2*b-2*b*math.cos(a)) for a in angles]
    refs[k]=[math.fsum(w*math.sin((i+1)*a) for w,a in zip(weights,angles)) for i in range(n)]
pass_count=0;rejected=[]
for o in obs:
    c=cases[o["case"]]; x=o["vector"]; n,b,pulse=c["n"],c["c"],c["load"]
    assert len(x)==n and all(math.isfinite(v) for v in x)
    res=max(abs((1+2*b)*v-b*(x[i-1] if i else 0)-b*(x[i+1] if i+1<n else 0)-(1 if i==pulse else 0)) for i,v in enumerate(x))
    err=max(abs(v-r) for v,r in zip(x,refs[o["case"]]))
    assert abs(res-o["global_residual"])<1e-10 and abs(err-o["max_error"])<1e-10
    expected=res<=d["gate"] and err<=d["gate"] and o["repeat_error"]<=1e-12
    assert expected==o["passed"]
    if expected:pass_count+=1
    else:rejected.append([o["case"],o["method"]])
    if o["method"] in ["dense","sparse"]:assert expected
assert rejected and any(m=="local4" and "100-center" in c for c,m in rejected)
# Inject an incorrect zero state; independently prove it cannot meet the residual gate.
assert max(abs(-int(i==3)) for i in range(16))==1>d["gate"]
(p/"independent-verification.json").write_text(json.dumps(dict(rows=len(obs),pass_count=pass_count,rejected=rejected,negative_zero_state_detected=True,scope="independent numeric readback only"),indent=2))
print(f"Verified {len(obs)} exact observation rows; {pass_count} pass; {len(rejected)} deliberately retained held treatments")
