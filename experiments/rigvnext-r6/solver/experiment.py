"""Frozen spatial constraint DOE: exact R5 core + Gonum and independent SciPy comparator."""
import os,sys,math,json,subprocess,hashlib,itertools,random,copy,time
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares
P=Path("evidence");P.mkdir(exist_ok=True)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def write(n,x):(P/n).write_text(canon(x))
def q(v):return Rotation.from_rotvec(v).as_quat()[[3,0,1,2]].tolist()
def R(q):return Rotation.from_quat(np.asarray(q)[[1,2,3,0]])
def frame(t=(0,0,0),rot=(0,0,0)):return dict(t_m=list(t),q_wxyz=q(rot))
def matrix(f):
    m=np.eye(4);m[:3,:3]=R(f["q_wxyz"]).as_matrix();m[:3,3]=f["t_m"];return m
def fm(M):return dict(t_m=M[:3,3].tolist(),q_wxyz=Rotation.from_matrix(M[:3,:3]).as_quat()[[3,0,1,2]].tolist())
def joint(i,par,k,rest,axis=(0,0,0),lo=0,hi=0):return dict(id=i,parent=par,kind=k,rest=rest,axis=list(axis),min=lo,max=hi)
def frames(s,p):
    out={};pending={j["id"]:j for j in s["joints"]}
    while pending:
        for i,j in list(pending.items()):
            par=j["parent"]
            if par and par not in out:continue
            k=j["kind"];x=p["coordinates"].get(i,[]);m=frame()
            if k=="revolute":m=frame(rot=np.array(j["axis"])*x[0])
            elif k=="prismatic":m=frame(np.array(j["axis"])*x[0])
            elif k=="spherical":m=dict(t_m=[0,0,0],q_wxyz=x)
            elif k=="free":m=dict(t_m=x[:3],q_wxyz=x[3:])
            out[i]=(out[par] if par else np.eye(4))@matrix(j["rest"])@matrix(m);del pending[i];break
        else:raise ValueError("cycle")
    return out
def constraints(s,p):
    fs=frames(s,p);r=[];physical=[]
    for c in s["constraints"]:
        a=fs[c["a"]]@matrix(c["local_a"]);b=fs[c["b"]]@matrix(c["local_b"]);t=a[:3,3]-b[:3,3];rot=Rotation.from_matrix(b[:3,:3].T@a[:3,:3]).as_rotvec();r.extend(t/.1)
        if c["kind"]=="frame":r.extend(rot)
        pos=float(np.linalg.norm(t));angle=float(np.linalg.norm(rot));physical.append(dict(id=c["id"],position_m=pos,angle_rad=angle,passed=pos<=c["position_tol_m"] and (c["kind"]=="point" or angle<=c["angle_tol_rad"])))
    return np.array(r),physical
def make(g,mode,seed):
    a=.07+.02*g
    js=[joint("base","","fixed",frame((.1,-.12,.2),(.3,.1,-.2))),joint("hinge","base","revolute",frame((a,.1,.02),(.1,-.2,.3)),(0,0,1),-.8,.8),joint("slider","hinge","prismatic",frame((.02,.15,.03),(.4,0,.2)),(1,0,0),-.08,.08),joint("ball","slider","spherical",frame((.01,.12,.02),(.1,.2,-.25))),joint("free","","free",frame((-.1,.18,.09),(.2,-.1,.3)))]
    true=dict(coordinates={"hinge":[.35+g*.07],"slider":[.025+g*.005],"ball":q([.24,-.31,.2]),"free":[.04,-.03,.02]+q([.23,.17,-.28])})
    s=dict(schema="oneirifact.rig/v0.2",joints=js,constraints=[]);fs=frames(s,true)
    def target(i,k,offset=0):
        m=fs[i].copy();m[0,3]+=offset;id=f"target_{len(s['constraints'])}";s["joints"].append(joint(id,"","fixed",fm(m)));s["constraints"].append(dict(id=f"c{len(s['constraints'])}",kind=k,a=i,b=id,local_a=frame(),local_b=frame(),position_tol_m=1e-7,angle_tol_rad=1e-7 if k=="frame" else 0))
    target("ball","frame");target("free","point" if mode=="point_rank" else "frame")
    if mode=="redundant":target("ball","frame")
    if mode=="inconsistent":target("ball","frame",.012)
    start=dict(coordinates={"hinge":[-.25 if seed else .02],"slider":[-.03 if seed else .005],"ball":q([-.12,.15,-.1] if seed else [0,0,0]),"free":[-.035,.025,-.015]+q([-.2,.1,.11] if seed else [0,0,0])})
    random.Random(20261204+g+seed).shuffle(s["joints"])
    return s,start,true
