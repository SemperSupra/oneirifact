"""R12: frozen R10 source event diagnosis and matched segmented interpolation."""
import argparse, sys, time, math, json, subprocess, tempfile
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation, Slerp, RotationSpline
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"rigvnext-r10"))
from adaptive import Model,NAMES,source,canon,maximum,mat
EVENTS=(2.,6.)
BUDGETS=(65,129,257)
METHODS=("slerp","global_spline","event_spline")
PROFILES=("smooth","burst")
GATE=20e-6
# Frozen before execution; independent from R10/R11 and all dyadic key grids.
CAL=(np.arange(64)+math.sqrt(5)/7)/8
HOLD=(np.arange(128)+math.sqrt(3)/7)/16
NEAR=np.array([e+s*h for e in EVENTS for s in (-1,1) for h in (.0007,.0023,.0071,.0137,.0239,.0413,.0731,.1193)])
SPLITS={"calibration":CAL,"new_holdout":HOLD,"event_probe":NEAR}
TIMES=np.concatenate(list(SPLITS.values()))
def rate(m,p,t,h):
    q=lambda x: Rotation.from_quat(source(m,p,x))
    a,b,c=q(t-h),q(t),q(t+h)
    left=(a.inv()*b).as_rotvec()/h
    right=(b.inv()*c).as_rotvec()/h
    return np.linalg.norm(right-left,axis=1)
def diag(m,p):
    rows=[]
    for t in (1.,2.,3.,5.,6.,7.):
        for h in (.001,.0001,.00001):
            jumps=rate(m,p,t,h)
            for j,x in enumerate(jumps):
                rows.append(dict(donor=m.name,profile=p,time=t,step=h,joint=m.names[m.animated[j]],source_event=t in EVENTS,jump_rad_s=float(x)))
    return rows
def pred(m,p,keys,q,method,ts):
    ans=np.empty((len(ts),7,4))
    cuts=[(0.,8.)] if method!="event_spline" else [(0.,2.),(2.,6.),(6.,8.)]
    assigned=np.zeros(len(ts),dtype=bool)
    for a,b in cuts:
        k=(keys>=a)&(keys<=b)
        target=(ts>=a)&(ts<=b)&(~assigned)
        assert k.sum()>=2
        cls=Slerp if method=="slerp" else RotationSpline
        fs=[cls(keys[k],Rotation.from_quat(q[k,j])) for j in range(7)]
        for j,f in enumerate(fs):
            err=(f(keys[k]).inv()*Rotation.from_quat(q[k,j])).magnitude().max()
            assert err<1e-10
            if target.any(): ans[target,j]=f(ts[target]).as_quat()
        assigned[target]=True
    assert assigned.all() and np.isfinite(ans).all()
    return ans
def compare(m,p):
    exact=np.array([source(m,p,float(t)) for t in TIMES])
    ref=np.array([m.skin(x) for x in exact])
    rows=[];sums=[]
    for n in BUDGETS:
        keys=np.linspace(0,8,n)
        assert all(e in keys for e in EVENTS)
        assert min(abs(keys[:,None]-TIMES).ravel())>1e-12
        q=np.array([source(m,p,float(t)) for t in keys])
        assert np.min(np.abs(np.sum(q[1:]*q[:-1],axis=2)))>1e-10
        for method in METHODS:
            start=time.perf_counter()
            est=pred(m,p,keys,q,method,TIMES)
            elapsed=time.perf_counter()-start
            errq=(Rotation.from_quat(est.reshape(-1,4)).inv()*Rotation.from_quat(exact.reshape(-1,4))).magnitude().reshape(-1,7)
            rs=[];pos=0
            for split,ts in SPLITS.items():
                for t in ts:
                    err=np.linalg.norm(m.skin(est[pos])-ref[pos],axis=1)
                    assert np.isfinite(err).all()
                    rs.append(dict(donor=m.name,profile=p,method=method,keys=n,split=split,time=float(t),event_distance_s=min(abs(t-e) for e in EVENTS),max_error_m=float(err.max()),rms_error_m=float(np.sqrt(np.mean(err*err))),max_rotation_error_rad=float(errq[pos].max())))
                    pos+=1
            rows+=rs
            summaries={}
            for split in SPLITS:
                r=[x for x in rs if x["split"]==split]
                summaries[split]=dict(count=len(r),max_m=max(x["max_error_m"] for x in r),worst_time=max(r,key=lambda x:x["max_error_m"])["time"])
            near=[x for x in rs if x["split"]=="new_holdout" and x["event_distance_s"]<=.125]
            far=[x for x in rs if x["split"]=="new_holdout" and x["event_distance_s"]>.125]
            sums.append(dict(donor=m.name,profile=p,keys=n,method=method,splits=summaries,near_count=len(near),far_count=len(far),near_max_m=max(x["max_error_m"] for x in near),far_max_m=max(x["max_error_m"] for x in far),fit_and_quaternion_evaluate_s=elapsed))
    return rows,sums
