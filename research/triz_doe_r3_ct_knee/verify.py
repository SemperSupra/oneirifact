"""Independent scalar rigid transform and distance checks; no optimizer import."""
import hashlib,math,json,os
from pathlib import Path
P=Path("evidence");r=json.loads((P/"receipt.json").read_text());d=json.loads((P/"design.json").read_text());o=json.loads((P/"observations.json").read_text());assert r["source_sha"]==os.environ["SOURCE_REVISION"] and r["archive_sha256"]==d["archive_sha256"]
for f in ["design","observations","left-sample","right-sample"]:assert hashlib.sha256((P/(f+".json")).read_bytes()).hexdigest()==r[f+"_sha256"]
assert len(o)==42 and len({(x["side"],x["angle_deg"],x["method"]) for x in o})==42
s={k:json.loads((P/(k.lower()+"-sample.json")).read_text()) for k in d["sides"]}
def norm(x):return math.sqrt(math.fsum(a*a for a in x))
def sub(a,b):return [u-v for u,v in zip(a,b)]
def dot(a,b):return math.fsum(u*v for u,v in zip(a,b))
maxdelta=0.;neutral=0;points=0
for x in o:
    f=s[x["side"]];axis=f["axis"];c=f["center_m"];t=x["shift_m"];R=x["rotation"]
    assert abs(norm(axis)-1)<1e-10 and abs(dot(t,axis))<1e-10
    assert all(abs(dot(R[i],R[j])-int(i==j))<1e-10 for i in range(3) for j in range(3))
    assert abs(norm(t)*1000-x["shift_norm_mm"])<1e-10
    assert all(abs(dot(t,[row[i] for row in f["axes"]]))<=x["cap_per_axis_mm"]/1000+1e-10 for i in [0,1])
    err=[]
    for p,q,near,dist,rest in zip(f["test_points"],x["heldout_moved"],x["heldout_nearest"],x["heldout_dist_m"],f["rest_dist_m"]):
        z=[dot(R[i],sub(p,c))+c[i]+t[i] for i in range(3)]
        maxdelta=max(maxdelta,norm(sub(z,q)));assert norm(sub(z,q))<1e-10 and abs(norm(sub(q,near))-dist)<1e-10
        err.append(dist-rest);points+=1
    rms=math.sqrt(math.fsum(v*v for v in err)/len(err))*1000
    assert abs(rms-x["heldout_rms_mm"])<1e-8
    if x["angle_deg"]==0:
        assert rms<1e-7 and x["shift_norm_mm"]<1e-7;neutral+=1
for f in r["exported"]:assert hashlib.sha256((P/f["name"]).read_bytes()).hexdigest()==f["sha256"]
report=dict(rows=len(o),heldout_point_observations=points,neutral_exact=neutral,max_rigid_transform_error_m=maxdelta,scope="independent rigid mapping and recorded nearest-distance rederivation, not independent exhaustive nearest-neighbor or anatomy")
(P/"independent-verification.json").write_text(json.dumps(report,sort_keys=True));print("INDEPENDENT",json.dumps(report,sort_keys=True))