def chart(s,p):
    js=sorted([j for j in s["joints"] if j["kind"]!="fixed"],key=lambda j:j["id"]);lo=[];hi=[];x=[]
    for j in js:
        k=j["kind"]
        if k in ["revolute","prismatic"]:lo+=[j["min"]];hi+=[j["max"]];x+=p["coordinates"][j["id"]]
        elif k=="spherical":lo+=[-1.2]*3;hi+=[1.2]*3;x+=[0]*3
        else:lo += [-.4]*3+[-1.2]*3;hi += [.4]*3+[1.2]*3;x+=[0]*6
    def pose(z):
        off=0;v={}
        for j in js:
            k=j["kind"];id=j["id"];a=p["coordinates"][id];n=1 if k in ["revolute","prismatic"] else 3 if k=="spherical" else 6;b=z[off:off+n];off+=n
            if n==1:v[id]=b.tolist()
            elif n==3:v[id]=(R(a)*Rotation.from_rotvec(b)).as_quat()[[3,0,1,2]].tolist()
            else:v[id]=(np.asarray(a[:3])+b[:3]).tolist()+(R(a[3:])*Rotation.from_rotvec(b[3:])).as_quat()[[3,0,1,2]].tolist()
        return dict(source_revision=p["source_revision"],coordinates=v)
    return np.array(x,float),np.array(lo),np.array(hi),pose
def invoke(exe,mode,b):
    f=P/"tmp.json";f.write_text(canon(b));p=subprocess.run([exe,mode,str(f)],capture_output=True,text=True);return p.returncode,p.stdout,p.stderr
def main():
    rig,solve=sys.argv[1:3];cases=[]
    for g,mode,seed in itertools.product(range(3),["full","redundant","point_rank","inconsistent"],range(2)):
        s,p,true=make(g,mode,seed);rc,rev,err=invoke(rig,"revision",dict(source=s,pose=dict(source_revision="",coordinates=p["coordinates"])));assert rc==0,err;p["source_revision"]=rev.strip();true["source_revision"]=rev.strip()
        cases.append(dict(id=f"g{g}-{mode}-{seed}",geometry=g,split="holdout" if g==2 else "screen",mode=mode,source=s,initial=p,reference=true,expected=mode!="inconsistent"))
    design=dict(schema="spatial-closure-doe/v1",methods=["svd","damped","scipy_trf"],cases=cases,seed=20261204,scope="manufactured mixed-coordinate spatial position/orientation closure; no anatomy or generic infeasibility proof");write("design.json",design)
    rows=[];jobs=list(itertools.product(cases,design["methods"]));random.Random(20261204).shuffle(jobs)
    for c,m in jobs:
        s,p=c["source"],c["initial"];start=time.perf_counter_ns()
        if m=="scipy_trf":
            x,lo,hi,pose=chart(s,p);fit=least_squares(lambda z:constraints(s,pose(z))[0],x,bounds=(lo,hi),method="trf",jac="3-point",max_nfev=150,xtol=1e-13,ftol=1e-13,gtol=1e-13);candidate=pose(fit.x);stat=dict(optimizer_success=bool(fit.success),nfev=int(fit.nfev),rank=int(np.linalg.matrix_rank(fit.jac,tol=1e-8)))
        else:
            f=P/"tmp.json";f.write_text(canon(dict(source=s,pose=p,method=m)));pr=subprocess.run([solve,str(f)],capture_output=True,text=True);assert pr.returncode in [0,3],pr.stderr;o=json.loads(pr.stdout);candidate=o["pose"];stat={k:o[k] for k in ["status","steps","rank","variables","evaluations","objective"]};assert (pr.returncode==0)==o["evaluation"]["accepted"]
        elapsed=time.perf_counter_ns()-start
        rc,raw,err=invoke(rig,"eval",dict(source=s,pose=candidate));assert rc in [0,3],err;ev=json.loads(raw);ind=constraints(s,candidate)[1];indok=all(v["passed"] for v in ind)
        assert indok==ev["accepted"],(c["id"],m,ind,ev["residuals"])
        for j in s["joints"]:
            if j["kind"] in ["revolute","prismatic"]:assert j["min"]<=candidate["coordinates"][j["id"]][0]<=j["max"]
        row=dict(case=c["id"],method=m,expected=c["expected"],accepted=indok,passed=indok==c["expected"],pose=candidate,physical=ind,go_evaluation=ev,stats=stat,wall_ns=elapsed);rows.append(row)
    write("observations.json",rows);(P/"tmp.json").unlink(missing_ok=True)
    summ=[]
    for m in design["methods"]:
        a=[r for r in rows if r["method"]==m];summ.append(dict(method=m,n=len(a),passes=sum(r["passed"] for r in a),solved=sum(r["accepted"] for r in a),false_accept=sum(r["accepted"] and not r["expected"] for r in a),holdout_passes=sum(r["passed"] for r in a if r["case"].startswith("g2-")),rank_values=sorted(set(r["stats"]["rank"] for r in a)),max_accepted_pos_m=max((x["position_m"] for r in a if r["accepted"] for x in r["physical"]),default=0),max_accepted_frame_rad=max((x["angle_rad"] for r in a if r["accepted"] for x in r["physical"] if x["id"]!="c1" or "point_rank" not in r["case"]),default=0)))
    rec=dict(source_sha=os.environ["SOURCE_REVISION"],parent_core_blob="5772f185c855b1b0a39c0710e27d12c3016b71c5",rows=len(rows),summary=summ,scope=design["scope"],design_sha256=hashlib.sha256((P/"design.json").read_bytes()).hexdigest(),observations_sha256=hashlib.sha256((P/"observations.json").read_bytes()).hexdigest())
    write("receipt.json",rec);print("RECEIPT",canon(rec))
if __name__=="__main__":main()
