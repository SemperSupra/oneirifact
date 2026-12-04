import hashlib,json,os,random,math,time,statistics
from pathlib import Path
import numpy as np
from scipy.linalg import svd,solve
from scipy import sparse
from scipy.sparse.linalg import spsolve
from design import constraint_design,canonical,TOL
P=Path("evidence");P.mkdir(exist_ok=True)
def method(f,m):
    h=np.array(f["diag"]);C=np.array(f["C"]);b=np.array(f["b"]);d=np.array(f["d"]);n=len(h)
    t=time.perf_counter_ns();U,s,Vh=svd(C,full_matrices=True);rank=int(sum(s>max(C.shape)*np.finfo(float).eps*s[0]));cons=float(np.max(np.abs(d-U[:,:rank]@(U[:,:rank].T@d))))
    status="SOLVED";x=None;lam=None
    if cons>TOL:status="INCONSISTENT"
    elif m=="direct_kkt" and rank<len(d):status="HELD_RANK_DEFICIENT"
    elif m=="direct_kkt":
        A=sparse.bmat([[sparse.diags(h),sparse.csc_matrix(C.T)],[sparse.csc_matrix(C),None]],format="csc")
        z=spsolve(A,np.r_[b,d]);x=z[:n];lam=z[n:]
    elif m=="rank_svd":
        # Particular solution and orthonormal nullspace; minimum energy on nullspace.
        xp=Vh[:rank].T@((U[:,:rank].T@d)/s[:rank]);Z=Vh[rank:].T
        x=xp+Z@solve(Z.T@(h[:,None]*Z),Z.T@(b-h*xp),assume_a="pos")
        lam=U[:,:rank]@((Vh[:rank]@(b-h*x))/s[:rank])
    else:
        # General rank-aware equality Schur complement; multipliers may be nonunique.
        S=(C/h)@C.T;lam=np.linalg.pinv(S,rcond=1e-12)@(C@(b/h)-d);x=(b-C.T@lam)/h
    row=dict(case=f["id"],method=m,rank=rank,rows=len(d),consistency_residual=cons,status=status,solve_ns=time.perf_counter_ns()-t)
    if x is not None:
        row.update(x=x.tolist(),lam=lam.tolist(),constraint_residual=float(np.max(np.abs(C@x-d))),stationarity_residual=float(np.max(np.abs(h*x+C.T@lam-b))),error=float(np.max(np.abs(x-np.array(f["x_reference"])))))
        row["pass_gate"]=max(row["constraint_residual"],row["stationarity_residual"],row["error"])<=TOL
    else:row["pass_gate"]=status=="INCONSISTENT" and f["mode"]=="inconsistent"
    return row
def main():
    d=constraint_design();(P/"design.json").write_text(canonical(d));jobs=[(f,m) for f in d["cases"] for m in d["methods"]];random.Random(d["seed"]).shuffle(jobs)
    obs=[method(f,m) for f,m in jobs];(P/"observations.json").write_text(canonical(obs))
    summary=[]
    for m in d["methods"]:
        a=[r for r in obs if r["method"]==m]
        summary.append(dict(method=m,rows=len(a),solved=sum(r["status"]=="SOLVED" for r in a),inconsistent=sum(r["status"]=="INCONSISTENT" for r in a),held=sum(r["status"]=="HELD_RANK_DEFICIENT" for r in a),passes=sum(r["pass_gate"] for r in a),worst_solution_error=max(r["error"] for r in a if r["status"]=="SOLVED")))
    receipt=dict(source_sha=os.environ["SOURCE_REVISION"],cell="kkt",rows=len(obs),summary=summary,scope=d["scope"])
    for f in ["design","observations"]:receipt[f+"_sha256"]=hashlib.sha256((P/(f+".json")).read_bytes()).hexdigest()
    (P/"receipt.json").write_text(canonical(receipt));print("RECEIPT",canonical(receipt))
if __name__=="__main__":main()
