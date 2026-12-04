import os,json,math,hashlib
from pathlib import Path
P=Path("evidence");rd=lambda n:json.loads((P/(n+".json")).read_text());d,o,s,r=rd("design"),rd("observations"),rd("samples"),rd("receipt")
assert r["source_sha"]==os.environ["SOURCE_REVISION"] and set(d["train_angles"]).isdisjoint(d["holdout_angles"])
for n in ["design","observations","samples","donors"]:assert hashlib.sha256((P/(n+".json")).read_bytes()).hexdigest()==r[n+"_sha256"]
ds={x["donor"]:x["state"] for x in r["donors"]};assert ds["female"]=="EXECUTED" and len(o)==70*sum(v=="EXECUTED" for v in ds.values()) and len({(x["donor"],x["side"],x["angle"],x["method"]) for x in o})==len(o)
samples={(x["donor"],x["side"]):x for x in s};dot=lambda a,b:math.fsum(u*v for u,v in zip(a,b));norm=lambda a:math.sqrt(dot(a,a));sub=lambda a,b:[u-v for u,v in zip(a,b)]
points=neutral=0;maxdelta=0.
for x in o:
    s=samples[x["donor"],x["side"]];axis=s["axis"];c=s["center"];t=x["shift"];R=x["rotation"];coef=x["plane_coeff"];q=x["angle"]/30
    assert all(abs(dot(R[i],R[j])-int(i==j))<1e-10 for i in range(3) for j in range(3))
    assert abs(dot(t,axis))<1e-10 and max(map(abs,coef))<=.005+1e-12
    assert norm(sub(t,[dot(a,coef) for a in s["plane"]]))<1e-10
    if x["method"] in ["linear","linear_half","cubic"]:
        mat=s["cubic"] if x["method"]=="cubic" else s["linear"];basis=[q,q*q,q*q*q] if x["method"]=="cubic" else [q]
        val=[max(-.005,min(.005,dot(basis,[a[i] for a in mat]))) for i in range(2)]
        if x["method"]=="linear_half":val=[v*.5 for v in val]
        assert norm(sub(val,coef))<1e-12
    elif x["method"]=="hinge":assert norm(coef)==0
    err=[]
    for p,z,near,dist,rest in zip(s["test_points"],x["moved"],x["nearest"],x["distance"],s["test_rest_distance"]):
        z0=[dot(R[i],sub(p,c))+c[i]+t[i] for i in range(3)];delta=norm(sub(z0,z));maxdelta=max(maxdelta,delta)
        assert delta<1e-10 and abs(norm(sub(z,near))-dist)<1e-10;err.append(dist-rest);points+=1
    rms=math.sqrt(math.fsum(v*v for v in err)/len(err))*1000;assert abs(rms-x["rms_mm"])<1e-8
    if x["angle"]==0:assert rms<1e-7 and norm(t)<1e-10;neutral+=1
for f in r["exports"]:assert hashlib.sha256((P/f["name"]).read_bytes()).hexdigest()==f["sha256"]
report=dict(rows=len(o),heldout_point_observations=points,neutral_exact=neutral,max_rigid_error_m=maxdelta,donors=ds,scope="recorded distance and frozen pose schedule rederivation, not exhaustive nearest-neighbor or physiological oracle")
(P/"independent-verification.json").write_text(json.dumps(report,sort_keys=True));print("INDEPENDENT",json.dumps(report,sort_keys=True))
