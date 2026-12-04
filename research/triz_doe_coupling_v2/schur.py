"""Exact separator elimination using SciPy sparse block factors; multi-RHS reuse."""
from common import *
def prepare(d,c,stride):
    n=len(d);sep=list(range(stride-1,n-1,stride))
    if not sep: # No cut for tiny systems.
        fac=splu(sp(d,c))
        return lambda f:fac.solve(f),n,sp(d,c).data.nbytes+sp(d,c).indices.nbytes+sp(d,c).indptr.nbytes,len(sep)
    q=len(sep);S=sparse.diags([d[sep]],[0],shape=(q,q),format="lil");blocks=[]
    bounds=[-1]+sep+[n]
    inputbytes=0
    for k in range(len(bounds)-1):
        lo,hi=bounds[k]+1,bounds[k+1]
        if lo>=hi:continue
        A=sp(d[lo:hi],c[lo:hi-1]);fac=splu(A)
        neighbors=[];cols=[]
        if k>0:
            b=np.zeros(hi-lo);b[0]=-c[lo-1];neighbors.append(k-1);cols.append(b)
        if k<q:
            b=np.zeros(hi-lo);b[-1]=-c[hi-1];neighbors.append(k);cols.append(b)
        B=np.column_stack(cols);Z=fac.solve(B);delta=B.T@Z
        for i,a in enumerate(neighbors):
            for j,b in enumerate(neighbors):S[a,b]=S[a,b]-delta[i,j]
        blocks.append((lo,hi,fac,B,Z,neighbors));inputbytes+=A.data.nbytes+A.indices.nbytes+A.indptr.nbytes+B.nbytes+Z.nbytes
    S=S.tocsc();sfac=splu(S);inputbytes+=S.data.nbytes+S.indices.nbytes+S.indptr.nbytes
    def solve(f):
        rhs=f[sep].copy();xs=[]
        for lo,hi,fac,B,Z,ns in blocks:
            y=fac.solve(f[lo:hi]);rhs[ns]-=B.T@y;xs.append(y)
        s=sfac.solve(rhs);out=np.zeros(n);out[sep]=s
        for (lo,hi,fac,B,Z,ns),y in zip(blocks,xs):out[lo:hi]=y-Z@s[ns]
        return out
    return solve,n+q,inputbytes,q
def main():
    des=design("schur");rows=[];rng=random.Random(des["seed"])
    for split in ["screen","holdout"]:
        jobs=[(fx,m) for fx in des["fixtures"] if fx["split"]==split for m in des["methods"]];rng.shuffle(jobs)
        for fx,m in jobs:
            d,c,margin=arrays(fx);n=len(d);t=time.perf_counter_ns()
            if m=="full_sparse_reuse":
                A=sp(d,c);fac=splu(A);solve=fac.solve;work=n;mem=A.data.nbytes+A.indices.nbytes+A.indptr.nbytes;q=0
            elif m=="full_banded":
                ab=band(d,c);solve=lambda f:solve_banded((1,1),ab,f);work=n;mem=ab.nbytes;q=0
            else:
                solve,work,mem,q=prepare(d,c,int(m[5:]))
            setup=time.perf_counter_ns()-t
            for load in fx["loads"]:
                f=np.array(load["f"]);t=time.perf_counter_ns();x=solve(f);elapsed=time.perf_counter_ns()-t
                rows.append(row(fx,load,m,x,d,c,margin,f,setup_ns=setup,solve_ns=elapsed,work_dof=work,matrix_bytes=int(mem),separator_dof=q,setup_group=fx["id"]+":"+m))
    assert len(rows)==16*3*len(des["methods"]) and all(r["accepted"] for r in rows)
    # Omit an interface coupling without recomputing the original diagonal: a broken subdomain model.
    fx=next(f for f in des["fixtures"] if f["id"]=="screen-96-strong");d,c,margin=arrays(fx);f=np.array(fx["loads"][0]["f"])
    wrong=c.copy();wrong[len(d)//2-1]=0.;x=solve_banded((1,1),band(d,wrong),f);res,bound,ok=metrics(d,c,margin,x,f)
    assert not ok
    write("schur",des,rows,[dict(id="dropped-interface-coupling",fixture=fx["id"],load="single",vector=x.tolist(),global_residual=res,detected=True)])
if __name__=="__main__":main()
