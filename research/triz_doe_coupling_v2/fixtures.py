"""Frozen original linear anchored chains; not anatomy."""
import itertools, json, random
SEED=20261204
TOL=1e-4
ADAPTIVE=["full_sparse","full_banded","fixed4","fixed16","fixed32","adaptive25_hold","adaptive25_fallback","adaptive50_fallback","adaptive100"]
SCHUR=["full_sparse_reuse","full_banded","schur8","schur32","schur64"]
def fixture(n,profile,split):
    if profile=="weak":
        a=[1.0]*n;c=[.15]*(n-1)
    elif profile=="strong":
        a=[1.0]*n;c=[60.0]*(n-1)
    elif profile=="heterogeneous":
        a=[.25+.125*((i*7)%7) for i in range(n)]
        c=[[.3,5.,80.,2.,25.][(i*3)%5] for i in range(n-1)]
    elif profile=="soft":
        a=[.025+.025*(i%4) for i in range(n)]
        c=[40.+10*(i%3) for i in range(n-1)]
    elif profile=="bridge":
        a=[.15+.05*(i%6) for i in range(n)]
        c=[.4 if i==n//2 else 4.+12*(i%4) for i in range(n-1)]
    elif profile=="soft_mixed":
        a=[.0125+.025*(i%5) for i in range(n)]
        c=[[.2,17.,90.,6.,45.,1.][(i*5)%6] for i in range(n-1)]
    else: raise ValueError(profile)
    d=[a[i]+(c[i-1] if i else 0)+(c[i] if i<n-1 else 0) for i in range(n)]
    loads=[]
    for name,pairs in [("single",[(n//2,1.)]),("opposing",[(n//5,1.),(4*n//5,-.7)]),("three",[(n//8,.6),(n//2,-.8),(7*n//8,.4)])]:
        f=[0.]*n
        for i,v in pairs:f[i]+=v
        loads.append({"id":name,"f":f})
    return dict(id=f"{split}-{n}-{profile}",split=split,n=n,profile=profile,anchor=a,diag=d,edge=c,loads=loads)
def design(cell):
    methods=ADAPTIVE if cell=="adaptive" else SCHUR
    fs=[fixture(n,p,s) for s,ns,ps in [("screen",[32,96,256],["weak","strong","heterogeneous","soft"]),("holdout",[73,181],["bridge","soft_mixed"])] for n,p in itertools.product(ns,ps)]
    assert len(fs)==16
    return dict(schema="coupled-chain-doe/v2",cell=cell,seed=SEED,tolerance=TOL,methods=methods,fixtures=fs,scope="original SPD linear chains, not biological or native simulation")
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
