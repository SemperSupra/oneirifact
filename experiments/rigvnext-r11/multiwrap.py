"""Planar disjoint-circle wrap graph plus independent polygon brackets."""
import argparse, heapq, itertools, json, math
from pathlib import Path
from collections import Counter
TOL=1e-10
TAU=2*math.pi
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def mul(a,k):return tuple(x*k for x in a)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def norm(a):return math.hypot(*a)
def dist(a,b):return norm(sub(a,b))
def unit(a):return mul(a,1/norm(a))
def normal(t):return math.cos(t),math.sin(t)
def perp(a):return -a[1],a[0]
def segdist(a,b,c):
    v=sub(b,a);vv=dot(v,v)
    u=0. if vv==0 else max(0.,min(1.,dot(sub(c,a),v)/vv))
    return dist(add(a,mul(v,u)),c)
def clearance(a,b,circles):return min(segdist(a,b,c)-r for c,r in circles)
def validate(s,t,circles):
    if not circles or not all(math.isfinite(x) for p in (s,t) for x in p):raise ValueError("invalid endpoint/obstacle")
    for c,r in circles:
        if not math.isfinite(r) or r<=0 or not all(map(math.isfinite,c)) or min(dist(s,c),dist(t,c))<=r+TOL:raise ValueError("nonexternal endpoint")
    for (a,ra),(b,rb) in itertools.combinations(circles,2):
        if dist(a,b)<=ra+rb+TOL:raise ValueError("overlapping or touching obstacles")
def shortest(adj,ban=None):
    ds=[math.inf]*len(adj);ds[0]=0.;prev=[None]*len(adj);h=[(0.,0)]
    while h:
        d,i=heapq.heappop(h)
        if d>ds[i]+1e-14:continue
        if i==1:break
        for j,w,tag in adj[i]:
            if ban is not None and (i,j,tag)==ban:continue
            nd=d+w
            if nd<ds[j]-1e-14:ds[j]=nd;prev[j]=(i,w,tag);heapq.heappush(h,(nd,j))
    if not math.isfinite(ds[1]):return None
    route=[];j=1
    while j:
        i,w,tag=prev[j];route.append((i,j,w,tag));j=i
    return ds[1],list(reversed(route))
def graph(s,t,circles):
    validate(s,t,circles)
    pts=[s,t];owner=[-1,-1];groups=[[] for _ in circles]
    def push(i,p):
        for j in groups[i]:
            if dist(p,pts[j])<1e-11:return j
        j=len(pts);pts.append(p);owner.append(i);groups[i].append(j);return j
    for i,(c,r) in enumerate(circles):
        for p in (s,t):
            theta=math.atan2(p[1]-c[1],p[0]-c[0]);alpha=math.acos(r/dist(p,c))
            for sign in (-1,1):push(i,add(c,mul(normal(theta+sign*alpha),r)))
    for i,j in itertools.combinations(range(len(circles)),2):
        c,r=circles[i];d,R=circles[j];v=sub(d,c);u=unit(v)
        for sign in (-1,1):
            k=(r-sign*R)/norm(v)
            for turn in (-1,1):
                n=add(mul(u,k),mul(perp(u),turn*math.sqrt(max(0.,1-k*k))))
                a=add(c,mul(n,r));b=add(d,mul(n,sign*R))
                assert abs(dot(sub(b,a),n))<1e-12
                push(i,a);push(j,b)
    adj=[[] for _ in pts]
    def edge(i,j,w,tag,back):
        adj[i].append((j,w,tag));adj[j].append((i,w,back))
    for i,j in itertools.combinations(range(len(pts)),2):
        if owner[i]==owner[j] and owner[i]>=0:continue
        if clearance(pts[i],pts[j],circles)>=-TOL:
            edge(i,j,dist(pts[i],pts[j]),"line","line")
    for i,(c,r) in enumerate(circles):
        a=sorted((math.atan2(pts[j][1]-c[1],pts[j][0]-c[0])%TAU,j) for j in groups[i])
        for (x,j),(y,k) in zip(a,a[1:]+[(a[0][0]+TAU,a[0][1])]):
            w=r*(y-x)
            if w>1e-14:edge(j,k,w,f"arc{i}+",f"arc{i}-")
    res=shortest(adj);assert res is not None
    def signature(route):
        tags=[]
        for _,_,_,tag in route:
            if tag!="line" and (not tags or tags[-1]!=tag):tags.append(tag)
        return tuple(tags)
    cost,route=res;sig=signature(route);alternatives=[]
    for i,j,w,tag in route:
        alt=shortest(adj,(i,j,tag))
        if alt and signature(alt[1])!=sig:alternatives.append((alt[0],signature(alt[1])))
    alternate=min(alternatives,default=None)
    # Certificate of geometric feasibility within floating tolerance; disjoint
    # circles make own-boundary arcs clear of all other disks.
    cs=[]
    for i,j,w,tag in route:
        if tag=="line":
            cs.append(clearance(pts[i],pts[j],circles));assert abs(w-dist(pts[i],pts[j]))<1e-12
        else:
            k=int(tag[3:-1]);c,r=circles[k]
            assert abs(dist(pts[i],c)-r)<1e-12 and abs(dist(pts[j],c)-r)<1e-12
            cs.append(min([0.]+[dist(c,d)-r-R for l,(d,R) in enumerate(circles) if l!=k]))
    assert min(cs)>=-TOL
    return {"length":cost,"signature":list(sig),"alternate":alternate,"ambiguous":bool(alternate and abs(alternate[0]-cost)<=1e-10),"min_clearance":min(cs),"route":[{"a":pts[i],"b":pts[j],"length":w,"type":tag} for i,j,w,tag in route],"nodes":len(pts)}
