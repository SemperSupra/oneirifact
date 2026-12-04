"""Original synthetic coupled-chain DOE; no human anatomy or protected assets."""
import hashlib, itertools, json, math, os, random, statistics, time
from pathlib import Path
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
import scipy

OUT=Path("evidence"); OUT.mkdir(exist_ok=True)
METHODS=["dense","sparse","local4","local8","local16","local32"]
GATE=1e-4
SEED=20261204
def cases():
    rows=[]
    for split, sizes, couplings in [("screen",[32,128,512],[.1,1,10,100]),("holdout",[96],[3,30])]:
        for n,c,pos in itertools.product(sizes,couplings,["edge","center"]):
            rows.append(dict(id=f"{split}-{n}-{c}-{pos}",split=split,n=n,c=c,load=n//8 if pos=="edge" else n//2))
    return rows
def spectral(n,c,f):
    idx=np.arange(1,n+1)
    Q=np.sqrt(2/(n+1))*np.sin(np.pi*np.outer(idx,idx)/(n+1))
    lam=1+2*c-2*c*np.cos(np.pi*idx/(n+1))
    return Q@((Q.T@f)/lam)
def matrix(n,c):
    return sparse.diags([-c*np.ones(n-1),(1+2*c)*np.ones(n),-c*np.ones(n-1)],[-1,0,1],format="csc")
def residual(x,c,f):
    r=(1+2*c)*x-f
    r[:-1]-=c*x[1:]; r[1:]-=c*x[:-1]
    return float(np.max(np.abs(r)))
def solve(case,method,f):
    n,c,p=case["n"],case["c"],case["load"]
    if method=="dense":
        A=matrix(n,c).toarray()
        return np.linalg.solve(A,f),A.nbytes,n
    if method=="sparse":
        A=matrix(n,c)
        return spsolve(A,f),A.data.nbytes+A.indices.nbytes+A.indptr.nbytes,n
    radius=int(method[5:]); lo=max(0,p-radius); hi=min(n,p+radius+1)
    A=matrix(hi-lo,c); x=np.zeros(n); x[lo:hi]=spsolve(A,f[lo:hi])
    return x,A.data.nbytes+A.indices.nbytes+A.indptr.nbytes,hi-lo
def canonical(x): return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def main():
    cc=cases(); manifest={"seed":SEED,"gate":GATE,"methods":METHODS,"cases":cc,"repeats":3,"scope":"synthetic linear coupled chain only"}
    (OUT/"design.json").write_text(canonical(manifest))
    records=[]
    # Separate frozen holdout; no fitted parameters or result-driven threshold changes.
    rng=random.Random(SEED)
    for split in ["screen","holdout"]:
        jobs=list(itertools.product([c for c in cc if c["split"]==split],METHODS));rng.shuffle(jobs)
        refs={}
        for case,method in jobs:
            n,c,p=case["n"],case["c"],case["load"]; f=np.zeros(n);f[p]=1
            if case["id"] not in refs: refs[case["id"]]=spectral(n,c,f)
            ref=refs[case["id"]]; times=[]; xx=[]
            for _ in range(3):
                t=time.perf_counter_ns(); x,mem,active=solve(case,method,f);times.append(time.perf_counter_ns()-t);xx.append(x)
            assert all(np.isfinite(z).all() for z in xx)
            repeat=max(float(np.max(np.abs(z-xx[0]))) for z in xx)
            err=float(np.max(np.abs(x-ref))); res=residual(x,c,f)
            records.append(dict(case=case["id"],method=method,vector=x.tolist(),max_error=err,global_residual=res,
                passed=bool(err<=GATE and res<=GATE and repeat<=1e-12),repeat_error=repeat,
                matrix_bytes=int(mem),active_dof=active,median_ns=int(statistics.median(times))))
    (OUT/"observations.json").write_text(canonical(records))
    # Diagnostic controls: true full-state equation check; local errors may not be averaged away.
    assert len(records)==len(cc)*len(METHODS)
    assert all(r["passed"] for r in records if r["method"] in ("dense","sparse"))
    assert any(not r["passed"] for r in records if r["method"].startswith("local"))
    summary=[]
    for split in ["screen","holdout"]:
        for m in METHODS:
            rows=[r for r in records if r["case"].startswith(split) and r["method"]==m]
            summary.append(dict(split=split,method=m,n=len(rows),pass_count=sum(r["passed"] for r in rows),
               worst_error=max(r["max_error"] for r in rows),worst_residual=max(r["global_residual"] for r in rows),
               median_ns=statistics.median(r["median_ns"] for r in rows),median_matrix_bytes=statistics.median(r["matrix_bytes"] for r in rows)))
    # Draw actual source-derived displacement comparison for strong-coupling case.
    selected=[r for r in records if r["case"]=="screen-128-100-center" and r["method"] in ["dense","sparse","local4","local32"]]
    colors={"dense":"#334155","sparse":"#0284c7","local4":"#c2410c","local32":"#15803d"}
    maximum=max(max(r["vector"]) for r in selected)
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="420" viewBox="0 0 900 420">','<rect width="900" height="420" fill="white"/>','<text x="40" y="28" font-size="18">Synthetic coupled-chain displacement, c=100, n=128</text>','<path d="M50 50 V360 H860" fill="none" stroke="#64748b"/>']
    for i,r in enumerate(selected):
        pts=" ".join(f"{50+810*j/(len(r['vector'])-1):.3f},{360-285*v/maximum:.3f}" for j,v in enumerate(r["vector"]))
        svg.append(f'<polyline points="{pts}" stroke="{colors[r["method"]]}" stroke-width="2" fill="none"/>')
        svg.append(f'<text x="{55+i*200}" y="397" fill="{colors[r["method"]]}">{r["method"]}: {r["global_residual"]:.3g} residual</text>')
    svg.append("</svg>");(OUT/"regional-comparison.svg").write_text("\n".join(svg))
    receipt=dict(scope="engineering synthetic diagnostic; not anatomical or production qualification",source_sha=os.environ.get("SOURCE_REVISION","LOCAL"),numpy=np.__version__,scipy=scipy.__version__,rows=len(records),summary=summary,
                 design_sha256=hashlib.sha256((OUT/"design.json").read_bytes()).hexdigest(),
                 observations_sha256=hashlib.sha256((OUT/"observations.json").read_bytes()).hexdigest())
    (OUT/"receipt.json").write_text(canonical(receipt));print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
