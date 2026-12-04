"""Exact rational source bounds for branched fixed-axis LBS, separate numerical witness."""
from fractions import Fraction as F
import argparse, itertools, json, math, time
from pathlib import Path
import numpy as np
P=(-1,0,1,1,0,4,5)
A=(0,1,2,0,2,1,0)
T=tuple(tuple(F(z,100) for z in v) for v in ((0,0,0),(15,2,0),(3,21,2),(4,7,13),(-16,4,3),(-4,18,2),(-2,10,7)))
N=48
G=F(1,50000)
BUDGETS=(8,32,128)
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def l1(a):return sum(map(abs,a))
def ancestors(j):
    path=[];seen=set()
    while j>=0:
        if j in seen or j>=len(P):raise ValueError("cycle or invalid parent")
        seen.add(j);path.append(j);j=P[j]
    return tuple(reversed(path))
PATH=tuple(ancestors(j) for j in range(len(P)))
REST=[]
for j,p in enumerate(P):
    assert p<j
    REST.append(T[j] if p<0 else add(REST[p],T[j]))
def fixture(mode):
    points=[];weights=[];loc=[];coeff=[]
    for i in range(N):
        j=i%len(P);v=add(REST[j],tuple(F(x,1000) for x in (i%9-4,i%7-3,i%11-5)))
        w={j:F(1)} if mode=="rigid" else {j:F(1,2)}
        if mode=="blend":
            w[(j+1)%7]=F(1,3);w[(j+3)%7]=F(1,6)
        check_weights(w)
        local=[sub(v,x) for x in REST]
        c=[F(0)]*7
        for bone,weight in w.items():
            path=PATH[bone]
            for k,ancestor in enumerate(path):
                reach=l1(local[bone])+sum(l1(T[h]) for h in path[k+1:])
                c[ancestor]+=weight*reach
        points.append(v);weights.append(w);loc.append(local);coeff.append(c)
    return dict(points=points,weights=weights,local=loc,coeff=coeff,global_coeff=[max(c[j] for c in coeff) for j in range(7)],local_np=np.array(loc,dtype=float),weights_np=np.array([[float(w.get(j,0)) for j in range(7)] for w in weights]))
def check_weights(w):
    if not w or sum(w.values())!=1 or any(j<0 or j>=len(P) or x<0 for j,x in w.items()):raise ValueError("invalid convex weights")
def poly(c,u):return sum(a*u**i for i,a in enumerate(c))
def curv(c,u):return 2*c[2]+6*c[3]*u
def make_profile(name):
    events=[F(0),F(1)] if name!="events" else [F(0),F(1,3),F(5,7),F(1)]
    start=[F(j-3,20) for j in range(7)];pieces=[]
    for k,(a,b) in enumerate(zip(events,events[1:])):
        cs=[]
        for j in range(7):
            sign=1 if (k+j)%2==0 else -1
            linear=F(sign*(j+1),12)
            c2=0 if name=="linear" else F(sign*(j+2)*(k+1),16)
            c3=0 if name=="linear" else F(-sign*(j+1)*(k+1),24)
            cs.append((start[j],linear,F(c2),F(c3)))
        pieces.append((a,b,cs));start=[poly(c,F(1)) for c in cs]
    return pieces
def angles(pieces,t):
    for a,b,cs in pieces:
        if a<=t<=b:return [poly(c,(t-a)/(b-a)) for c in cs]
    raise ValueError("outside source domain")
def bound(pieces,a,b,f):
    if pieces is None:return None,None,"MISSING_SOURCE_CONTRACT"
    for s,e,cs in pieces:
        if s<=a<b<=e:
            u=(a-s)/(e-s);v=(b-s)/(e-s)
            delta=[max(abs(curv(c,u)),abs(curv(c,v)))*(v-u)**2/8 for c in cs]
            vb=[sum(c*d for c,d in zip(row,delta)) for row in f["coeff"]]
            gb=sum(c*d for c,d in zip(f["global_coeff"],delta))
            assert max(vb)<=gb
            return vb,gb,"IN_SCOPE"
    return None,None,"SOURCE_EVENT_CROSSING"
def rot(ax,theta):
    c=math.cos(float(theta));s=math.sin(float(theta))
    if ax==0:return np.array(((1,0,0),(0,c,-s),(0,s,c)))
    if ax==1:return np.array(((c,0,s),(0,1,0),(-s,0,c)))
    return np.array(((c,-s,0),(s,c,0),(0,0,1)))
TN=np.array(T,dtype=float)
def forward(q,f):
    r=[];p=[]
    for j,parent in enumerate(P):
        r.append(rot(A[j],q[j]) if parent<0 else r[parent]@rot(A[j],q[j]))
        p.append(TN[j] if parent<0 else p[parent]+r[parent]@TN[j])
    xyz=np.einsum("jik,vjk->vji",np.array(r),f["local_np"])+np.array(p)[None,:,:]
    return np.einsum("vj,vji->vi",f["weights_np"],xyz)
def oracle(q,f):
    # Independent leaf-to-root transform traversal, no recursive FK cache.
    vals=[]
    rr=[rot(A[j],q[j]) for j in range(7)]
    for v,w in enumerate(f["weights"]):
        out=np.zeros(3)
        for bone,weight in w.items():
            z=f["local_np"][v,bone].copy()
            for j in reversed(PATH[bone]):z=rr[j]@z+TN[j]
            out+=float(weight)*z
        vals.append(out)
    return np.array(vals)
