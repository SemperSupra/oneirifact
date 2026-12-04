"""Independent scalar homogeneous-frame check of actual accepted/held candidates."""
import math,json,hashlib,os
from pathlib import Path
P=Path("evidence");rd=lambda n:json.loads((P/n).read_text());d,o,r=rd("design.json"),rd("observations.json"),rd("receipt.json")
assert r["source_sha"]==os.environ["SOURCE_REVISION"] and len(o)==120 and len({(x["case"],x["method"]) for x in o})==120
for n in ["design","observations"]:assert hashlib.sha256((P/(n+".json")).read_bytes()).hexdigest()==r[n+"_sha256"]
def mat(f):
    w,x,y,z=f["q_wxyz"];t=f["t_m"];assert abs(w*w+x*x+y*y+z*z-1)<1e-9
    return [[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),t[0]],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),t[1]],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),t[2]],[0,0,0,1]]
def mm(a,b):return [[math.fsum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
I=mat(dict(t_m=[0,0,0],q_wxyz=[1,0,0,0]))
def fk(s,p):
    out={};pending={j["id"]:j for j in s["joints"]}
    while pending:
        for i,j in list(pending.items()):
            par=j["parent"]
            if par and par not in out:continue
            k=j["kind"];x=p["coordinates"].get(i,[]);f=dict(t_m=[0,0,0],q_wxyz=[1,0,0,0])
            if k in ["revolute","prismatic"]:assert j["min"]<=x[0]<=j["max"]
            if k=="revolute":f["q_wxyz"]=[math.cos(x[0]/2)]+[v*math.sin(x[0]/2) for v in j["axis"]]
            elif k=="prismatic":f["t_m"]=[v*x[0] for v in j["axis"]]
            elif k=="spherical":f["q_wxyz"]=x
            elif k=="free":f=dict(t_m=x[:3],q_wxyz=x[3:])
            out[i]=mm(mm(out[par] if par else I,mat(j["rest"])),mat(f));del pending[i];break
        else:raise ValueError("cycle")
    return out
by={x["id"]:x for x in d["cases"]};maxerr=0.;false=0;passes=0
for x in o:
    c=by[x["case"]];
    h=lambda v:hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    b=x["typed_result"];assert h(b)==x["typed_result_sha256"] and b["source_revision"]==c["initial"]["source_revision"]==x["pose"]["source_revision"] and b["initial_pose_sha256"]==h(c["initial"]) and b["candidate_pose_sha256"]==h(x["pose"]) and b["actual_objective_residual_calls"]==x["stats"]["calls"]==sum(v["calls"] for v in x["stats"]["trials"])<=d["actual_objective_residual_calls_cap"]==900 and b["method"]==x["method"] and (b["disposition"]=="ACCEPTED_KINEMATIC")==x["accepted"]
    fs=fk(c["source"],x["pose"]);ok=True;byr={z["id"]:z for z in x["physical"]}
    for v in x["go_evaluation"]["frames"]:
        a=fs[v["id"]];b=mat(v["posed"]);err=max(abs(a[i][j]-b[i][j]) for i in range(4) for j in range(4));maxerr=max(maxerr,err);assert err<1e-9
    for k in c["source"]["constraints"]:
        a=mm(fs[k["a"]],mat(k["local_a"]));b=mm(fs[k["b"]],mat(k["local_b"]));pos=math.dist([a[i][3] for i in range(3)],[b[i][3] for i in range(3)])
        # Frobenius rotation difference gives angle without acos cancellation.
        fr=math.sqrt(sum((a[i][j]-b[i][j])**2 for i in range(3) for j in range(3)));ang=2*math.asin(min(1.,fr/(2*math.sqrt(2))))
        v=byr[k["id"]];assert abs(pos-v["position_m"])<1e-9 and abs(ang-v["angle_rad"])<1e-9
        passed=pos<=k["position_tol_m"] and (k["kind"]=="point" or ang<=k["angle_tol_rad"]);assert passed==v["passed"];ok=ok and passed
    assert ok==x["accepted"]==x["go_evaluation"]["accepted"];assert x["passed"]==(ok==c["expected"]);passes+=x["passed"];false+=ok and not c["expected"]
report=dict(rows=len(o),passes=passes,false_accept=false,max_frame_error=maxerr,scope="independent scalar transform, position/rotation and acceptance replay")
(P/"independent-verification.json").write_text(json.dumps(report,sort_keys=True));print("INDEPENDENT",json.dumps(report,sort_keys=True))
