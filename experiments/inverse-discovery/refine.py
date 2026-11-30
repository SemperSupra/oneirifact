#!/usr/bin/env python3
"""Original research. Preserve R287; test disjoint spatial validation, residual
custody and actual frozen-dimension recipe replay. Not the native Go graph."""
import argparse
import json
import math
import random
from collections import Counter
from pathlib import Path
import discover as old

CASES=("train","transfer","negative","bridge","clutter","near-distinct")
SCHEMA="public-research.inverse-discovery-refine/v1"

def surface(p,f):
    x,y,z=(p[i]-f["center"][i] for i in range(3))
    if f["family"]=="sphere":
        return abs(math.sqrt(x*x+y*y+z*z)-f["radius"])
    a=math.hypot(x,y)-f["radius"]
    b=abs(z)-f["height"]/2
    return abs(math.hypot(max(a,0),max(b,0))+min(max(a,b),0))

def errors(points,f):
    e=[surface(p,f) for p in points]
    return {"mean_m":sum(e)/len(e),"max_m":max(e)} if e else None

def good(e,mean=.003,maximum=.008):
    return e is not None and e["mean_m"]<=mean and e["max_m"]<=maximum

def block(p):
    # Fixed world-space spatial blocks; adjacent points in the same block
    # always stay on the same side of the fitting/validation boundary.
    return sum(math.floor(x/.08) for x in p)%5==0

def validate(points):
    if type(points)!=list or not 1<=len(points)<=5000:
        raise ValueError("point count")
    for p in points:
        if type(p)!=list or len(p)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100 for x in p):
            raise ValueError("invalid point")

def discover(points,library):
    validate(points)
    # R287 uses the original point objects. Retain their original indices,
    # including coincident observations; do not deduplicate away custody.
    idx={id(p):i for i,p in enumerate(points)}
    if len(idx)!=len(points):raise ValueError("aliased input samples")
    candidates=[]; fragments=[]
    for group in old.segment(points):
        ids=sorted(idx[id(p)] for p in group)
        tr=[i for i in ids if not block(points[i])]
        va=[i for i in ids if block(points[i])]
        if len(tr)<100 or len(va)<20:
            fragments.append(ids);continue
        f=old.fit([points[i] for i in tr])
        if f is None:
            fragments.append(ids);continue
        # Select recipe from fitting observations only. Actual replay uses
        # frozen dimensions, not merely a label attached to a new free fit.
        matches=[]
        for d in library:
            if d["family"]!=f["family"]:continue
            q=dict(f,radius=d["radius"],height=d["height"])
            e=errors([points[i] for i in tr],q)
            if good(e,.002,.005):matches.append((d,q,e))
        proposed=matches[0] if len(matches)==1 else None
        free_validation=errors([points[i] for i in va],f)
        if not good(free_validation):
            fragments.append(ids);continue
        chosen=f; reuse=None; replay_validation=None
        if proposed:
            d,q,_=proposed
            replay_validation=errors([points[i] for i in va],q)
            if good(replay_validation,.002,.005):
                chosen=q;reuse=d["id"]
        candidates.append({"id":"instance-"+str(len(candidates)),
            "geometry":{k:chosen[k] for k in ("family","center","radius","height")},
            "free_fit":{k:f[k] for k in ("family","center","radius","height")},
            "reuse":reuse,"fit_ids":tr,"validation_ids":va,"reclaimed_ids":[],
            "free_validation":free_validation,"replay_validation":replay_validation,
            "chosen_validation":errors([points[i] for i in va],chosen),
            "extent_policy":"sphere_surface" if f["family"]=="sphere" else "side_extent_only_caps_unobserved"})
    unknown=[]
    # Reclaim only whole small rejected connected components with a unique
    # surface hypothesis and local support. Do not split or absorb ambiguous
    # large clusters, and do not refit on these held residual fragments.
    for ids in fragments:
        matches=[]
        if len(ids)<=64:
            for c in candidates:
                f=c["geometry"]; support=c["fit_ids"]
                if max(surface(points[i],f) for i in ids)>.006:continue
                if max(min(math.dist(points[i],points[j]) for j in support) for i in ids)>.23:continue
                matches.append(c)
        if len(matches)==1:
            matches[0]["reclaimed_ids"].extend(ids)
        else:
            unknown.extend(ids)
    accounted=unknown[:]
    for c in candidates:
        accounted+=c["fit_ids"]+c["validation_ids"]+c["reclaimed_ids"]
        assert not set(c["fit_ids"]) & set(c["validation_ids"])
        assert good(c["chosen_validation"])
        if c["reuse"]:
            d=next(d for d in library if d["id"]==c["reuse"])
            assert all(c["geometry"][k]==d[k] for k in ("family","radius","height"))
    assert sorted(accounted)==list(range(len(points))),"point custody failure"
    return {"schema":SCHEMA,"source_sha256":old.digest(points),"library_sha256":old.digest(library),
            "instances":candidates,"unknown_ids":sorted(unknown),
            "solid_admission":False,"native":"NOT_RUN"}

