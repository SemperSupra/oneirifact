"""Original embedded-3D nonlinear four-bar diagnostic; not anatomical calibration."""
import os,json,math,random,itertools,hashlib,time
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
P=Path("evidence");P.mkdir(exist_ok=True)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
METHODS=["trf_analytic","trf_3point","dogbox_analytic","unguarded_exit"]
TOL=1e-7
def design():
    cases=[]
    for split,geoms in [("screen",[(.30,.25),(.43,.16)]),("holdout",[(.18,.14)])]:
        for gi,(l,r) in enumerate(geoms):
            R=Rotation.from_euler("xyz",[.31+gi*.2,-.37,.67+gi*.25]).as_matrix()
            for reg,d in [("inner_outside",abs(l-r)-.005),("inner_near",abs(l-r)+1e-5),("mid",(abs(l-r)+l+r)/2),("outer_near",l+r-1e-5),("outer_outside",l+r+.005)]:
                for s,mode in itertools.product([-1,1],["independent","redundant","inconsistent"]):
                    cases.append(dict(id=f"{split}-{gi}-{reg}-{s}-{mode}",split=split,l=l,r=r,d=d,branch=s,mode=mode,frame=R.tolist(),origin=[.07,-.12,.23]))
    return dict(schema="fourbar-embedded-3d/v1",methods=METHODS,cases=cases,seed=20261204,closure_tol_m=TOL,branch_tol_m=1e-8,reference_tol_m=1e-5,scope="planar nonlinear four-bar endpoint closure embedded in arbitrary proper 3D frame; not general six-DOF joint/contact or anatomy")
def evaluate(f,m):
    l,r,d,s=f["l"],f["r"],f["d"],f["branch"]
    R=np.array(f["frame"]);origin=np.array(f["origin"]);u,v=R[:,0],R[:,1]
    A=origin;B=A+d*u
    def endpoints(q):
        a,b=q
        return A+l*(math.cos(a)*u+math.sin(a)*v),B+r*(math.cos(b)*u+math.sin(b)*v)
    def fun(q):
        a,b=endpoints(q);z=a-b
        return z if f["mode"]=="independent" else np.r_[z,z+(0.002*u if f["mode"]=="inconsistent" else 0)]
    def jac(q):
        a,b=q;J=np.column_stack([l*(-math.sin(a)*u+math.cos(a)*v),-r*(-math.sin(b)*u+math.cos(b)*v)])
        return J if f["mode"]=="independent" else np.vstack([J,J])
    q0=np.array([.8,2.2])*s
    h=1e-6;fd=np.column_stack([(fun(q0+np.eye(2)[i]*h)-fun(q0-np.eye(2)[i]*h))/(2*h) for i in range(2)])
    row=dict(case=f["id"],method=m,jacobian_fd_error=float(np.max(abs(fd-jac(q0)))),status="NOT_RUN",solver_success=None,q=None,claimed_accept=False)
    feasible=abs(l-r)<=d<=l+r and f["mode"]!="inconsistent"
    if m!="unguarded_exit" and not feasible:
        row["status"]="INCONSISTENT" if f["mode"]=="inconsistent" else "UNREACHABLE";row["gate_pass"]=True;return row
    if m=="unguarded_exit":bounds=(-np.pi,np.pi);meth="trf";j="2-point"
    else:bounds=([0,0],[np.pi,np.pi]) if s>0 else ([-np.pi,-np.pi],[0,0]);meth="dogbox" if m.startswith("dogbox") else "trf";j=jac if m.endswith("analytic") else "3-point"
    t=time.perf_counter_ns();fit=least_squares(fun,q0,jac=j,method=meth,bounds=bounds,max_nfev=150,ftol=1e-13,gtol=1e-13,xtol=1e-13)
    a,b=endpoints(fit.x);res=float(np.max(np.abs(fun(fit.x))));branch_y=float((a-A)@v)
    err=None
    if feasible:
        x=(l*l-r*r+d*d)/(2*d);y=s*math.sqrt(max(0,l*l-x*x));ref=A+x*u+y*v;err=float(np.linalg.norm(a-ref))
    ok=feasible and res<=TOL and branch_y*s>=-1e-8 and err<=1e-5
    claimed=bool(fit.success) if m=="unguarded_exit" else bool(ok)
    row.update(status="SOLVED" if claimed else "HELD_SOLVER",solver_success=bool(fit.success),claimed_accept=claimed,q=fit.x.tolist(),p=a.tolist(),q_endpoint=b.tolist(),residual_m=res,branch_y_m=branch_y,reference_error_m=err,smallest_jacobian_singular=float(np.linalg.svd(jac(fit.x),compute_uv=False)[-1]),nfev=int(fit.nfev),wall_ns=time.perf_counter_ns()-t,gate_pass=bool((claimed and ok) or (not claimed and not feasible)))
    return row
def main():
    d=design();(P/"design.json").write_text(canon(d));jobs=list(itertools.product(d["cases"],METHODS));random.Random(d["seed"]).shuffle(jobs)
    rows=[evaluate(f,m) for f,m in jobs];(P/"observations.json").write_text(canon(rows))
    fs={f["id"]:f for f in d["cases"]};summary=[]
    for m in METHODS:
        a=[r for r in rows if r["method"]==m];summary.append(dict(method=m,rows=len(a),passes=sum(r["gate_pass"] for r in a),solved=sum(r["claimed_accept"] for r in a),false_accept=sum(r["claimed_accept"] and not r["gate_pass"] for r in a),correct_precheck=sum(r["status"] in ["INCONSISTENT","UNREACHABLE"] for r in a),held=sum(r["status"]=="HELD_SOLVER" for r in a),holdout_passes=sum(r["gate_pass"] for r in a if fs[r["case"]]["split"]=="holdout"),worst_jacobian_fd_error=max(r["jacobian_fd_error"] for r in a)))
    receipt=dict(source_sha=os.environ["SOURCE_REVISION"],cell="closure",rows=len(rows),summary=summary,scope=d["scope"])
    for n in ["design","observations"]:receipt[n+"_sha256"]=hashlib.sha256((P/(n+".json")).read_bytes()).hexdigest()
    (P/"receipt.json").write_text(canon(receipt));print("RECEIPT",canon(receipt))
if __name__=="__main__":main()
