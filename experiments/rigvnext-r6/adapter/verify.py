import json,math,hashlib,os
from pathlib import Path
P=Path("evidence");d=json.loads((P/"animation-source.json").read_text());r=json.loads((P/"receipt.json").read_text())
assert r["source_sha"]==os.environ["SOURCE_REVISION"] and r["sampled_frames"]==5 and len(r["negative_rejected"])==4 and r["max_influences"]==5
for n,h in r["files"].items():assert hashlib.sha256((P/n).read_bytes()).hexdigest()==h
def point(f,v):
    w,x,y,z=f["q_wxyz"];a,b,c=v;t=f["t_m"]
    return [t[0]+(1-2*(y*y+z*z))*a+2*(x*y-z*w)*b+2*(x*z+y*w)*c,t[1]+2*(x*y+z*w)*a+(1-2*(x*x+z*z))*b+2*(y*z-x*w)*c,t[2]+2*(x*z-y*w)*a+2*(y*z+x*w)*b+(1-2*(x*x+y*y))*c]
worst=0.;samples=0
for stage in ["first","reopen"]:
    for p,o in zip(d["poses"],r[stage]):
        assert p["frame"]==o["frame"] and len(o["actual"])==len(d["vertices"]);f={v["id"]:v["delta"] for v in p["manifest"]["frames"]}
        for v,w,a in zip(d["vertices"],d["weights"],o["actual"]):
            q=[math.fsum(k*point(f[i],v)[j] for i,k in w.items()) for j in range(3)];worst=max(worst,math.dist(q,a));samples+=1
assert worst<2e-5
assert max(math.dist(a,b) for a,b in zip(r["first"][0]["actual"],r["first"][2]["actual"]))>.01
report=dict(samples=samples,max_independent_vertex_error_m=worst,scope="scalar full weight replay of recorded Blender evaluated vertices at saved/reopened samples")
(P/"independent-verification.json").write_text(json.dumps(report,sort_keys=True));print("INDEPENDENT",json.dumps(report,sort_keys=True))