def fixture(case):
    if case in ("train","transfer","negative","bridge"):
        return old.fixture(case)
    if case=="clutter":
        p,t=old.fixture("transfer")
        p.extend([[.002*i,2.7,.002*i] for i in range(7)])
        random.Random(733).shuffle(p)
        return p,t
    t=[("cylinder",[-1.5,.4,.2],.2955,1.1)]
    return old.cloud(*t[0],857),t

def library_from(train):
    v=discover(train,[])
    return [{"id":"definition-"+str(i),**{k:c["geometry"][k] for k in ("family","radius","height")}}
            for i,c in enumerate(v["instances"])]

def mesh(instances):
    vertices=[];faces=[];obj=[]
    for c in instances:
        f=c["geometry"];x,y,z=f["center"];r=f["radius"];h=f["height"];n=32
        start=len(vertices);rings=15 if f["family"]=="sphere" else 2
        for j in range(rings):
            if f["family"]=="sphere":
                a=-math.pi/2+(j+1)*math.pi/(rings+1)
                q=r*math.cos(a);dz=r*math.sin(a)
            else:q=r;dz=(-.5+j)*h
            for i in range(n):
                a=2*math.pi*i/n
                vertices.append((x+q*math.cos(a),y+q*math.sin(a),z+dz))
        low=len(vertices);vertices.append((x,y,z-h/2))
        high=len(vertices);vertices.append((x,y,z+h/2))
        before=len(faces)
        for j in range(rings-1):
            for i in range(n):
                a=start+j*n+i;b=start+j*n+(i+1)%n
                faces.extend([(a,b,b+n),(a,b+n,a+n)])
        for i in range(n):
            a=start+i;b=start+(i+1)%n;u=a+(rings-1)*n;v=b+(rings-1)*n
            faces.extend([(low,b,a),(high,u,v)])
        obj.append((c["id"],before,len(faces)))
    # Independent edge incidence, orientation and analytic vertex checks.
    edges=Counter();directed=Counter()
    for a,b,c in faces:
        assert len({a,b,c})==3
        for u,v in ((a,b),(b,c),(c,a)):
            edges[tuple(sorted((u,v)))]+=1;directed[(u,v)]+=1
    assert all(n==2 for n in edges.values())
    assert all(directed[(v,u)]==1 and n==1 for (u,v),n in directed.items())
    lines=["# Closed analytic proxy; observed cylinder cap evidence NOT_RUN"]
    lines+=["v %.9f %.9f %.9f"%v for v in vertices]
    for ident,a,b in obj:
        lines.append("o "+ident)
        lines+=["f %d %d %d"%(i+1,j+1,k+1) for i,j,k in faces[a:b]]
    return "\n".join(lines)+"\n",{"vertices":len(vertices),"triangles":len(faces),
             "closed_index_edges":len(edges),"proxy_only":True}

def preview(points,v):
    owners={}
    for c in v["instances"]:
        for i in c["fit_ids"]:owners[i]="#78b9db"
        for i in c["validation_ids"]:owners[i]="#e7c566"
        for i in c["reclaimed_ids"]:owners[i]="#44d6a0"
    lines=['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="480" viewBox="0 0 1000 480">',
           '<rect width="1000" height="480" fill="#15222e"/>',
           '<text x="24" y="28" fill="white" font-size="20">Spatial validation and recovered residuals</text>',
           '<text x="24" y="52" fill="white" font-size="14">Blue: fit | amber: held validation | green: reclaimed | red: unresolved</text>',
           '<text x="40" y="80" fill="white">XZ projection</text><text x="540" y="80" fill="white">XY projection</text>']
    for i,(x,y,z) in enumerate(points):
        color=owners.get(i,"#ee7384")
        for cx,cy in ((250+x*105,285-z*130),(750+x*105,300-y*70)):
            lines.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="1.55" fill="{color}"/>')
    for c in v["instances"]:
        f=c["geometry"];x,y,z=f["center"];r=f["radius"];h=f["height"]
        lines.append(f'<ellipse cx="{750+x*105}" cy="{300-y*70}" rx="{r*105}" ry="{r*70}" fill="none" stroke="white"/>')
        if f["family"]=="sphere":
            lines.append(f'<ellipse cx="{250+x*105}" cy="{285-z*130}" rx="{r*105}" ry="{r*130}" fill="none" stroke="white"/>')
        else:
            lines.append(f'<rect x="{250+(x-r)*105}" y="{285-(z+h/2)*130}" width="{210*r}" height="{130*h}" fill="none" stroke="white"/>')
    lines.append('</svg>')
    return "\n".join(lines)

