"""Mature bounded SciPy backend; exact R5 Go evaluator admits final results."""
import os,sys,json,math,hashlib,itertools,random,copy,time,subprocess
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rigvnext-r6/solver"))
from experiment import frame,joint,frames,chart,q,fm,matrix,constraints,invoke
P=Path("evidence");P.mkdir(exist_ok=True)
CAP=900
METHODS=["trf_single","trf_two","dogbox_single","dogbox_two"]
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def write(n,x):(P/n).write_text(canon(x))
def fixture(g,mode,seed):
    a=.065+.025*g;sign=1 if seed==0 else -1
    js=[joint("base","","fixed",frame((.13,-.09,.21),(.25,-.31,.17+g*.09))),
        joint("hinge","base","revolute",frame((a,.12,.02),(.12,-.23,.32)),(0,0,1),-.8,.8),
        joint("slider","hinge","prismatic",frame((.02,.12+.02*g,.04),(.35,.15,.23)),(1,0,0),-.08,.08),
        joint("ball","slider","spherical",frame((.015,.13,.025),(.15,.23,-.27))),
        joint("free","","free",frame((-.12,.15,.11),(.22,-.13,.37)))]
    true=dict(coordinates={"hinge":[sign*(.61+.055*g)],"slider":[sign*(.057+.008*g)],"ball":q(np.array([.37,-.34,.27])*sign),"free":[.045*sign,-.04,.025]+q(np.array([.31,.19,-.32])*sign)})
    s=dict(schema="oneirifact.rig/v0.2",joints=js,constraints=[]);fs=frames(s,true)
    def target(i,k,offset=0):
        local=frame((.013,-.009,.017),(.11,-.19,.07))
        m=fs[i]@matrix(local);m=m.copy();m[0,3]+=offset;id=f"target_{len(s['constraints'])}"
        s["joints"].append(joint(id,"","fixed",fm(m)));s["constraints"].append(dict(id=f"c{len(s['constraints'])}",kind=k,a=i,b=id,local_a=local,local_b=frame(),position_tol_m=1e-7,angle_tol_rad=1e-7 if k=="frame" else 0))
    target("ball","frame");target("free","point" if mode=="point_rank" else "frame")
    if mode=="redundant":target("ball","frame")
    if mode=="inconsistent":target("ball","frame",.018)
    init=dict(coordinates={"hinge":[-.55*sign],"slider":[-.06*sign],"ball":q(np.array([-.29,.25,-.17])*sign),"free":[-.04*sign,.035,-.025]+q(np.array([-.23,-.15,.22])*sign)})
    random.Random(20261204+g*3+seed).shuffle(s["joints"])
    return s,init,true
def limitcase(g,seed):
    sign=1 if seed==0 else -1;rest=frame((.1,.2,-.1),(.2+g*.1,-.3,.4));m=matrix(rest);m[:3,3]+=m[:3,:3]@np.array([.09*sign,0,0])
    s=dict(schema="oneirifact.rig/v0.2",joints=[joint("slide","","prismatic",rest,(1,0,0),-.08,.08),joint("target","","fixed",fm(m))],constraints=[dict(id="c0",kind="frame",a="slide",b="target",local_a=frame(),local_b=frame(),position_tol_m=1e-7,angle_tol_rad=1e-7)])
    return s,dict(coordinates={"slide":[0.]}),None
def neutral(s,p):
    z={"source_revision":p["source_revision"],"coordinates":{}}
    for j in s["joints"]:
        k=j["kind"]
        if k in ["revolute","prismatic"]:z["coordinates"][j["id"]]=[float(np.clip(0.,j["min"],j["max"]))]
        elif k=="spherical":z["coordinates"][j["id"]]=[1.,0.,0.,0.]
        elif k=="free":z["coordinates"][j["id"]]=[0.,0.,0.,1.,0.,0.,0.]
    return z
class EndTrial(Exception):pass
def trial(s,p,method,budget):
    x,lo,hi,pose=chart(s,p);calls=0;best=None;score=math.inf;why="optimizer_return"
    def fun(z):
        nonlocal calls,best,score,why
        if calls>=budget:why="budget";raise EndTrial()
        calls+=1
        pp=pose(z);r,ph=constraints(s,pp);cost=float(r@r)
        if cost<score:score=cost;best=pp
        if all(v["passed"] for v in ph):best=pp;why="physical_gate";raise EndTrial()
        return r
    success=False
    try:
        fit=least_squares(fun,x,bounds=(lo,hi),method=method,jac="2-point",max_nfev=budget,ftol=1e-12,gtol=1e-12,xtol=1e-12,x_scale="jac");success=bool(fit.success)
    except EndTrial:pass
    assert best is not None and 0<calls<=budget
    r,ph=constraints(s,best)
    return best,dict(calls=calls,reason=why,optimizer_success=success,cost=float(r@r),physical_pass=all(v["passed"] for v in ph))
