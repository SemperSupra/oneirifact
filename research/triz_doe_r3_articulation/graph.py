import json,sys,os,time,resource,subprocess,random,statistics,hashlib
from pathlib import Path
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu,cg,LinearOperator
from scipy.sparse.csgraph import connected_components
from scipy.linalg import solve_banded
from design import graph_design,target,rhs,canonical,TOL
OUT=Path("evidence");OUT.mkdir(exist_ok=True)
def matrix(f):
    n=f["n"];diag=np.array(f["anchor"]);rr=[];cc=[];vv=[]
    for i,j,w in f["edges"]:
        diag[i]+=w;diag[j]+=w;rr.extend([i,j]);cc.extend([j,i]);vv.extend([-w,-w])
    rr.extend(range(n));cc.extend(range(n));vv.extend(diag)
    return sparse.coo_matrix((vv,(rr,cc)),shape=(n,n)).tocsc()
def bytes_sparse(A):return A.data.nbytes+A.indices.nbytes+A.indptr.nbytes
def factor_bytes(f):return bytes_sparse(f.L)+bytes_sparse(f.U)+f.perm_r.nbytes+f.perm_c.nbytes
def prep(f,method):
    A=matrix(f);n=f["n"];t=time.perf_counter_ns();sep=[];sizes=[];retained=0;iters=[]
    if method=="sparse_reuse":
        fac=splu(A);solve=fac.solve;retained=bytes_sparse(A)+factor_bytes(fac)
    elif method=="banded":
        co=A.tocoo();bw=int(np.max(np.abs(co.row-co.col)));ab=np.zeros((2*bw+1,n))
        ab[bw+co.row-co.col,co.col]=co.data
        solve=lambda b:solve_banded((bw,bw),ab,b);retained=bytes_sparse(A)+ab.nbytes
    elif method=="cg_jacobi":
        inv=1/A.diagonal();M=LinearOperator(A.shape,matvec=lambda z:inv*z)
        def solve(b):
            k=[0]
            x,info=cg(A,b,rtol=1e-11,atol=1e-12,maxiter=4*n,M=M,callback=lambda z:k.__setitem__(0,k[0]+1))
            iters.append([k[0],int(info)])
            return x
        retained=bytes_sparse(A)+inv.nbytes
    else:
        sep=np.array(f["separator"]);inside=np.setdiff1d(np.arange(n),sep)
        count,labels=connected_components(A[inside,:][:,inside],directed=False)
        sizes=[int(sum(labels==k)) for k in range(count)]
        assert len(sep)>0 and count>=2 and sum(sizes)+len(sep)==n
        S=A[sep,:][:,sep].toarray();blocks=[];retained=bytes_sparse(A)
        for k in range(count):
            ids=inside[labels==k];F=splu(A[ids,:][:,ids].tocsc());B=A[ids,:][:,sep].toarray();Z=F.solve(B);S-=B.T@Z
            blocks.append((ids,F,B,Z));retained+=factor_bytes(F)+B.nbytes+Z.nbytes+ids.nbytes
        from scipy.linalg import cho_factor,cho_solve
        SF=cho_factor(S,lower=True);retained+=S.nbytes+SF[0].nbytes+sep.nbytes
        def solve(b):
            q=b[sep].copy();ys=[]
            for ids,F,B,Z in blocks:
                y=F.solve(b[ids]);q-=B.T@y;ys.append(y)
            xs=cho_solve(SF,q);out=np.empty(n);out[sep]=xs
            for (ids,F,B,Z),y in zip(blocks,ys):out[ids]=y-Z@xs
            return out
    return A,solve,time.perf_counter_ns()-t,int(retained),len(sep),sizes,iters
def child(f,m):
    A,solve,setup,storage,sep,sizes,iters=prep(f,m);rows=[]
    for q in range(12):
        ref=np.array(target(f["n"],q));b=np.array(rhs(f["anchor"],f["edges"],ref))
        start=time.perf_counter_ns();x=solve(b);ns=time.perf_counter_ns()-start
        residual=float(np.max(np.abs(A@x-b)));err=float(np.max(np.abs(x-ref)))
        rows.append(dict(rhs=q,vector=x.tolist(),residual=residual,error=err,pass_gate=bool(residual<=TOL and err<=TOL),solve_ns=ns))
    return dict(case=f["id"],method=m,setup_ns=setup,retained_array_bytes=storage,peak_process_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,separator_dof=sep,component_sizes=sizes,iterations=iters,rows=rows)
def main():
    des=graph_design();(OUT/"design.json").write_text(canonical(des));by={f["id"]:f for f in des["cases"]}
    if len(sys.argv)>1:
        print(canonical(child(by[sys.argv[1]],sys.argv[2])));return
    rng=random.Random(des["seed"]);obs=[]
    for split in ["screen","holdout"]:
        jobs=[(f["id"],m) for f in des["cases"] if f["split"]==split for m in des["methods"]];rng.shuffle(jobs)
        for i,m in jobs:
            out=subprocess.check_output([sys.executable,__file__,i,m],text=True,timeout=60)
            obs.append(json.loads(out))
            (OUT/"observations.json").write_text(canonical(obs))
    # Negative: a locally exact solve with one omitted graph edge violates original global operator.
    f=des["cases"][-1];A=matrix(f);b=np.array(rhs(f["anchor"],f["edges"],target(f["n"],5)));i,j,w=f["edges"][len(f["edges"])//2];B=A.tolil();B[i,j]=0.;B[j,i]=0.;x=splu(B.tocsc()).solve(b)
    r=float(np.max(np.abs(A@x-b)));assert r>TOL
    neg=dict(case=f["id"],rhs=5,vector=x.tolist(),global_residual=r,dropped_edge=[i,j,w])
    (OUT/"negative.json").write_text(canonical(neg))
    assert len(obs)==len(des["cases"])*len(des["methods"])
    summary=[]
    for m in des["methods"]:
        rr=[o for o in obs if o["method"]==m];flat=[v for o in rr for v in o["rows"]]
        summary.append(dict(method=m,observations=len(flat),passes=sum(v["pass_gate"] for v in flat),holdout_passes=sum(v["pass_gate"] for o in rr if by[o["case"]]["split"]=="holdout" for v in o["rows"]),partition_groups=sum(o["separator_dof"]>0 for o in rr),max_error=max(v["error"] for v in flat),median_setup_us=statistics.median(o["setup_ns"]/1000 for o in rr),median_solve_us=statistics.median(v["solve_ns"]/1000 for v in flat),median_amortized_us={str(k):statistics.median((o["setup_ns"]+sum(v["solve_ns"] for v in o["rows"][:k]))/k/1000 for o in rr) for k in [1,3,12]},median_retained_array_bytes=statistics.median(o["retained_array_bytes"] for o in rr),max_peak_process_rss_kib=max(o["peak_process_rss_kib"] for o in rr)))
    receipt=dict(source_sha=os.environ["SOURCE_REVISION"],cell="graph",groups=len(obs),rows=sum(len(o["rows"]) for o in obs),summary=summary,negative_global_residual=r,scope=des["scope"],timing="separate process per matrix/method; setup excludes fixture assembly; RSS whole child incl libraries; retained arrays exclude temporary objects")
    for f in ["design","observations","negative"]:receipt[f+"_sha256"]=hashlib.sha256((OUT/(f+".json")).read_bytes()).hexdigest()
    (OUT/"receipt.json").write_text(canonical(receipt));print("RECEIPT",canonical(receipt))
if __name__=="__main__":main()