def polygon(s,t,circles,n,outer):
    points=[s,t];polys=[]
    normals=[normal(TAU*(i+.5)/n) for i in range(n)]
    for c,r in circles:
        radius=r/math.cos(math.pi/n) if outer else r
        apothem=r if outer else r*math.cos(math.pi/n)
        points.extend(add(c,mul(normal(TAU*i/n),radius)) for i in range(n))
        polys.append((c,apothem))
    # Convex half-plane clipping: interval where segment enters strict polygon
    # interior. Use explicit floating slack so tangent/boundary edges survive.
    def enters(a,b,c,r):
        a=sub(a,c);v=sub(b,c);v=sub(v,a)
        lo=0.;hi=1.;limit=r-1e-12
        for u in normals:
            f=dot(u,a);g=dot(u,v)
            if abs(g)<1e-15:
                if f>=limit:return False
            elif g>0:hi=min(hi,(limit-f)/g)
            else:lo=max(lo,(limit-f)/g)
            if lo>=hi-1e-13:return False
        return hi>lo+1e-13
    for p in (s,t):
        assert all(any(dot(u,sub(p,c))>r for u in normals) for c,r in polys)
    adj=[[] for _ in points]
    for i,j in itertools.combinations(range(len(points)),2):
        a,b=points[i],points[j]
        if not any(enters(a,b,c,r) for c,r in polys):
            w=dist(a,b);adj[i].append((j,w,"line"));adj[j].append((i,w,"line"))
    res=shortest(adj);assert res
    cost,route=res
    cs=[clearance(points[i],points[j],circles) for i,j,_,_ in route]
    return {"length":cost,"min_clearance":min(cs),"segments":len(route)}