def go_checks(m,p,rig):
    rows=[]
    times=[float(HOLD[i]) for i in (0,15,31,47,63,79,95,127)]
    with tempfile.TemporaryDirectory() as tmp:
        bundle=Path(tmp)/"bundle.json"
        for t in times:
            q=source(m,p,t)
            pose=dict(source_revision=m.doc["source_revision"],coordinates={m.names[i]:v[[3,0,1,2]].tolist() for i,v in zip(m.animated,q)})
            bundle.write_text(canon(dict(source=m.doc["source"],pose=pose)))
            ev=json.loads(subprocess.check_output([str(rig),"eval",str(bundle)],text=True,timeout=10))
            assert ev["accepted"] and ev["source_revision"]==m.doc["source_revision"]
            fs={x["id"]:x for x in ev["frames"]}
            assert set(fs)==set(m.names)
            v=m.skin_delta(np.array([mat(fs[i]["delta"]) for i in m.names]))
            e=maximum(v,m.skin(q));assert e<1e-8
            rows.append(dict(donor=m.name,profile=p,time=t,max_m=e))
    return rows
def main():
    a=argparse.ArgumentParser();a.add_argument("source",type=Path);a.add_argument("output",type=Path);a.add_argument("--rig",required=True,type=Path);p=a.parse_args();p.output.mkdir(parents=True,exist_ok=True)
    rows=[];sums=[];diagnostic=[];go=[];baselines=[]
    for name in NAMES:
        m=Model(p.source,name);baselines.append(dict(donor=name,prior_go_replay_max_m=m.baseline))
        for profile in PROFILES:
            diagnostic+=diag(m,profile)
            r,s=compare(m,profile);rows+=r;sums+=s;go+=go_checks(m,profile,p.rig)
    assert len(sums)==36 and len(rows)==36*len(TIMES) and len(go)==32
    assert len({(r["donor"],r["profile"],r["method"],r["keys"],r["split"],r["time"]) for r in rows})==len(rows)
    diagnostics=[]
    for donor in NAMES:
        for profile in PROFILES:
            rr=[r for r in diagnostic if r["donor"]==donor and r["profile"]==profile]
            diagnostics.append(dict(donor=donor,profile=profile,steps=[dict(step=h,event_max_jump_rad_s=max(x["jump_rad_s"] for x in rr if x["step"]==h and x["source_event"]),control_max_jump_rad_s=max(x["jump_rad_s"] for x in rr if x["step"]==h and not x["source_event"])) for h in (.001,.0001,.00001)]))
    selections=[]
    for donor in NAMES:
        for profile in PROFILES:
            for n in BUDGETS:
                rr=[r for r in sums if (r["donor"],r["profile"],r["keys"])==(donor,profile,n)]
                selected=min(rr,key=lambda r:(r["splits"]["calibration"]["max_m"],r["method"]))
                selections.append(dict(donor=donor,profile=profile,keys=n,calibration_selected_method=selected["method"],holdout_pass=selected["splits"]["new_holdout"]["max_m"]<=GATE,holdout_max_m=selected["splits"]["new_holdout"]["max_m"]))
    receipt=dict(scope="R10 authored piecewise trajectory on actual admitted donor weights; sampled comparison, not biological, continuous, Blender or native product acceptance",events_s=EVENTS,event_basis="phase=1-cos(pi*t/4) crosses archived SLERP knot phase=1 at t=2 and6; observed angular-rate jump witnesses",gate_m=GATE,budgets=BUDGETS,methods=METHODS,splits={k:v.tolist() for k,v in SPLITS.items()},rows=len(rows),full_vertex_comparisons=len(rows)*13380,diagnostic_rows=len(diagnostic),diagnostic_summary=diagnostics,summary=sums,selections=selections,go_controls=go,go_max_m=max(x["max_m"] for x in go),prior_go_baselines=baselines)
    for name,value in (("observations",rows),("rate-diagnostic",diagnostic),("receipt",receipt)):
        (p.output/(name+".json")).write_text(canon(value))
    print("R12 EVENT",canon(dict(rows=len(rows),full_vertex_comparisons=receipt["full_vertex_comparisons"],diagnostic_summary=diagnostics,go_max_m=receipt["go_max_m"],selections=selections,summary=[dict(donor=x["donor"],profile=x["profile"],keys=x["keys"],method=x["method"],new_holdout_max_m=x["splits"]["new_holdout"]["max_m"],event_probe_max_m=x["splits"]["event_probe"]["max_m"],near_max_m=x["near_max_m"],far_max_m=x["far_max_m"]) for x in sums])))
if __name__=="__main__":main()
