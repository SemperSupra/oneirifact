"""R13 preserve source phase/rotation exactly; interpolate smooth authored residual."""
import argparse, json, math, sys, time
from pathlib import Path
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation, RotationSpline
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"rigvnext-r10"))
from adaptive import Model,NAMES,source,canon
BUDGETS=(65,257,1025,4097)
GATE=20e-6
PROFILES=("smooth","burst")
TIMES=np.sort(np.r_[(np.arange(128)+math.sqrt(7)/9)/16,[e+s*h for e in (2.,6.) for s in (-1,1) for h in (.00073,.00917)]])
def residual(t,profile):
    t=np.asarray(t)[:,None];i=np.arange(1,8,dtype=float)[None,:]
    a=.24*np.sin(2*np.pi*t/8*(1+i%3)+.29*i)
    b=.19*np.sin(2*np.pi*t/8*(1+i%2)-.17*i)
    c=.13*np.sin(2*np.pi*t/8*(2+i%3)+.21*i)
    if profile=="burst":
        a=.3*a+.72*np.exp(-((t-(1.4+.12*i))/.19)**2)-.48*np.exp(-((t-(5.1+.08*i))/.27)**2)
        b=.4*b+.48*np.exp(-((t-(1.7+.09*i))/.22)**2)
        c=.3*c+.35*np.exp(-((t-(5.2+.07*i))/.18)**2)
    return np.stack((a,b,c),axis=2)
def compose(m,t,angles):
    phase=np.clip(1-np.cos(np.pi*np.asarray(t)/4),0,2)
    q=np.stack([g(phase).as_quat() for g in m.tracks],axis=1)
    return (Rotation.from_quat(q.reshape(-1,4))*Rotation.from_euler("XYZ",angles.reshape(-1,3))).as_quat().reshape(-1,7,4)
def exact(m,t,p):return compose(m,t,residual(t,p))
def reach(m):
    # For each positive influence, a conservative upper bound on distance to
    # an animated ancestor: L1 rest-local point length + descendant translations.
    w=m.w;assert np.isfinite(w).all() and (w>=0).all() and np.max(abs(w.sum(axis=1)-1))<1e-5
    coeff=np.zeros((len(m.v),7));trans=np.sum(abs(m.rest[:,:3,3]),axis=1)
    animated={bone:k for k,bone in enumerate(m.animated)}
    for bone,(vi,wi) in enumerate(m.nz):
        if not len(vi):continue
        reach=np.sum(abs((m.hom[vi]@m.inv[bone].T)[:,:3]),axis=1)
        j=bone;seen=set()
        while j>=0:
            assert j not in seen;seen.add(j)
            if j in animated:np.add.at(coeff[:,animated[j]],vi,w[vi,wi]*reach)
            reach=reach+trans[j];j=m.parents[j]
    assert np.isfinite(coeff).all() and (coeff>=0).all() and coeff.max()>0
    return coeff
def gaussian_bound(lo,hi,center,width,amplitude):
    # |d2 exp(-z^2)/dt2| extrema at z=0 and +/-sqrt(3/2), plus endpoints.
    a=(lo-center)/width;b=(hi-center)/width
    f=lambda z:abs(4*z*z-2)*np.exp(-z*z)
    y=np.maximum(f(a),f(b))
    for k in (0.,-math.sqrt(1.5),math.sqrt(1.5)):
        y=np.maximum(y,np.where((a<=k)&(k<=b),f(k),0.))
    return abs(amplitude)*y/width**2
def curvature(keys,p):
    i=np.arange(1,8,dtype=float)[None,:];lo=keys[:-1,None];hi=keys[1:,None]
    a=.24*(2*np.pi/8*(1+i%3))**2;b=.19*(2*np.pi/8*(1+i%2))**2;c=.13*(2*np.pi/8*(2+i%3))**2
    if p=="burst":
        a=.3*a+gaussian_bound(lo,hi,1.4+.12*i,.19,.72)+gaussian_bound(lo,hi,5.1+.08*i,.27,-.48)
        b=.4*b+gaussian_bound(lo,hi,1.7+.09*i,.22,.48)
        c=.3*c+gaussian_bound(lo,hi,5.2+.07*i,.18,.35)
    return (a+b+c)*((hi-lo)**2)/8 + np.zeros((len(keys)-1,7))
