"""Original single-circle wrapping reference; idealized tendon routing, not donor anatomy.

Compare exact arc to piecewise-linear representations. Embedded 3D distance
oracle checks complete segments, not only vertices.
"""
import argparse, math, itertools, json, time
from pathlib import Path
from collections import defaultdict

def dot(a,b):return sum(x*y for x,y in zip(a,b))
def norm(a):return math.sqrt(dot(a,a))
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def mul(a,k):return tuple(x*k for x in a)
def distance(a,b):return norm(sub(a,b))
def polar(r,a):return (r*math.cos(a),r*math.sin(a))
def segdist(a,b,o):
    d=sub(b,a);n=dot(d,d)
    u=0. if n==0 else max(0.,min(1.,dot(sub(o,a),d)/n))
    return distance(add(a,mul(d,u)),o)
def polylen(p):return sum(distance(a,b) for a,b in zip(p,p[1:]))
def check_inputs(r,ra,rb,phi):
    if not all(math.isfinite(x) for x in (r,ra,rb,phi)) or r<=0 or ra<=r or rb<=r or not 0<=phi<=math.pi:
        raise ValueError("invalid or nonexternal attachment")
def scalar_oracle(r,ra,rb,phi):
    # Independent central-angle/triangle formulation, no candidate point construction.
    check_inputs(r,ra,rb,phi)
    alpha=math.acos(r/ra);beta=math.acos(r/rb)
    blocked=phi>alpha+beta
    direct=math.sqrt(max(0,(ra-rb)**2+4*ra*rb*math.sin(phi/2)**2))
    if blocked:
        L=math.sqrt((ra-r)*(ra+r))+math.sqrt((rb-r)*(rb+r))+r*(phi-alpha-beta)
        dL=r
    else:
        L=direct;dL=ra*rb*math.sin(phi)/direct if direct else None
    return blocked,L,dL
def geometry(r,ra,rb,phi,side=None):
    check_inputs(r,ra,rb,phi)
    if abs(phi-math.pi)<1e-14 and side not in (-1,1):
        raise ValueError("ambiguous antipodal wrap side")
    s=1 if side is None else side
    if s not in (-1,1):raise ValueError("invalid side")
    a=polar(ra,0);b=polar(rb,phi)
    if segdist(a,b,(0.,0.))>=r-1e-14:
        return {"a":a,"b":b,"blocked":False,"length":distance(a,b)}
    ta=s*math.acos(r/ra);tb=phi-s*math.acos(r/rb)
    sweep=(s*(tb-ta))%(2*math.pi)
    pa=polar(r,ta);pb=polar(r,tb)
    L=distance(a,pa)+r*sweep+distance(pb,b)
    return {"a":a,"b":b,"blocked":True,"ta":ta,"tb":tb,"sweep":sweep,"side":s,"pa":pa,"pb":pb,"length":L}
def path(g,r,method,n=None):
    a,b=g["a"],g["b"]
    if not g["blocked"] or method=="straight":return [a,b]
    start=g["ta"];s=g["side"];d=g["sweep"]
    if method=="via":
        return [a,polar(1.3*r,start+s*d/2),b]
    if method=="inscribed":
        return [a]+[polar(r,start+s*d*i/n) for i in range(n+1)]+[b]
    if method=="circumscribed":
        # Intersections of adjacent tangent lines give a conservative outer polyline.
        return [a,g["pa"]]+[polar(r/math.cos(d/(2*n)),start+s*d*(i+.5)/n) for i in range(n)]+[g["pb"],b]
    raise ValueError(method)
SQ2=math.sqrt(2);SQ6=math.sqrt(6)
EMBED=[((0,0,0),(1,0,0),(0,1,0)),((.18,-.21,.09),(1,0,0),(0,0,1)),((-.14,.13,.22),(1/SQ2,1/SQ2,0),(-1/SQ6,1/SQ6,2/SQ6))]
def embed(p,frame):
    o,u,v=frame;return add(o,add(mul(u,p[0]),mul(v,p[1])))
def clearance(points,frame,r):
    pp=[embed(p,frame) for p in points]
    return min(segdist(a,b,frame[0])-r for a,b in zip(pp,pp[1:]))
