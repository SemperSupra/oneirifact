"""Frozen original graph and constrained-mechanism fixtures."""
import itertools,math,json,random
SEED=20261204
TOL=1e-6
METHODS=["sparse_reuse","banded","cg_jacobi","schur"]
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def graph(kind,shape,anchor_mode,edge_mode,split):
    if kind=="tree":
        n=shape[0];pairs=[((i-1)//2,i) for i in range(1,n)];sep=[0]
    else:
        coords=list(itertools.product(*[range(s) for s in shape]));idx={c:i for i,c in enumerate(coords)};n=len(coords)
        pairs=[]
        for i,c in enumerate(coords):
            for k in range(len(shape)):
                if c[k]+1<shape[k]:
                    z=list(c);z[k]+=1;pairs.append((i,idx[tuple(z)]))
        sep=[i for i,c in enumerate(coords) if c[0]==shape[0]//2]
    # Independently crossed stiffness and edge profile; nonconstant in every varied fixture.
    anchor=[1.0 if anchor_mode=="uniform" else .15+.11*((i*5+3)%11) for i in range(n)]
    edge=[(i,j,(.25 if edge_mode=="weak" else 45.)*(.6+.1*((q*7+1)%9))) for q,(i,j) in enumerate(pairs)]
    if anchor_mode=="varied":assert len(set(anchor))>1
    else:assert len(set(anchor))==1
    assert len(set(e[2] for e in edge))>1 and 0<len(sep)<n
    return dict(id=f"{split}-{kind}-{'x'.join(map(str,shape))}-{anchor_mode}-{edge_mode}",split=split,kind=kind,shape=shape,n=n,anchor_mode=anchor_mode,edge_mode=edge_mode,anchor=anchor,edges=edge,separator=sep)
def graph_design():
    cases=[graph(k,s,a,e,"screen") for (k,s),a,e in itertools.product([("tree",[127]),("grid2",[10,10]),("grid3",[6,6,6])],["uniform","varied"],["weak","strong"])]
    cases += [graph(k,s,a,e,"holdout") for k,s in [("tree",[511]),("grid2",[24,24]),("grid3",[10,10,10])] for a,e in [("varied","weak"),("uniform","strong")]]
    return dict(schema="graph-coupled-doe/v3",seed=SEED,tolerance=TOL,methods=METHODS,cases=cases,rhs_count=12,scope="original anchored SPD graph fixtures; not anatomy")
def target(n,q):
    # Manufactured distinct solutions, localized, smooth and distributed.
    if q%3==0:return [(.5+.03*q) if i==(q*17+3)%n else 0. for i in range(n)]
    if q%3==1:return [.15*math.sin((i+1)*(q+1)/n*math.pi)+.03*q for i in range(n)]
    return [((i*13+q*7)%29-14)/40 for i in range(n)]
def rhs(anchor,edges,x):
    r=[a*v for a,v in zip(anchor,x)]
    for i,j,w in edges:
        v=w*(x[i]-x[j]);r[i]+=v;r[j]-=v
    return r
def constraint_design():
    cases=[]
    for split,ns in [("screen",[8,20,48]),("holdout",[13,35])]:
        for n,scale,mode in itertools.product(ns,[.1,10.],["independent","redundant","inconsistent"]):
            # Tree of linearized endpoint-displacement constraints with a closing loop.
            C=[]
            for i in range(n-1):
                row=[0.]*n;row[i]=1.;row[i+1]=-1.;C.append(row)
            if mode!="independent":
                row=[0.]*n;row[0]=1.;row[-1]=-1.;C.append(row)
            a=[scale*(1+.1*((i*5+1)%7)) for i in range(n)]
            x=[.2*math.sin(i+.4) for i in range(n)]
            lm=[.05*math.cos(i+.3) for i in range(len(C))]
            d=[math.fsum(u*v for u,v in zip(row,x)) for row in C]
            if mode=="inconsistent":d[-1]+=.02
            b=[a[i]*x[i]+math.fsum(C[k][i]*lm[k] for k in range(len(C))) for i in range(n)]
            cases.append(dict(id=f"{split}-{n}-{scale}-{mode}",split=split,n=n,scale=scale,mode=mode,diag=a,C=C,b=b,d=d,x_reference=x))
    return dict(schema="constraint-rank-doe/v3",seed=SEED,tolerance=TOL,methods=["direct_kkt","rank_svd","schur_pinv"],cases=cases,scope="linearized equality fixtures, not nonlinear biological mechanics")
