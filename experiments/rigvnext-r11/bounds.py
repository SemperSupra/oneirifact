"""Exact rational fixed-axis piecewise polynomial interpolation bound.

Not a generic SE(3) or IEEE-754 proof. Use analytic source curvature and known link
lengths; report missing model contracts, crossing events and insufficient bounds.
"""
from fractions import Fraction as F
from pathlib import Path
import argparse, itertools, json, math

GATE=F(1,50000)
L=(F(3,10),F(1,4))
BUDGETS=(8,32,128,512)
def poly(c,u):return sum(a*u**i for i,a in enumerate(c))
def curv(c,u):return 2*c[2]+6*c[3]*u
def mk(a,b,c,d):return tuple(F(x) for x in (a,b,c,d))
# Each piece uses local normalized u; both angles are cumulative-coordinate joints.
PROFILES={
 "linear":[(F(0),F(1),mk(0,"1/4",0,0),mk("1/10","-1/5",0,0))],
 "smooth":[(F(0),F(1),mk("1/10","1/2","-3/4","1/4"),mk("-1/5","1/3","2/5","-1/3"))],
 "events":[(F(0),F(1,3),mk(0,"1/8","3/4","-1/4"),mk(0,"-1/4","1/2",0)),
           (F(1,3),F(5,7),mk("5/8","-1/4","-3/2","3/4"),mk("1/4","1/4","-1/2","1/2")),
           (F(5,7),F(1),mk("-3/8","1/8","1/2","-1/8"),mk("1/2","-1/4","1/2","-1/4"))]
}
def validate(pieces):
    assert pieces[0][0]==0 and pieces[-1][1]==1
    for i,(a,b,c,d) in enumerate(pieces):
        assert a<b and len(c)==len(d)==4
        if i:
            prev=pieces[i-1]
            assert prev[1]==a and poly(prev[2],F(1))==c[0] and poly(prev[3],F(1))==d[0]
def angles(pieces,t):
    for a,b,c,d in pieces:
        if a<=t<=b:
            u=(t-a)/(b-a)
            return poly(c,u),poly(d,u)
    raise ValueError("outside source")
def xyz(q):
    a,b=map(float,q);l1,l2=map(float,L)
    return (l1*math.cos(a)+l2*math.cos(a+b),l1*math.sin(a)+l2*math.sin(a+b))
def dist(a,b):return math.hypot(a[0]-b[0],a[1]-b[1])
def cert(pieces,a,b):
    if pieces is None:return None,"NO_SOURCE_CURVATURE_CONTRACT"
    if not 0<=a<b<=1:raise ValueError("invalid interval")
    for start,end,c,d in pieces:
        if start<=a<b<=end:
            u=(a-start)/(end-start);v=(b-start)/(end-start)
            m=[max(abs(curv(x,u)),abs(curv(x,v))) for x in (c,d)]
            err=[x*(v-u)**2/8 for x in m]
            # Rotation chord <= absolute angle delta; triangle inequality along links.
            bound=(L[0]+L[1])*err[0]+L[1]*err[1]
            return bound, "CERTIFIED" if bound<=GATE else "DIRECT_FALLBACK_BOUND_EXCEEDS_BUDGET"
    return None,"DIRECT_FALLBACK_CROSSES_SOURCE_EVENT"
def rows_for(name,pieces,n,method):
    grid={F(i,n) for i in range(n+1)}
    if method=="event_aligned":grid.update(x[0] for x in pieces);grid.add(F(1))
    keys=sorted(grid);rows=[]
    for a,b in zip(keys,keys[1:]):
        bound,status=cert(pieces,a,b);qa=angles(pieces,a);qb=angles(pieces,b)
        errors=[]
        for j in (1,2,3,4,5,6,7):
            u=F(j,8);t=a+(b-a)*u
            qt=angles(pieces,t)
            qlin=tuple(x+(y-x)*u for x,y in zip(qa,qb))
            errors.append(dist(xyz(qt),xyz(qlin)))
            if bound is not None:
                # Small floating comparison allowance; bound itself exact rational.
                assert errors[-1]<=float(bound)+1e-14,(name,a,b,bound,errors[-1])
        if status=="CERTIFIED":assert max(errors)<=float(GATE)+1e-14
        rows.append({"profile":name,"method":method,"nominal_intervals":n,"a":str(a),"b":str(b),"status":status,"bound_m":str(bound) if bound is not None else None,"bound_float_m":float(bound) if bound is not None else None,"observed_max_m":max(errors),"samples":errors,"actual_fallback_max_m":0.0 if status!="CERTIFIED" else max(errors)})
    return rows
def main():
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    rows=[];summary=[]
    for name,pieces in PROFILES.items():
        validate(pieces)
        for n,method in itertools.product(BUDGETS,("uniform","event_aligned")):
            rr=rows_for(name,pieces,n,method);rows+=rr
            counts={s:sum(r["status"]==s for r in rr) for s in sorted({r["status"] for r in rr})}
            certified=sum((F(r["b"])-F(r["a"]) for r in rr if r["status"]=="CERTIFIED"),F(0))
            summary.append({"profile":name,"method":method,"nominal_intervals":n,"actual_intervals":len(rr),"status_counts":counts,"certified_duration_fraction":float(certified),"max_observed_m":max(r["observed_max_m"] for r in rr),"max_hybrid_observed_m":max(r["actual_fallback_max_m"] for r in rr)})
    # Known exact scalar quadratic bound attainment and independent missing-contract control.
    q=mk(0,0,1,0);assert poly(q,F(1,2))-(poly(q,0)+poly(q,1))/2==F(-1,4)
    assert max(abs(curv(q,F(0))),abs(curv(q,F(1))))/8==F(1,4)
    assert cert(None,F(0),F(1))[1]=="NO_SOURCE_CURVATURE_CONTRACT"
    assert cert(PROFILES["events"],F(1,4),F(1,2))[1]=="DIRECT_FALLBACK_CROSSES_SOURCE_EVENT"
    # Manufactured narrow pulse omitted from a sampled-only source: no certified bound.
    center=F(1,2)+F(1,128);width=F(1,1024)
    def pulse(t):
        u=(t-center)/width
        return float(F(1,2)*(1-u*u)**2) if abs(u)<1 else 0.
    coarse=max(abs(pulse(F(i,64))) for i in range(65))
    hidden=dist(xyz((pulse(center),0)),xyz((0,0)))
    assert coarse==0 and hidden>float(GATE)
    receipt={"scope":"exact rational source-angle curvature bound on idealized planar 2-link cubic pieces, conservative mathematical position bound; observed floating checks not formal interval arithmetic or actual anatomical proof","gate_m":float(GATE),"link_lengths_m":[str(x) for x in L],"budgets":BUDGETS,"rows":len(rows),"interior_samples":7*len(rows),"summary":summary,"certificate_violations":0,"controls":{"quadratic_exact":True,"event_crossing_held":True,"missing_source_bound_held":True,"hidden_pulse_calibration_zero":coarse,"hidden_pulse_error_m":hidden},"profiles":{k:[[str(a),str(b),[str(x) for x in c],[str(x) for x in d]] for a,b,c,d in v] for k,v in PROFILES.items()}}
    (a.output/"observations.json").write_text(json.dumps(rows,sort_keys=True,allow_nan=False))
    (a.output/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,allow_nan=False))
    print("R11 BOUNDS",json.dumps(receipt,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