METHODS=[("straight",None),("via",None),("inscribed",4),("inscribed",16),("inscribed",64),("circumscribed",4),("circumscribed",16),("circumscribed",64),("analytic",None)]
def label(m,n):return m if n is None else f"{m}_{n}"
def derivative_witness(r,ra,rb,phi,der):
    # At contact onset L is C1, not C2. Central difference has O(h)
    # error there. Keep the original h and raw result; check each side
    # with a second-order one-sided stencil and extrapolate the central
    # estimate without relaxing the original derivative tolerance.
    h=1e-5
    def length(x):return geometry(r,ra,rb,x)["length"]
    v0=length(phi);vp=length(phi+h);vm=length(phi-h)
    coarse=(vp-vm)/(2*h)
    boundary=math.acos(r/ra)+math.acos(r/rb)
    delta=phi-boundary
    if abs(delta)<=1e-10:
        fine=(length(phi+h/2)-length(phi-h/2))/h
        fd=2*fine-coarse
        left=(3*v0-4*vm+length(phi-2*h))/(2*h)
        right=(-3*v0+4*vp-length(phi+2*h))/(2*h)
        assert abs(left-der)<1e-8 and abs(right-der)<1e-8,(left,right,der)
        policy="contact_onset_one_sided_and_richardson"
    else:
        fine=left=right=None
        fd=coarse
        policy="ordinary_centered"
    assert abs(fd-der)<1e-8,(r,ra,rb,phi,fd,der,policy)
    return dict(policy=policy,h_rad=h,transition_delta_rad=delta,
                raw_central_m_per_rad=coarse,raw_error=abs(coarse-der),
                fine_central_m_per_rad=fine,left_m_per_rad=left,right_m_per_rad=right,
                finite_difference_m_per_rad=fd,reference_m_per_rad=der,error=abs(fd-der))
def evaluate(r,ra,rb,deg,frame,side):
    phi=math.radians(deg);blocked,ref,der=scalar_oracle(r,ra,rb,phi)
    g=geometry(r,ra,rb,phi,side)
    assert blocked==g["blocked"] and abs(g["length"]-ref)<1e-12,(r,ra,rb,deg,g,ref)
    if blocked:
        for p,a in [(g["pa"],g["a"]),(g["pb"],g["b"])]:
            assert abs(dot(p,sub(a,p)))<1e-12
    fd=derivative_witness(r,ra,rb,phi,der) if deg!=180 and der is not None else None
    rows=[]
    for m,n in METHODS:
        if m=="analytic" and blocked:
            L=g["length"];c=min(0.,clearance([g["a"],g["pa"]],frame,r),clearance([g["pb"],g["b"]],frame,r))
        else:
            p=[g["a"],g["b"]] if m=="analytic" else path(g,r,m,n)
            L=polylen([embed(x,frame) for x in p]);c=clearance(p,frame,r)
        assert math.isfinite(L) and math.isfinite(c)
        rows.append({"method":label(m,n),"blocked":blocked,"length_m":L,"reference_length_m":ref,"error_m":L-ref,"clearance_m":c,"penetration":c<-1e-10})
    by={x["method"]:x for x in rows}
    assert abs(by["analytic"]["error_m"])<1e-12 and not by["analytic"]["penetration"]
    if blocked:
        assert by["straight"]["penetration"]
        for n in (4,16,64):
            assert by[f"inscribed_{n}"]["error_m"]<1e-12
            assert by[f"circumscribed_{n}"]["error_m"]>-1e-12 and not by[f"circumscribed_{n}"]["penetration"]
        for a,b in ((4,16),(16,64)):
            assert abs(by[f"circumscribed_{b}"]["error_m"])<=abs(by[f"circumscribed_{a}"]["error_m"])+1e-12
            assert abs(by[f"inscribed_{b}"]["error_m"])<=abs(by[f"inscribed_{a}"]["error_m"])+1e-12
    else:
        assert all(abs(x["error_m"])<1e-12 and not x["penetration"] for x in rows)
    return rows,fd,der