def write(out,name,x):
    (out/name).write_text(json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+"\n")

def run(case,out):
    out.mkdir(parents=True,exist_ok=True)
    train,_=old.fixture("train")
    lib=library_from(train)
    assert len(lib)==2 and {d["family"] for d in lib}=={"sphere","cylinder"}
    write(out,"library.json",lib)
    points,truth=fixture(case)
    write(out,"observations.json",points)
    baseline=old.discover(points,[])
    v=discover(points,json.loads((out/"library.json").read_text()))
    frozen=old.digest(v)
    write(out,"frozen.json",v)
    assert old.digest(json.loads((out/"frozen.json").read_text()))==frozen
    # Ground truth only below this point; selection uses observed points.
    actual=(len(v["instances"]),sum(c["reuse"] is not None for c in v["instances"]),len(v["unknown_ids"]))
    expected={"train":(2,2,0),"transfer":(3,2,0),"negative":(0,0,360),
              "bridge":(0,0,720),"clutter":(3,2,7),"near-distinct":(1,0,0)}[case]
    assert actual==expected,(actual,expected)
    if case in ("train","transfer"):
        assert len(baseline["unknown_points"])==48
        assert sum(len(c["reclaimed_ids"]) for c in v["instances"])==48
    matched=set();reference_errors=[]
    for c in v["instances"]:
        f=c["geometry"]
        i=min(range(len(truth)),key=lambda i:math.dist(truth[i][1],f["center"]))
        assert i not in matched;matched.add(i)
        k,center,r,h=truth[i]
        assert k==f["family"]
        er={"center_m":math.dist(center,f["center"]),"radius_m":abs(r-f["radius"]),
            "extent_m":abs(h-f["height"])}
        assert max(er.values())<.008,er
        reference_errors.append(er)
    if v["instances"]:
        obj,mesh_receipt=mesh(v["instances"])
        (out/"reconstructed-proxy.obj").write_text(obj)
        # Portable source proposal. This is not native Foundry nor an
        # OpenSCAD execution claim. Solid/cap admission remains held.
        scad=["// Research proxy, cylinder caps not established by observations"]
        for c in v["instances"]:
            f=c["geometry"];x,y,z=f["center"];r=f["radius"];h=f["height"]
            shape=f"sphere(r={r},$fn=64);" if f["family"]=="sphere" else f"cylinder(h={h},r={r},center=true,$fn=64);"
            scad.append(f"translate([{x},{y},{z}]) "+shape)
        (out/"proposal.scad").write_text("\n".join(scad)+"\n")
    else:mesh_receipt=None
    (out/"comparison.svg").write_text(preview(points,v))
    receipt={"case":case,"source_sha256":v["source_sha256"],"library_sha256":v["library_sha256"],
      "frozen_sha256":frozen,"input_points":len(points),"instances":actual[0],"replayed_definitions":actual[1],
      "baseline_unknown":len(baseline["unknown_points"]),"unknown":actual[2],
      "reclaimed":sum(len(c["reclaimed_ids"]) for c in v["instances"]),
      "fit_points":sum(len(c["fit_ids"]) for c in v["instances"]),
      "validation_points":sum(len(c["validation_ids"]) for c in v["instances"]),
      "max_held_surface_error_m":max((c["chosen_validation"]["max_m"] for c in v["instances"]),default=None),
      "max_reference_radius_error_m":max((e["radius_m"] for e in reference_errors),default=None),
      "mesh":mesh_receipt,"native":"NOT_RUN","solid_admission":False,"point_custody":"PASS"}
    write(out,"receipt.json",receipt)
    print(json.dumps(receipt,sort_keys=True),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("case",choices=CASES);p.add_argument("out",type=Path)
    a=p.parse_args()
    # Strict invalid-source negative controls prior to the actual experiment.
    for bad in ([],[[0,0,float("nan")]],[[0,0,True]],[[0,0,101]],[[0,0]]):
        try:validate(bad)
        except ValueError:pass
        else:raise AssertionError("invalid source accepted")
    run(a.case,a.out)
