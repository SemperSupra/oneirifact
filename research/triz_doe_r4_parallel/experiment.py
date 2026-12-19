"""Actual thread-parallel exact Schur decomposition on original SPD graph fixtures."""
import os,sys,math,itertools,json,random,time,hashlib,resource,threading,subprocess,statistics
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu
from scipy.linalg import cho_factor,cho_solve
from scipy.sparse.csgraph import connected_components
P=Path("evidence");P.mkdir(exist_ok=True)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
METHODS=["full_sparse","schur1","schur2","schur4"]
def design():
    fs=[]
    for split,shapes in [("screen",[(24,24),(48,48),(10,10,10)]),("holdout",[(36,40),(12,12,12)])]:
        for shape in shapes:
            for strong in [False,True]:
                fs.append(dict(id=f"{split}-{'x'.join(map(str,shape))}-{int(strong)}",split=split,shape=shape,strong=strong))
    return dict(schema="parallel-schur-doe/v1",methods=METHODS,cases=fs,rhs=12,repetitions=2,seed=20261204,tol=1e-6,scope="manufactured SPD grid graph, actual thread concurrency; not whole-body mechanics")
def fixture(f):
    shape=f["shape"];cs=list(itertools.product(*[range(n) for n in shape]));idx={c:i for i,c in enumerate(cs)};n=len(cs)
    a=np.array([.2+.13*((i*5+3)%11) for i in range(n)]);edges=[]
    for i,c in enumerate(cs):
        for k in range(len(shape)):
            if c[k]+1<shape[k]:
                v=list(c);v[k]+=1;j=idx[tuple(v)];edges.append((i,j,(30. if f["strong"] else .3)*(.6+.1*((len(edges)*7+1)%9))))
    diag=a.copy();rr=[];cc=[];vv=[]
    for i,j,w in edges:diag[i]+=w;diag[j]+=w;rr.extend([i,j]);cc.extend([j,i]);vv.extend([-w,-w])
    rr.extend(range(n));cc.extend(range(n));vv.extend(diag);A=sparse.coo_matrix((vv,(rr,cc)),shape=(n,n)).tocsc()
    sep=[i for i,c in enumerate(cs) if c[0] in [shape[0]//4,shape[0]//2,3*shape[0]//4]]
    return A,np.array(sep),a,edges
def ref(n,k):return np.array([.2*math.sin((i+1)*(k+1)/n*math.pi)+.01*k if k%2 else ((i*13+k*7)%29-14)/40 for i in range(n)])
def sz(A):return A.data.nbytes+A.indices.nbytes+A.indptr.nbytes
def fsz(F):return sz(F.L)+sz(F.U)+F.perm_c.nbytes+F.perm_r.nbytes
def event(fn,k):
    t=time.perf_counter_ns();out=fn();return out,dict(block=k,thread=threading.get_ident(),start=t,end=time.perf_counter_ns())
def child(f,m,rep):
    wall=time.perf_counter_ns();A,sep,a,edges=fixture(f);n=len(a);assembly=time.perf_counter_ns()-wall
    X=np.column_stack([ref(n,k) for k in range(12)]);B=A@X;events=[];sizes=[];retained=sz(A);t=time.perf_counter_ns()
    if m=="full_sparse":
        F=splu(A);retained+=fsz(F);solver=F.solve;part=0;setup=time.perf_counter_ns()-t
        t=time.perf_counter_ns();Y=solver(B);solve=time.perf_counter_ns()-t
    else:
        workers=int(m[-1]);inside=np.setdiff1d(np.arange(n),sep);nc,labs=connected_components(A[inside,:][:,inside],directed=False)
        assert nc==4 and len(sep)>0;blocks=[inside[labs==i] for i in range(nc)];sizes=list(map(len,blocks));part=len(sep)
        pool=ThreadPoolExecutor(max_workers=workers) if workers>1 else None
        def mapping(fn,items,stage):
            def run(x):
                i,v=x;return event(lambda:fn(v),i)
            results=list(pool.map(run,enumerate(items))) if pool else [run(x) for x in enumerate(items)]
            for _,e in results:e["stage"]=stage;events.append(e)
            return [x for x,_ in results]
        def prepare(ids):
            L=splu(A[ids,:][:,ids].tocsc());allB=A[ids,:][:,sep].tocsc();sel=np.flatnonzero(np.diff(allB.indptr));C=allB[:,sel].toarray();Z=L.solve(C)
            return ids,L,sel,C,Z
        try:
            factors=mapping(prepare,blocks,"factor")
            S=A[sep,:][:,sep].toarray()
            for ids,L,sel,C,Z in factors:
                S[np.ix_(sel,sel)]-=C.T@Z;retained+=fsz(L)+ids.nbytes+sel.nbytes+C.nbytes+Z.nbytes
            SF=cho_factor(S,lower=True);retained+=S.nbytes+SF[0].nbytes+sep.nbytes
            setup=time.perf_counter_ns()-t;t=time.perf_counter_ns()
            ys=mapping(lambda x:x[1].solve(B[x[0],:]),factors,"interior_solve");b=B[sep,:].copy()
            for (_,_,sel,C,_),y in zip(factors,ys):b[sel,:]-=C.T@y
            s=cho_solve(SF,b);Y=np.empty_like(B);Y[sep,:]=s
            for (ids,L,sel,C,Z),y in zip(factors,ys):Y[ids,:]=y-Z@s[sel,:]
            solve=time.perf_counter_ns()-t
        finally:
            if pool:pool.shutdown(wait=True)
    total=time.perf_counter_ns()-wall
    rows=[]
    for k in range(12):
        err=float(np.max(np.abs(Y[:,k]-X[:,k])));res=float(np.max(np.abs((A@Y[:,k])-B[:,k])))
        rows.append(dict(rhs=k,vector=Y[:,k].tolist(),error=err,residual=res,passed=bool(err<=1e-6 and res<=1e-6)))
    return dict(case=f["id"],method=m,rep=rep,n=n,assembly_ns=assembly,setup_ns=setup,batch_solve_ns=solve,end_to_end_ns=total,retained_bytes=int(retained),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,separator_dof=part,components=sizes,events=events,rows=rows)
def main():
    d=design();by={f["id"]:f for f in d["cases"]}
    if len(sys.argv)>1:print(canon(child(by[sys.argv[1]],sys.argv[2],int(sys.argv[3]))));return
    (P/"design.json").write_text(canon(d));jobs=[(f["id"],m,r) for f in d["cases"] for m in METHODS for r in range(2)];random.Random(d["seed"]).shuffle(jobs);o=[]
    for fid,m,r in jobs:
        x=subprocess.check_output([sys.executable,__file__,fid,m,str(r)],text=True,timeout=60);o.append(json.loads(x))
    (P/"observations.json").write_text(canon(o));summary=[]
    for m in METHODS:
        a=[x for x in o if x["method"]==m];rs=[z for x in a for z in x["rows"]]
        def overlap(x):
            return any(a["stage"]==b["stage"] and a["thread"]!=b["thread"] and min(a["end"],b["end"])>max(a["start"],b["start"]) for a,b in itertools.combinations(x["events"],2))
        summary.append(dict(method=m,groups=len(a),rows=len(rs),passed=sum(x["passed"] for x in rs),actual_partition_groups=sum(x["separator_dof"]>0 for x in a),observed_thread_overlap_groups=sum(overlap(x) for x in a),median_setup_ms=statistics.median(x["setup_ns"]/1e6 for x in a),median_batch_solve_ms=statistics.median(x["batch_solve_ns"]/1e6 for x in a),median_end_to_end_ms=statistics.median(x["end_to_end_ns"]/1e6 for x in a),max_peak_rss_kib=max(x["peak_rss_kib"] for x in a),median_retained_bytes=statistics.median(x["retained_bytes"] for x in a),max_error=max(x["error"] for x in rs)))
    receipt=dict(source_sha=os.environ["SOURCE_REVISION"],cell="parallel",groups=len(o),rows=sum(len(x["rows"]) for x in o),summary=summary,scope=d["scope"],timing="isolated process per matrix/method/repetition, BLAS single thread, pool setup included, total excludes receipt serialization; RSS includes runtime")
    for n in ["design","observations"]:receipt[n+"_sha256"]=hashlib.sha256((P/(n+".json")).read_bytes()).hexdigest()
    (P/"receipt.json").write_text(canon(receipt));print("RECEIPT",canon(receipt))
if __name__=="__main__":main()
