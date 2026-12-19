import hashlib,json,math,os,random,statistics,time
from pathlib import Path
import numpy as np
import scipy
from scipy import sparse
from scipy.linalg import solve_banded
from scipy.sparse.linalg import splu
from fixtures import design,canonical,TOL
OUT=Path("evidence");OUT.mkdir(exist_ok=True)
def arrays(fx):
    d=np.array(fx["diag"],dtype=float);c=np.array(fx["edge"],dtype=float)
    m=d.copy();m[:-1]-=c;m[1:]-=c
    # Subtract a conservative floating-point guard to under-estimate the true row margin.
    margin=float(m.min()-16*np.finfo(float).eps*max(d))
    assert margin>0
    return d,c,margin
def band(d,c):
    ab=np.zeros((3,len(d)));ab[1]=d;ab[0,1:]=-c;ab[2,:-1]=-c
    return ab
def sp(d,c):
    return sparse.diags([-c,d,-c],[-1,0,1],shape=(len(d),len(d)),format="csc")
def rvec(d,c,x,f):
    r=d*x-f;r[:-1]-=c*x[1:];r[1:]-=c*x[:-1]
    return r
def metrics(d,c,margin,x,f):
    assert np.isfinite(x).all()
    residual=float(np.max(np.abs(rvec(d,c,x,f))))
    # Strict diagonal dominance gives infinity-norm forward-error certificate.
    bound=residual/margin
    return residual,bound,bool(residual<=TOL and bound<=TOL)
def write(cell,d,rows,neg):
    (OUT/"design.json").write_text(canonical(d))
    (OUT/"observations.json").write_text(canonical(rows))
    (OUT/"negative-controls.json").write_text(canonical(neg))
    summary=[]
    for s in ["screen","holdout"]:
        for m in d["methods"]:
            rr=[r for r in rows if r["fixture"].startswith(s) and r["method"]==m]
            summary.append(dict(split=s,method=m,n=len(rr),passed=sum(r["accepted"] for r in rr),fallback=sum(r.get("fallback",False) for r in rr),worst_residual=max(r["residual"] for r in rr),worst_bound=max(r["bound"] for r in rr),median_work_dof=statistics.median(r["work_dof"] for r in rr),median_solve_ns=statistics.median(r["solve_ns"] for r in rr),median_setup_ns=statistics.median(r.get("setup_ns",0) for r in rr),median_matrix_bytes=statistics.median(r["matrix_bytes"] for r in rr)))
    receipt=dict(source_sha=os.environ["SOURCE_REVISION"],cell=cell,python=__import__("sys").version.split()[0],numpy=np.__version__,scipy=scipy.__version__,rows=len(rows),summary=summary,negative=neg,scope=d["scope"])
    for f in ["design","observations","negative-controls"]:receipt[f+"_sha256"]=hashlib.sha256((OUT/(f+".json")).read_bytes()).hexdigest()
    (OUT/"receipt.json").write_text(canonical(receipt))
    print(json.dumps(receipt,indent=2))
def row(fx,load,method,x,d,c,margin,f,**extras):
    residual,bound,accepted=metrics(d,c,margin,x,f)
    return dict(fixture=fx["id"],load=load["id"],method=method,vector=x.tolist(),residual=residual,bound=bound,margin=margin,accepted=accepted,**extras)