def main():
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);a=p.parse_args();out=a.output;out.mkdir(exist_ok=True,parents=True)
    rows=[];cases=[];moves=[];witness=None
    for geom,rad,spacing in itertools.product(("collinear","staggered"),("equal","unequal"),(.075,.105)):
        r,R=(.025,.025) if rad=="equal" else (.018,.033)
        cs=[((-.5*spacing,0.),r),((.5*spacing,0. if geom=="collinear" else .019),R)]
        prev=None
        for k,y in enumerate((-.06,-.035,-.015,0.,.015,.035,.06)):
            s=(-.16,y);t=(.16,y if geom=="collinear" else .7*y)
            key={"geometry":geom,"radii":rad,"spacing_m":spacing,"step":k,"y_m":y}
            g=graph(s,t,cs)
            if geom=="collinear" and rad=="equal" and y==0.:
                d=.16-spacing/2
                ref=2*math.sqrt(d*d-r*r)+spacing+2*r*(math.pi/2-math.acos(r/d))
                assert abs(g["length"]-ref)<1e-10 and g["ambiguous"],(key,g,ref)
            cases.append({**key,"start":s,"end":t,"circles":cs,"exact":g})
            if prev is not None:moves.append({**key,"delta_length_m":g["length"]-prev["length"],"branch_change":g["signature"]!=prev["signature"],"ambiguity_endpoint":g["ambiguous"] or prev["ambiguous"]})
            prev=g
            for n in (8,16,32):
                low=polygon(s,t,cs,n,False);high=polygon(s,t,cs,n,True)
                assert low["length"]<=g["length"]+1e-9 and high["length"]>=g["length"]-1e-9,(key,n,low,g,high)
                assert high["min_clearance"]>=-TOL
                rows.append({**key,"sides":n,"exact_length_m":g["length"],"lower":low,"upper":high,"bracket_width_m":high["length"]-low["length"],"ambiguity_hold":g["ambiguous"]})
            if geom=="staggered" and rad=="unequal" and spacing==.075 and y==0:witness=cases[-1]
    # Independent one-disk scalar reference and direct visibility.
    c=[((0.,0.),.03)];d=.10
    q=graph((-d,0),(d,0),c)
    ref=2*math.sqrt(d*d-.03**2)+2*.03*(math.pi/2-math.acos(.03/d))
    assert abs(q["length"]-ref)<1e-10 and q["ambiguous"]
    direct=graph((-.1,.08),(.1,.08),c);assert abs(direct["length"]-.2)<1e-12 and not direct["signature"]
    invalid=0
    for s,t,cs in [((0,0),(.1,0),c),((-.1,0),(.1,0),[((0,0),.03),((.05,0),.03)]),((-.1,0),(.1,0),[((0,0),0.)]),((-.1,0),(.1,0),[((0,0),.03),((.06,0),.03)])]:
        try:graph(s,t,cs)
        except ValueError:invalid+=1
    assert invalid==4 and len(cases)==56 and len(rows)==168 and len(moves)==48
    summary=[]
    for n in (8,16,32):
        rr=[r for r in rows if r["sides"]==n]
        summary.append({"sides":n,"cases":len(rr),"lower_penetrations":sum(r["lower"]["min_clearance"]<-TOL for r in rr),"upper_penetrations":sum(r["upper"]["min_clearance"]<-TOL for r in rr),"max_bracket_width_m":max(r["bracket_width_m"] for r in rr),"max_upper_excess_m":max(r["upper"]["length"]-r["exact_length_m"] for r in rr),"max_lower_deficit_m":max(r["exact_length_m"]-r["lower"]["length"] for r in rr)})
    # Actual source-derived graph witness. Arc paths use SVG true circular arcs.
    def xy(p):return 320+1600*p[0],150-1600*p[1]
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="640" height="300"><rect width="640" height="300" fill="white"/><text x="20" y="25" font-size="16" font-family="sans-serif">Two-obstacle tangent graph — idealized geometry</text>']
    for c,r in witness["circles"]:
        x,y=xy(c);svg.append(f'<circle cx="{x}" cy="{y}" r="{1600*r}" fill="#dbe4ec" stroke="#667788"/>')
    for e in witness["exact"]["route"]:
        x,y=xy(e["a"]);xx,yy=xy(e["b"]);tag=e["type"]
        if tag=="line":d=f"M {x} {y} L {xx} {yy}"
        else:
            i=int(tag[3:-1]);r=witness["circles"][i][1];rr=1600*r;large=int(e["length"]/r>math.pi);sw=int(tag.endswith("-"));d=f"M {x} {y} A {rr} {rr} 0 {large} {sw} {xx} {yy}"
        svg.append(f'<path d="{d}" fill="none" stroke="#166534" stroke-width="3"/>')
    for label,p in [("A",witness["start"]),("B",witness["end"])]:
        x,y=xy(p);svg.append(f'<circle cx="{x}" cy="{y}" r="4" fill="#111827"/><text x="{x+7}" y="{y-6}" font-size="14">{label}</text>')
    svg.append('<text x="20" y="280" font-size="13" fill="#334155">Derived candidate line / circle arc path; not a measured tendon.</text></svg>')
    (out/"wrap-witness.svg").write_text("".join(svg))
    receipt={"scope":"idealized planar disjoint circular obstacle shortest paths, floating inner/outer polygon brackets, sampled attachment movement; no real tendon anatomy, general 3D, continuous or mechanical claim","cases":len(cases),"rows":len(rows),"movement_pairs":len(moves),"branch_changes":sum(r["branch_change"] for r in moves),"ambiguity_holds":sum(r["exact"]["ambiguous"] for r in cases),"branch_changes_without_ambiguous_endpoint":sum(r["branch_change"] and not r["ambiguity_endpoint"] for r in moves),"invalid_rejected":invalid,"minimum_exact_clearance_m":min(r["exact"]["min_clearance"] for r in cases),"max_abs_length_change_m":max(abs(r["delta_length_m"]) for r in moves),"summary":summary,"scalar_single_disk_check_error_m":abs(q["length"]-ref),"floating_clearance_tolerance_m":TOL,"bracket_tolerance_m":1e-9}
    for name,data in [("cases",cases),("observations",rows),("movement",moves),("receipt",receipt)]:(out/(name+".json")).write_text(json.dumps(data,sort_keys=True,allow_nan=False))
    print("R11 MULTIWRAP",json.dumps(receipt,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
