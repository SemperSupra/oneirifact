"""Adaptive support by certified global residual, with explicit budget/fallback."""
import itertools,random,time,math
from common import *
def local(d,c,f,idx):
    # Contiguous blocks of the principal submatrix; preserve full diagonal.
    x=np.zeros(len(d));ii=np.flatnonzero(idx)
    if not len(ii):return x
    for block in np.split(ii,np.where(np.diff(ii)>1)[0]+1):
        lo=int(block[0]);hi=int(block[-1])+1
        x[lo:hi]=solve_banded((1,1),band(d[lo:hi],c[lo:hi-1]),f[lo:hi])
    return x
def support(n,p,r):
    mask=np.zeros(n,dtype=bool)
    for k in p:mask[max(0,k-r):min(n,k+r+1)]=True
    return mask
def main():
    des=design("adaptive");rows=[];rng=random.Random(des["seed"])
    for split in ["screen","holdout"]:
        jobs=[(fx,load,m) for fx in des["fixtures"] if fx["split"]==split for load in fx["loads"] for m in des["methods"]];rng.shuffle(jobs)
        for fx,load,m in jobs:
            d,c,margin=arrays(fx);n=len(d);f=np.array(load["f"]);p=np.flatnonzero(f);trace=[];work=0;peak=0;fallback=False
            start=time.perf_counter_ns()
            if m=="full_sparse":
                A=sp(d,c);x=splu(A).solve(f);work=n;peak=A.data.nbytes+A.indices.nbytes+A.indptr.nbytes
            elif m=="full_banded":
                ab=band(d,c);x=solve_banded((1,1),ab,f);work=n;peak=ab.nbytes
            elif m.startswith("fixed"):
                radius=int(m[5:]);idx=support(n,p,radius);active=int(idx.sum());x=local(d,c,f,idx);work=active;peak=24*active
                residual,bound,ok=metrics(d,c,margin,x,f);trace.append(dict(radius=radius,active=active,residual=residual,bound=bound))
            else:
                cap=int(m.split("_")[0][8:]);limit=max(1,int(math.floor(n*cap/100)))
                radius=4;x=np.zeros(n)
                while True:
                    idx=support(n,p,radius);active=int(idx.sum())
                    if active>limit:
                        if m.endswith("_fallback") or cap==100:
                            ab=band(d,c);x=solve_banded((1,1),ab,f);work+=n;peak=max(peak,ab.nbytes);fallback=True
                        break
                    x=local(d,c,f,idx);work+=active;peak=max(peak,24*active)
                    residual,bound,ok=metrics(d,c,margin,x,f);trace.append(dict(radius=radius,active=active,residual=residual,bound=bound))
                    if ok or active==n:break
                    radius*=2
            elapsed=time.perf_counter_ns()-start
            rr=row(fx,load,m,x,d,c,margin,f,trace=trace,work_dof=work,matrix_bytes=int(peak),solve_ns=elapsed,fallback=fallback)
            # Held local budget is a diagnostic result, not a workflow failure.
            rows.append(rr)
    assert len(rows)==16*3*len(des["methods"])
    assert all(r["accepted"] for r in rows if r["method"] in ["full_sparse","full_banded","adaptive25_fallback","adaptive50_fallback","adaptive100"])
    neg=[]
    fx=next(f for f in des["fixtures"] if f["id"]=="screen-96-strong");d,c,margin=arrays(fx);f=np.array(fx["loads"][0]["f"]);idx=support(len(d),np.flatnonzero(f),4);x=local(d,c,f,idx)
    r=rvec(d,c,x,f);localres=float(np.max(np.abs(r[idx])));globalres=float(np.max(np.abs(r)))
    assert localres<TOL and globalres>TOL
    neg.append(dict(id="local-only-residual-false-accept",fixture=fx["id"],load="single",vector=x.tolist(),mask=idx.tolist(),local_residual=localres,global_residual=globalres,detected=True))
    write("adaptive",des,rows,neg)
if __name__=="__main__":main()