def diagram(out):
    g=geometry(1.,1.4,1.8,math.radians(155))
    def xy(p):return (200+98*p[0],190-98*p[1])
    def line(p,c,w=2,dash=""):
        pts=" ".join(f"{x:.3f},{y:.3f}" for x,y in map(xy,p))
        return f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="{w}" stroke-dasharray="{dash}"/>'
    arc=[g["a"]]+[polar(1.,g["ta"]+g["sweep"]*i/128) for i in range(129)]+[g["b"]]
    s='<svg xmlns="http://www.w3.org/2000/svg" width="630" height="390" viewBox="0 0 630 390"><rect width="630" height="390" fill="#ffffff"/><text x="20" y="26" font-size="17" font-family="sans-serif" fill="#182433">Idealized tendon wrap: cross-section, not anatomy</text><circle cx="200" cy="190" r="98" fill="#e1e7ed" stroke="#718096"/>'
    s+=line(path(g,1.,"straight"),"#b91c1c",2,"5 4")+line(path(g,1.,"via"),"#8b5cf6",2,"3 3")+line(path(g,1.,"inscribed",4),"#d97706",2)+line(path(g,1.,"circumscribed",4),"#2563eb",2)+line(arc,"#15803d",3)
    for p,l in [(g["a"],"A"),(g["b"],"B")]:
        x,y=xy(p);s+=f'<circle cx="{x}" cy="{y}" r="5" fill="#1e293b"/><text x="{x+8}" y="{y-8}" font-size="15" font-family="sans-serif">{l}</text>'
    for i,(l,c) in enumerate([("Straight: penetrates","#b91c1c"),("Fixed via: not guaranteed","#8b5cf6"),("Inscribed: interior chords","#d97706"),("Outer tangent polyline","#2563eb"),("Exact tangent + arc","#15803d")]):
        y=95+i*28;s+=f'<line x1="386" y1="{y}" x2="412" y2="{y}" stroke="{c}" stroke-width="3"/><text x="422" y="{y+4}" font-size="12" font-family="sans-serif">{l}</text>'
    s+='<text x="20" y="366" font-size="12" font-family="sans-serif" fill="#475569">A/B = attachment points; ideal circular obstacle. No material/contact force model.</text></svg>'
    (out/"wrap-witness.svg").write_text(s)
def main():
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=True)
    rows=[];holds=[];derivatives=[];cases=0
    for r,ar,br,deg,fi in itertools.product((.015,.03,.06),(1.2,2.,4.),(1.2,2.,4.),(30,60,90,120,150,170,180),range(3)):
        for side in ((None,1,-1) if deg==180 else (None,)):
            ident={"r_m":r,"a_ratio":ar,"b_ratio":br,"angle_deg":deg,"embedding":fi,"side":side};cases+=1
            if deg==180 and side is None:
                try:geometry(r,r*ar,r*br,math.pi)
                except ValueError:holds.append({**ident,"status":"HOLD_AMBIGUOUS_SIDE"});continue
                raise AssertionError("antipodal silently accepted")
            result,fd,der=evaluate(r,r*ar,r*br,deg,EMBED[fi],side)
            rows.extend([{**ident,**x} for x in result])
            if fd is not None:derivatives.append({**ident,**fd})
    assert cases==729 and len(holds)==81 and len(rows)==648*9
    negatives=0
    for x in [(1,.9,2,1),(1,1,2,1),(0,2,2,1),(1,2,2,float("nan"))]:
        try:geometry(*x)
        except ValueError:negatives+=1
    assert negatives==4
    onset=[x for x in derivatives if x["policy"]=="contact_onset_one_sided_and_richardson"]
    assert len(onset)==9 and all(x["raw_error"]>1e-8 and x["error"]<1e-8 for x in onset)
    # Deliberately choose the other side away from the antipodal tie; valid longer path.
    g=geometry(.03,.036,.036,math.radians(150));wrong=geometry(.03,.036,.036,math.radians(150),-1)
    assert wrong["length"]>g["length"] and clearance([wrong["a"],wrong["pa"]],EMBED[2],.03)>-1e-10
    summary=[]
    for m,n in METHODS:
        rr=[x for x in rows if x["method"]==label(m,n)];b=[x for x in rr if x["blocked"]]
        summary.append({"method":label(m,n),"valid":len(rr),"blocked":len(b),"penetrations":sum(x["penetration"] for x in rr),"blocked_max_abs_length_error_m":max(abs(x["error_m"]) for x in b),"worst_clearance_m":min(x["clearance_m"] for x in rr)})
    (out/"observations.json").write_text(json.dumps(rows,sort_keys=True,allow_nan=False))
    (out/"holds.json").write_text(json.dumps(holds,sort_keys=True,allow_nan=False))
    (out/"derivatives.json").write_text(json.dumps(derivatives,sort_keys=True,allow_nan=False))
    receipt={"scope":"idealized planar circular obstacle embedded in 3D, geometry and moment-arm derivative only; no tissue material, force, multi-obstacle, actual donor or engine qualification","cases":cases,"valid_cases":648,"ambiguity_holds":81,"rows":len(rows),"invalid_rejected":negatives,"wrong_side_length_excess_m":wrong["length"]-g["length"],"derivative_samples":len(derivatives),"contact_onset_samples":len(onset),"contact_onset_raw_max_error":max(x["raw_error"] for x in onset),"contact_onset_repaired_max_error":max(x["error"] for x in onset),"max_derivative_error_m_per_rad":max(x["error"] for x in derivatives),"summary":summary,"clearance_penetration_gate_m":1e-10}
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,allow_nan=False,indent=2));diagram(out)
    print("R10 WRAP",json.dumps(receipt,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