def model_eval(m,profile,coeff):
    refq=np.array([source(m,profile,float(t)) for t in TIMES]);ref=np.array([m.skin(q) for q in refq])
    t0=time.perf_counter();directq=exact(m,TIMES,profile);direct=np.array([m.skin(q) for q in directq]);direct_time=time.perf_counter()-t0
    direct_error=float(np.linalg.norm(direct-ref,axis=2).max());assert direct_error<1e-9
    rows=[];summary=[]
    for n in BUDGETS:
        keys=np.linspace(0,8,n)
        assert np.min(abs(keys[:,None]-TIMES))>1e-12
        vals=residual(keys,profile);q=compose(m,keys,vals)
        # Exact source base retained, not interpolated across phase=1 event.
        ii=np.clip(np.searchsorted(keys,TIMES,side="right")-1,0,n-2);u=(TIMES-keys[ii])/(keys[ii+1]-keys[ii])
        ds=curvature(keys,profile)
        # Conservative mathematical bound in real arithmetic, floating evaluated
        # with explicit numerical allowance, not a formal interval certificate.
        bounds=[]
        for k in range(0,n-1,128):bounds.extend(np.max(coeff@ds[k:k+128].T,axis=0)+1e-10)
        bounds=np.array(bounds);admit=bounds<=GATE
        lin=vals[ii]*(1-u[:,None,None])+vals[ii+1]*u[:,None,None]
        for method in ("whole_spline","residual_cubic","residual_linear","linear_with_fallback"):
            start=time.perf_counter()
            if method=="whole_spline":
                fs=[RotationSpline(keys,Rotation.from_quat(q[:,j])) for j in range(7)]
                est=np.stack([f(TIMES).as_quat() for f in fs],axis=1)
            elif method=="residual_cubic":
                est=compose(m,TIMES,CubicSpline(keys,vals,axis=0)(TIMES))
            elif method=="residual_linear":est=compose(m,TIMES,lin)
            else:
                use=admit[ii];est=np.empty_like(directq)
                if use.any():est[use]=compose(m,TIMES[use],lin[use])
                if (~use).any():est[~use]=exact(m,TIMES[~use],profile)
            actual=np.array([m.skin(x) for x in est]);elapsed=time.perf_counter()-start
            err=np.linalg.norm(actual-ref,axis=2);assert np.isfinite(err).all()
            if method=="residual_linear":
                for k,idx in enumerate(ii):
                    vb=coeff@ds[idx]+1e-10
                    assert np.all(err[k]<=vb+1e-10),(m.name,profile,n,float(err[k].max()),float(vb.max()))
            if method=="linear_with_fallback":assert err.max()<=GATE+1e-9
            rr=[dict(donor=m.name,profile=profile,keys=n,method=method,time=float(t),interval=int(idx),linear_bound_m=float(bounds[idx]),linear_admitted=bool(admit[idx]),used_fallback=bool(method=="linear_with_fallback" and not admit[idx]),max_m=float(e.max()),rms_m=float(np.sqrt(np.mean(e*e)))) for t,idx,e in zip(TIMES,ii,err)]
            rows+=rr
            summary.append(dict(donor=m.name,profile=profile,keys=n,method=method,max_m=float(err.max()),pass_sampled=bool(err.max()<=GATE),linear_admitted_intervals=int(admit.sum()),intervals=n-1,linear_admitted_duration=float(admit.mean()),fallback_samples=sum(x["used_fallback"] for x in rr),elapsed_s=elapsed,direct_elapsed_s=direct_time,direct_reference_max_m=direct_error))
    return rows,summary
def main():
    a=argparse.ArgumentParser();a.add_argument("source",type=Path);a.add_argument("output",type=Path);p=a.parse_args();p.output.mkdir(parents=True,exist_ok=True)
    rows=[];summary=[];meta=[]
    for name in NAMES:
        m=Model(p.source,name);c=reach(m)
        meta.append(dict(donor=name,prior_go_replay_max_m=m.baseline,positive_weights=int(np.count_nonzero(m.w>0)),weight_sum_max_deviation=float(np.max(abs(m.w.sum(1)-1))),coefficient_shape=list(c.shape),coefficient_max_m=c.max(axis=0).tolist()))
        for profile in PROFILES:
            r,s=model_eval(m,profile,c);rows+=r;summary+=s
    assert len(summary)==64 and len(rows)==64*len(TIMES)
    assert len({(x["donor"],x["profile"],x["keys"],x["method"],x["time"]) for x in rows})==len(rows)
    rec=dict(scope="Actual source meshes/weights on authored R10 factorization only. Exact piecewise source base retained; residual Euler scalar curvature and ancestry L1 reach bound for convex LBS; floating numerical evaluation not interval proof. Cubic and full spline sampled only. No new Go/Blender, anatomical or physiological qualification.",gate_m=GATE,budgets=BUDGETS,times=TIMES.tolist(),rows=len(rows),full_vertex_comparisons=len(rows)*13380,summary=summary,donors=meta,linear_bound_violations=0,hybrid_sampled_violations=0,timing_policy="single host measured method fit/eval/skin per treatment, direct factor eval/skin once per donor/profile, excludes precomputed coefficient and bound generation; no performance promotion")
    (p.output/"observations.json").write_text(canon(rows));(p.output/"receipt.json").write_text(canon(rec))
    print("R13 SOURCE",canon({k:v for k,v in rec.items() if k!="times"}))
if __name__=="__main__":main()
