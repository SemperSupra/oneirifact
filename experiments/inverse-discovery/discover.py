"""Original synthetic research: unlabeled separated surface clouds, not native graph."""
import argparse, json, math, random, hashlib
from pathlib import Path
from collections import defaultdict
def digest(x): return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()
def cloud(kind,c,r,h,seed):
    rng=random.Random(seed); p=[]
    for i in range(24):
        a=2*math.pi*i/24
        for j in range(15):
            t=j/14
            if kind=="sphere": z=r*(2*t-1); q=math.sqrt(max(0,r*r-z*z))
            elif kind=="cylinder": z=h*(t-.5); q=r
            else: z=h*math.sin(2*math.pi*t); q=r+h*math.cos(2*math.pi*t)
            p.append([round(v+rng.uniform(-.0005,.0005),7) for v in (c[0]+q*math.cos(a),c[1]+q*math.sin(a),c[2]+z)])
    return p
def segment(points,eps=.16):
    if not 1<=len(points)<=5000 or any(len(p)!=3 or any(not math.isfinite(x) or abs(x)>100 for x in p) for p in points): raise ValueError("invalid cloud")
    cells=defaultdict(list); parent=list(range(len(points)))
    def root(i):
        while parent[i]!=i: parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i,p in enumerate(points):
        k=tuple(math.floor(x/eps) for x in p)
        for a in (-1,0,1):
            for b in (-1,0,1):
                for c in (-1,0,1):
                    for j in cells[(k[0]+a,k[1]+b,k[2]+c)]:
                        if math.dist(p,points[j])<=eps: parent[root(i)]=root(j)
        cells[k].append(i)
    groups=defaultdict(list)
    for i,p in enumerate(points):groups[root(i)].append(p)
    return sorted(groups.values(),key=lambda g:min(tuple(p) for p in g))
def fit(g):
    if len(g)<100:return None
    lo=[min(p[k] for p in g) for k in range(3)];hi=[max(p[k] for p in g) for k in range(3)]
    c=[(a+b)/2 for a,b in zip(lo,hi)]
    q=[math.hypot(p[0]-c[0],p[1]-c[1]) for p in g];d=[math.dist(p,c) for p in g]
    sr=sum(d)/len(d);cr=sum(q)/len(q);h=hi[2]-lo[2]
    scores={"sphere":sum(abs(x-sr) for x in d)/len(g),"cylinder":sum(abs(x-cr) for x in q)/len(g)}
    kind=min(scores,key=scores.get)
    if scores[kind]>.012 or abs(scores["sphere"]-scores["cylinder"])<.008:return None
    return {"family":kind,"center":c,"radius":sr if kind=="sphere" else cr,"height":h if kind=="cylinder" else 2*sr,"residual":scores[kind]}
def fixture(case):
    specs=[("sphere",[-1.5,0,0],.32,.64),("cylinder",[1.5,0,0],.29,1.1)]
    if case=="transfer":specs=[("cylinder",[-2,1,0],.29,1.1),("sphere",[0,1,0],.32,.64),("cylinder",[2,1,0],.39,.8)]
    if case=="negative":specs=[("ring",[0,0,0],.48,.14)]
    if case=="bridge":specs=[("sphere",[-.35,0,0],.32,.64),("sphere",[.35,0,0],.32,.64)]
    p=[v for i,(k,c,r,h) in enumerate(specs) for v in cloud(k,c,r,h,100+i+(0 if case=="train" else 50))]
    random.Random(91).shuffle(p)
    return p,specs
def discover(points,library):
    out=[];unknown=[]
    for g in segment(points):
        f=fit(g)
        if f is None:unknown.extend(g);continue
        matches=[d for d in library if d["family"]==f["family"] and abs(d["radius"]-f["radius"])<.008 and abs(d["height"]-f["height"])<.008]
        f["reuse"]=matches[0]["id"] if len(matches)==1 else None
        out.append(f)
    return {"source_sha256":digest(points),"instances":out,"unknown_points":unknown,"library_sha256":digest(library)}
def run(case,out):
    train,_=fixture("train");t=discover(train,[])
    lib=[dict(f,id="recipe-"+str(i)) for i,f in enumerate(t["instances"])]
    points,truth=fixture(case); result=discover(points,lib)
    frozen=digest(result); out.mkdir(parents=True,exist_ok=True)
    (out/"observations.json").write_text(json.dumps(points));(out/"frozen.json").write_text(json.dumps(result,indent=2))
    assert digest(json.loads((out/"frozen.json").read_text()))==frozen
    assert len(lib)==2 and {x["family"] for x in lib}=={"sphere","cylinder"}
    expected={"train":(2,2),"transfer":(3,2),"negative":(0,0),"bridge":(0,0)}[case]
    actual=(len(result["instances"]),sum(x["reuse"] is not None for x in result["instances"]))
    assert actual==expected,(case,actual,expected)
    errors=[]
    for f in result["instances"]:
        k,c,r,h=min(truth,key=lambda t:math.dist(t[1],f["center"]))
        assert k==f["family"]
        errors.append(abs(r-f["radius"]))
    assert max(errors,default=0)<.008
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="800" height="360"><rect width="800" height="360" fill="#14202a"/>']
    for x,y,z in points:svg.append(f'<circle cx="{400+x*140:.2f}" cy="{180-z*140:.2f}" r="1.2" fill="#a5cddd"/>')
    for f in result["instances"]:
        x,y,z=f["center"];r=f["radius"];h=f["height"]
        if f["family"]=="sphere":svg.append(f'<circle cx="{400+x*140}" cy="{180-z*140}" r="{r*140}" fill="none" stroke="orange"/>')
        else:svg.append(f'<rect x="{400+(x-r)*140}" y="{180-(z+h/2)*140}" width="{280*r}" height="{140*h}" fill="none" stroke="orange"/>')
    svg.append('</svg>');(out/"comparison.svg").write_text("".join(svg))
    receipt={"case":case,"instances":actual[0],"reused":actual[1],"unknown_points":len(result["unknown_points"]),"max_radius_error_m":max(errors,default=None),"frozen_sha256":frozen,"native":"NOT_RUN"}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2));print(receipt)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("case",choices=["train","transfer","negative","bridge"]);p.add_argument("out",type=Path);a=p.parse_args();run(a.case,a.out)