def solve(s,p,m):
    method,strategy=m.split("_");starts=[p] if strategy=="single" else [p,neutral(s,p)];traces=[];best=None;bestcost=math.inf
    for start in starts:
        budget=CAP if strategy=="single" else CAP//2
        candidate,trace=trial(s,start,method,budget);traces.append(trace)
        if trace["cost"]<bestcost or trace["physical_pass"]:best=candidate;bestcost=trace["cost"]
        if trace["physical_pass"]:break
    return best,traces
def main():
    rig=sys.argv[1];cases=[]
    for g,mode,seed in itertools.product(range(3),["full","redundant","point_rank","inconsistent","limit"],range(2)):
        s,p,t=limitcase(g,seed) if mode=="limit" else fixture(g,mode,seed)
        rc,rev,err=invoke(rig,"revision",dict(source=s,pose=dict(source_revision="",coordinates=p["coordinates"])));assert rc==0,err;p["source_revision"]=rev.strip()
        if t:t["source_revision"]=rev.strip()
        expected=mode not in ["limit","inconsistent"]
        if expected:assert all(x["passed"] for x in constraints(s,t)[1])
        cases.append(dict(id=f"g{g}-{mode}-{seed}",geometry=g,split="holdout" if g==2 else "screen",mode=mode,source=s,initial=p,reference=t,expected=expected))
    design=dict(schema="bounded-spatial-backend/v1",methods=METHODS,cases=cases,seed=20261204,actual_objective_residual_calls_cap=CAP,scope="fresh manufactured spatial constraints; typed Go acceptance; no general infeasibility or anatomical qualification")
    write("design.json",design);jobs=list(itertools.product(cases,METHODS));random.Random(20261204).shuffle(jobs);rows=[]
    for c,m in jobs:
        s,p=c["source"],c["initial"];start=time.perf_counter_ns();candidate,traces=solve(s,p,m);wall=time.perf_counter_ns()-start
        calls=sum(x["calls"] for x in traces);assert calls<=CAP
        rc,raw,err=invoke(rig,"eval",dict(source=s,pose=candidate));assert rc in [0,3],err;ev=json.loads(raw);ph=constraints(s,candidate)[1];ok=all(x["passed"] for x in ph);assert ok==ev["accepted"]
        body=dict(schema="bounded-backend-result/v1",source_revision=p["source_revision"],initial_pose_sha256=digest(p),candidate_pose_sha256=digest(candidate),method=m,actual_objective_residual_calls=calls,cap=CAP,disposition="ACCEPTED_KINEMATIC" if ok else "HELD_UNSOLVED")
        rows.append(dict(case=c["id"],method=m,expected=c["expected"],accepted=ok,passed=ok==c["expected"],pose=candidate,physical=ph,go_evaluation=ev,stats=dict(calls=calls,trials=traces),wall_ns=wall,typed_result=body,typed_result_sha256=digest(body)))
    write("observations.json",rows);(P/"tmp.json").unlink(missing_ok=True)
    summ=[]
    for m in METHODS:
        a=[x for x in rows if x["method"]==m];summ.append(dict(method=m,n=len(a),passes=sum(x["passed"] for x in a),solved=sum(x["accepted"] for x in a),false_accept=sum(x["accepted"] and not x["expected"] for x in a),false_hold=sum(x["expected"] and not x["accepted"] for x in a),holdout_passes=sum(x["passed"] for x in a if x["case"].startswith("g2-")),median_calls=float(np.median([x["stats"]["calls"] for x in a])),max_calls=max(x["stats"]["calls"] for x in a),median_wall_ms=float(np.median([x["wall_ns"] for x in a])/1e6),second_start=sum(len(x["stats"]["trials"])==2 for x in a)))
    rec=dict(source_sha=os.environ["SOURCE_REVISION"],parent_core_blob="5772f185c855b1b0a39c0710e27d12c3016b71c5",rows=len(rows),summary=summ,scope=design["scope"],design_sha256=hashlib.sha256((P/"design.json").read_bytes()).hexdigest(),observations_sha256=hashlib.sha256((P/"observations.json").read_bytes()).hexdigest())
    write("receipt.json",rec);print("RECEIPT",canon(rec))
if __name__=="__main__":main()