def run(profile,mode,f):
    pieces=make_profile(profile);rows=[];summary=[]
    for n,scheme in itertools.product(BUDGETS,("uniform","event_aligned")):
        keys={F(i,n) for i in range(n+1)}
        if scheme=="event_aligned":keys.update(x[0] for x in pieces)
        keys=sorted(keys);assert keys[0]==0 and keys[-1]==1
        rr=[]
        for a,b in zip(keys,keys[1:]):
            vb,gb,scope=bound(pieces,a,b,f)
            local_cert=vb is not None and max(vb)<=G
            global_cert=gb is not None and gb<=G
            assert not global_cert or local_cert
            qa,qb=angles(pieces,a),angles(pieces,b)
            actual=[];hybrid=[];oracle_deltas=[]
            for k in (1,3,5,7):
                u=F(k,8);t=a+(b-a)*u
                q=angles(pieces,t);qhat=[x+(y-x)*u for x,y in zip(qa,qb)]
                ref=oracle(q,f);approx=forward(qhat,f);direct=forward(q,f)
                error=np.linalg.norm(approx-ref,axis=1);d=np.linalg.norm(direct-ref,axis=1)
                assert np.isfinite(error).all() and d.max()<1e-12
                if vb is not None:assert np.all(error<=np.array(vb,dtype=float)+1e-12),(profile,mode,n,scheme,str(a),error.max(),float(max(vb)))
                chosen=approx if local_cert else direct
                hybrid.append(float(np.linalg.norm(chosen-ref,axis=1).max()))
                actual.append(float(error.max()));oracle_deltas.append(float(d.max()))
            rr.append(dict(profile=profile,weights=mode,nominal_intervals=n,scheme=scheme,a=str(a),b=str(b),scope=scope,local_bound_m=str(max(vb)) if vb is not None else None,global_bound_m=str(gb) if gb is not None else None,local_certified=local_cert,global_certified=global_cert,sample_max_m=actual,hybrid_max_m=hybrid,direct_oracle_max_m=oracle_deltas))
        rows+=rr
        dl=sum((F(x["b"])-F(x["a"]) for x in rr if x["local_certified"]),F(0))
        dg=sum((F(x["b"])-F(x["a"]) for x in rr if x["global_certified"]),F(0))
        summary.append(dict(profile=profile,weights=mode,nominal_intervals=n,actual_intervals=len(rr),scheme=scheme,local_certified_duration=float(dl),global_certified_duration=float(dg),local_certified_intervals=sum(x["local_certified"] for x in rr),global_certified_intervals=sum(x["global_certified"] for x in rr),event_crossing_intervals=sum(x["scope"]=="SOURCE_EVENT_CROSSING" for x in rr),hybrid_max_m=max(max(x["hybrid_max_m"]) for x in rr),approx_max_m=max(max(x["sample_max_m"]) for x in rr),direct_oracle_max_m=max(max(x["direct_oracle_max_m"]) for x in rr)))
    return rows,summary
def main():
    a=argparse.ArgumentParser();a.add_argument("output",type=Path);p=a.parse_args();p.output.mkdir(exist_ok=True,parents=True)
    rows=[];summaries=[];fixtures={}
    for mode in ("rigid","blend"):
        f=fixture(mode)
        fixtures[mode]=dict(points=[[str(x) for x in v] for v in f["points"]],weights=[{str(j):str(x) for j,x in w.items()} for w in f["weights"]],coeff=[[str(x) for x in row] for row in f["coeff"]],global_coeff=[str(x) for x in f["global_coeff"]])
        for profile in ("linear","smooth","events"):
            r,s=run(profile,mode,f);rows+=r;summaries+=s
    invalid=0
    for w in ({0:F(2)},{0:F(2),1:F(-1)},{9:F(1)},{}):
        try:check_weights(w)
        except ValueError:invalid+=1
    assert invalid==4
    f=fixture("blend")
    assert bound(None,F(0),F(1),f)[2]=="MISSING_SOURCE_CONTRACT"
    assert bound(make_profile("events"),F(1,4),F(1,2),f)[2]=="SOURCE_EVENT_CROSSING"
    # Missing derivative contract cannot certify an unseen pulse.
    center=F(65,128);width=F(1,1024)
    def pulse(t):
        u=(t-center)/width
        return F(1,2)*(1-u*u)**2 if abs(u)<1 else F(0)
    assert all(pulse(F(i,64))==0 for i in range(65))
    zero=[F(0)]*7;q=zero.copy();q[0]=pulse(center)
    hidden=float(np.max(np.linalg.norm(forward(q,f)-forward(zero,f),axis=1)));assert hidden>float(G)
    assert len(summaries)==36 and len({(x["profile"],x["weights"],x["nominal_intervals"],x["scheme"],x["a"],x["b"]) for x in rows})==len(rows)
    rec=dict(scope="Rational bound on source-owned fixed-axis polynomial angle pieces, branched idealized spatial tree, exact convex linear-blend weights; separate numerical evaluation, not interval arithmetic, arbitrary SE3, DQS, tissue mechanics, or actual human guarantee.",gate_m=float(G),parents=P,axes=A,translations_m=[[str(x) for x in v] for v in T],vertices=N,rows=len(rows),interior_samples=4*len(rows),vertex_comparisons=4*len(rows)*N,profiles={name:[[str(a),str(b),[[str(x) for x in c] for c in cs]] for a,b,cs in make_profile(name)] for name in ("linear","smooth","events")},summary=summaries,certificate_violations=0,invalid_weight_rejected=invalid,missing_contract_held=True,event_crossing_held=True,hidden_pulse_error_m=hidden,hidden_pulse_calibration_zero=True)
    for name,v in (("observations",rows),("fixtures",fixtures),("receipt",rec)):(p.output/(name+".json")).write_text(json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False))
    print("R12 SPATIAL",json.dumps({k:v for k,v in rec.items() if k!="profiles"},sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
