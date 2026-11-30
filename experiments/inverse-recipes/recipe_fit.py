#!/usr/bin/env python3
"""R284 public-safe, original, inventory-first inverse recipe experiment.

This is a *research stand-in*, not Oneirifact's private Go graph, schema, source
compiler, or any native feature opcode. Inputs are already segmented and have
calibrated metric points and surface tags. Synthetic references are not read by
fit_scene; they are only used by the post-freeze held-out evaluation.
"""
import argparse
import copy
import hashlib
import json
import math
import random
from pathlib import Path

SCHEMA = "oneirifact.public-research.inverse-recipes/v1"
CASES = ("repeated", "mixed", "near-distinct", "unsupported")


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def solve3(a, b):
    a = [list(map(float, a[i])) + [float(b[i])] for i in range(3)]
    for j in range(3):
        pivot = max(range(j, 3), key=lambda i: abs(a[i][j]))
        if abs(a[pivot][j]) < 1e-10:
            raise ValueError("insufficient observed side-point support")
        a[j], a[pivot] = a[pivot], a[j]
        scale = a[j][j]
        a[j] = [v / scale for v in a[j]]
        for i in range(3):
            if i != j:
                w = a[i][j]
                a[i] = [a[i][k] - w * a[j][k] for k in range(4)]
    return [a[i][3] for i in range(3)]


def _circle_fit(points):
    # Algebraic XY circle fit, using observed tagged cylindrical side points ONLY.
    # The 3x3 normal equations are sufficient for this bounded synthetic study.
    if len(points) < 20:
        raise ValueError("too few cylindrical-side samples")
    rows = [[x, y, 1.] for x, y, _ in points]
    rhs = [-(x*x + y*y) for x, y, _ in points]
    gram = [[sum(row[i]*row[j] for row in rows) for j in range(3)] for i in range(3)]
    m = [sum(row[i]*t for row, t in zip(rows, rhs)) for i in range(3)]
    A, B, C = solve3(gram, m)
    cx, cy = -A/2, -B/2
    r2 = cx*cx + cy*cy-C
    if r2 <= 0 or not math.isfinite(r2):
        raise ValueError("nonpositive inferred radius")
    radius = math.sqrt(r2)
    radial = [math.hypot(x-cx, y-cy) - radius for x,y,_ in points]
    err = math.sqrt(sum(v*v for v in radial)/len(radial))
    return {"x":cx, "y":cy, "radius":radius, "side_rmse":err}


def _sd_cylinder(x, y, z, cx, cy, r, height):
    a = math.hypot(x-cx, y-cy)-r
    b = abs(z-height/2)-height/2
    return math.hypot(max(a,0.),max(b,0.))+min(max(a,b),0.)


def make_fixture(name):
    """Generate original synthetic segmented observations; truth held separately."""
    if name not in CASES:
        raise ValueError("unknown fixture")
    if name == "repeated":
        specs = [(f"post-{i}", -2.55+i*1.70, 0., .32, 1.20, i==3) for i in range(4)]
    elif name == "mixed":
        specs = [(f"post-{i}", -2.70+i*1.80, 0., (.24 if i<2 else .41), (.90 if i<2 else 1.40), False) for i in range(4)]
    elif name == "near-distinct":
        specs = [(f"post-{i}", -2.1+i*2.10, 0., .25+i*.07, 1.10, False) for i in range(3)]
    else:
        specs = [("unknown-ring", 0., 0., .68, .18, False)]
    rng=random.Random(28471 + CASES.index(name))
    objects=[]
    for ident,cx,cy,r,h,occluded in specs:
        pts=[]
        if name=="unsupported":
            for i in range(480):
                theta = (i*1.6180339887 % 1.)*2*math.pi
                phi = (i*.754877666 % 1.)*2*math.pi
                radial=r+h*math.cos(phi)
                x=cx+radial*math.cos(theta)+rng.gauss(0,.002)
                y=cy+radial*math.sin(theta)+rng.gauss(0,.002)
                z=.65+h*math.sin(phi)+rng.gauss(0,.002)
                pts.append({"xyz":[round(x,7),round(y,7),round(z,7)],"surface":"side"})
        else:
            for i in range(440):
                theta=(i*.6180339887 % 1.)*2*math.pi
                z=(i*.754877666 % 1.)*(.34 if occluded else h)
                # Observation-only synthetic positional noise.
                x=cx+r*math.cos(theta)+rng.gauss(0,.004)
                y=cy+r*math.sin(theta)+rng.gauss(0,.004)
                z+=rng.gauss(0,.002)
                pts.append({"xyz":[round(x,7),round(y,7),round(max(z,0.),7)],"surface":"side"})
            if not occluded:
                for j in range(40):
                    angle=2*math.pi*j/40
                    rho=r*math.sqrt((j+.5)/40)
                    pts.append({"xyz":[round(cx+rho*math.cos(angle),7),round(cy+rho*math.sin(angle),7),round(h+rng.gauss(0,.002),7)],"surface":"top"})
        rng.shuffle(pts)
        objects.append({"id":ident,"points":pts})
    observations={"schema":SCHEMA,"units":"metres","segmentation":"synthetic supplied object IDs and surface tags","objects":objects}
    truth={"fixture":name,"shape":("torus" if name=="unsupported" else "vertical_cylinders"),"parameters":{
        ident:{"x":cx,"y":cy,"radius":r,"height":h} for ident,cx,cy,r,h,_ in specs},"sealed_until":"after candidate freeze"}
    return observations, truth


def _validate_input(observations):
    if set(observations)!={"schema","units","segmentation","objects"} or observations["schema"]!=SCHEMA or observations["units"]!="metres":
        raise ValueError("unrecognized observations schema/units")
    obj=observations["objects"]
    if not isinstance(obj,list) or not 1<=len(obj)<=12:
        raise ValueError("object count outside supported bound")
    seen=set()
    for o in obj:
        if set(o)!={"id","points"} or not isinstance(o["id"],str) or not o["id"] or o["id"] in seen:
            raise ValueError("duplicate/invalid segmented object ID")
        seen.add(o["id"])
        if not isinstance(o["points"],list) or not 20<=len(o["points"])<=1500:
            raise ValueError("invalid sample count")
        for p in o["points"]:
            if set(p)!={"xyz","surface"} or p["surface"] not in ("side","top") or len(p["xyz"])!=3:
                raise ValueError("unexpected surface tag/coordinate structure")
            if any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>100 for v in p["xyz"]):
                raise ValueError("non-finite/out-of-range sample")


def _side(o):
    return [p["xyz"] for p in o["points"] if p["surface"]=="side"]


def _fit_independent(o):
    x=_circle_fit(_side(o))
    caps=[p["xyz"][2] for p in o["points"] if p["surface"]=="top"]
    if caps:
        h=sum(caps)/len(caps)
    else:
        h=max(p["xyz"][2] for p in o["points"])
    x["height"]=h
    x["has_top"]=bool(caps)
    if not (.07<x["radius"]<2. and .1<h<4.):
        raise ValueError("inferred shape exceeds research family bounds")
    return x


def _observed_fit_error(o, fit):
    points=o["points"]
    ds=[abs(_sd_cylinder(*p["xyz"],fit["x"],fit["y"],fit["radius"],fit["height"])) for p in points]
    return sum(ds)/len(ds)


def _partition(fits, grouping):
    if grouping=="independent":
        return [[i] for i in range(len(fits))]
    if grouping=="forced-all":
        return [list(range(len(fits)))]
    result=[]
    for i,f in enumerate(fits):
        for group in result:
            rep=fits[group[0]]
            cap_conflict=(f["has_top"] and rep["has_top"] and abs(f["height"]-rep["height"])>.09)
            if abs(f["radius"]-rep["radius"])<=.045 and not cap_conflict:
                group.append(i);break
        else:result.append([i])
    return result


def _program(observations, fits, grouping):
    groups=_partition(fits,grouping)
    definitions=[];instances=[]
    for k,group in enumerate(groups):
        # Fit a reusable definition from observed instance proposals; a visible
        # top cap gives a stronger height observation than an occluded side.
        rad=sum(fits[i]["radius"] for i in group)/len(group)
        tops=[fits[i]["height"] for i in group if fits[i]["has_top"]]
        height=(sum(tops)/len(tops)) if tops else max(fits[i]["height"] for i in group)
        if not 0.05<rad<2 or not .1<height<4:
            raise ValueError("invalid shared recipe bounds")
        did=f"definition-{k:02d}"
        definitions.append({"id":did,"family":"cylinder","radius":round(rad,7),"height":round(height,7)})
        for i in group:
            f=fits[i]
            instances.append({"id":observations["objects"][i]["id"],"definition":did,
              "translation":[round(f["x"],7),round(f["y"],7),0.],"rotation_xyz":[0.,0.,0.]})
    instances.sort(key=lambda o:o["id"])
    # An explicit macro never invents unseen objects. It is an optional
    # alternative encoding of exactly the observed instances, not a generator.
    macros=[]
    for d in definitions:
        matched=[i for i in instances if i["definition"]==d["id"]]
        if len(matched)<3:continue
        s=sorted(matched,key=lambda i:i["translation"][0]);xs=[i["translation"][0] for i in s]
        steps=[xs[j+1]-xs[j] for j in range(len(xs)-1)]
        ys=[i["translation"][1] for i in s]
        if max(steps)-min(steps)<.04 and max(ys)-min(ys)<.04 and min(steps)>.2:
            macros.append({"kind":"linear_array_observed_only","definition":d["id"],
              "instance_ids":[i["id"] for i in s],"count":len(s),"pitch":round(sum(steps)/len(steps),6)})
    return {"schema":SCHEMA,"mode":"scene_assembly","definitions":definitions,"instances":instances,"macros":macros}


def _score(observations,program):
    dic={d["id"]:d for d in program["definitions"]}
    inst={i["id"]:i for i in program["instances"]}
    err=[]
    for o in observations["objects"]:
        i=inst[o["id"]];d=dic[i["definition"]]
        fit={"x":i["translation"][0],"y":i["translation"][1],"radius":d["radius"],"height":d["height"]}
        err.append(_observed_fit_error(o,fit))
    return sum(err)/len(err)+.0015*len(dic)


def validate_program(program):
    if program.get("schema")!=SCHEMA or program.get("mode")!="scene_assembly":
        raise ValueError("unsupported program authority or CSG/assembly confusion")
    defs=program.get("definitions",[]);instances=program.get("instances",[])
    ids=[x["id"] for x in defs]
    if len(ids)!=len(set(ids)) or not (1<=len(ids)<=12):raise ValueError("invalid definitions")
    iids=[x["id"] for x in instances]
    if len(iids)!=len(set(iids)) or not 1<=len(instances)<=12:raise ValueError("invalid instances")
    for d in defs:
        if set(d)!={"id","family","radius","height"} or d["family"]!="cylinder" or any(type(d[k]) not in (float,int) or not math.isfinite(d[k]) or d[k]<=0 for k in ("radius","height")):
            raise ValueError("invalid definition/family")
    for o in instances:
        if set(o)!={"id","definition","translation","rotation_xyz"} or o["definition"] not in ids or o["rotation_xyz"]!=[0.,0.,0.] or len(o["translation"])!=3 or any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in o["translation"]):
            raise ValueError("invalid instance/reference/transform")
    for m in program.get("macros",[]):
        if m.get("kind")!="linear_array_observed_only" or m.get("definition") not in ids or m.get("count")!=len(m.get("instance_ids",[])):
            raise ValueError("unknown macro")
        actual={i["id"] for i in instances if i["definition"]==m["definition"]}
        if not set(m["instance_ids"]).issubset(actual):
            raise ValueError("macro invents unseen objects")
    return True


def fit_scene(observations,expected_digest):
    _validate_input(observations)
    source_digest=digest(observations)
    if source_digest!=expected_digest:raise ValueError("changed observation source digest (CAS)")
    fits=[_fit_independent(o) for o in observations["objects"]]
    # Insufficient observed geometric support must abstain; a circle fit alone
    # is insufficient evidence that the object is cylindrical.
    unsupported=[o["id"] for o,f in zip(observations["objects"],fits) if f["side_rmse"]>.035 or _observed_fit_error(o,f)>.050]
    if unsupported:
        return {"status":"ABSTAIN","source_sha256":source_digest,"unknown_objects":unsupported,"reason":"observed geometry not supported by cylinder family","program":None}
    proposals={g:_program(observations,fits,g) for g in ("independent","grouped","forced-all")}
    # The selection score uses ONLY observations. Hidden synthetic reference
    # parameters are not in memory in this function.
    scores={g:round(_score(observations,v),9) for g,v in proposals.items()}
    chosen=min(("grouped","independent","forced-all"),key=lambda g:(scores[g],{"grouped":0,"independent":1,"forced-all":2}[g]))
    program=proposals[chosen]
    validate_program(program)
    return {"status":"PROPOSED_RESEARCH","source_sha256":source_digest,"selected":chosen,
      "candidate_scores":scores,"program":program,"program_sha256":digest(program),"unknown_objects":[]}


def held_metrics(frozen, truth):
    # Only run AFTER the candidate proposal has been frozen and SHA recorded.
    if frozen["status"]!="PROPOSED_RESEARCH":return {"status":"REFERENCE_WITHHELD_UNSUPPORTED"}
    dic={d["id"]:d for d in frozen["program"]["definitions"]}
    report={}
    for i in frozen["program"]["instances"]:
        d=dic[i["definition"]];ref=truth["parameters"][i["id"]];rng=random.Random(292+len(i["id"])*15)
        err=[]
        for k in range(800):
            theta=2*math.pi*(k*.61803398874989 % 1.)
            z=ref["height"]*(k*.75487766624 % 1.)
            if k%4==0:
                rr=ref["radius"]*math.sqrt(rng.random());z=ref["height"]
            else:rr=ref["radius"]
            xyz=[ref["x"]+rr*math.cos(theta),ref["y"]+rr*math.sin(theta),z]
            err.append(abs(_sd_cylinder(*xyz,i["translation"][0],i["translation"][1],d["radius"],d["height"])))
        report[i["id"]]={"held_mean_abs_surface_sdf_m":round(sum(err)/len(err),7),"radius_abs_error_m":round(abs(d["radius"]-ref["radius"]),7),"height_abs_error_m":round(abs(d["height"]-ref["height"]),7)}
    return {"status":"SYNTHETIC_REFERENCE_ONLY","per_instance":report,"mean_held_surface_abs_sdf_m":round(sum(x["held_mean_abs_surface_sdf_m"] for x in report.values())/len(report),7)}


def mesh_obj(program):
    dic={d["id"]:d for d in program["definitions"]}
    lines=["# Original R284 research stand-in; not native Oneirifact source"]
    offset=0
    for inst in program["instances"]:
        d=dic[inst["definition"]];r=d["radius"];h=d["height"]
        x,y,z=inst["translation"];n=32
        lines.append("o "+inst["id"])
        for dz in (0,h):
            for k in range(n):
                a=2*math.pi*k/n;lines.append(f"v {x+r*math.cos(a):.7f} {y+r*math.sin(a):.7f} {z+dz:.7f}")
        lines.append(f"v {x:.7f} {y:.7f} {z:.7f}")
        lines.append(f"v {x:.7f} {y:.7f} {z+h:.7f}")
        b=offset
        for k in range(n):
            a=b+k+1;aa=b+(k+1)%n+1;u=a+n;uu=aa+n
            lines.append(f"f {a} {aa} {uu}");lines.append(f"f {a} {uu} {u}")
            lines.append(f"f {b+2*n+1} {aa} {a}")
            lines.append(f"f {b+2*n+2} {u} {uu}")
        offset+=2*n+2
    return "\n".join(lines)+"\n"


def preview_svg(program,truth):
    if not program:return '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="100"><text x="20" y="40">ABSTAIN: source preserved, unsupported surface</text></svg>'
    dic={d["id"]:d for d in program["definitions"]}
    def esc(s):return s.replace("&","&amp;").replace("<","&lt;")
    w=1080;h=530
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">',
      '<rect width="100%" height="100%" fill="#101a25"/>',
      '<style>text{fill:#e4eaf2;font:14px system-ui} .ref{stroke:#38c99e;fill:none;stroke-width:3} .fit{stroke:#ffc36b;fill:none;stroke-width:2;stroke-dasharray:7 4}</style>',
      '<text x="20" y="30" style="font-size:19px">R284: reference (green) vs inferred procedural instances (amber dashed)</text>',
      '<text x="30" y="65">Top projection (XY)</text><text x="565" y="65">Side projection (XZ)</text>']
    for i in program["instances"]:
        d=dic[i["definition"]];ref=truth["parameters"][i["id"]];cx=250+ref["x"]*58;cy=250+ref["y"]*58
        fx=250+i["translation"][0]*58;fy=250+i["translation"][1]*58
        lines.append(f'<circle class="ref" cx="{cx:.3f}" cy="{cy:.3f}" r="{ref["radius"]*58:.3f}"/>')
        lines.append(f'<circle class="fit" cx="{fx:.3f}" cy="{fy:.3f}" r="{d["radius"]*58:.3f}"/>')
        rx=800+ref["x"]*58;px=800+i["translation"][0]*58
        lines.append(f'<rect class="ref" x="{rx-ref["radius"]*58:.3f}" y="{450-ref["height"]*180:.3f}" width="{ref["radius"]*116:.3f}" height="{ref["height"]*180:.3f}"/>')
        lines.append(f'<rect class="fit" x="{px-d["radius"]*58:.3f}" y="{450-d["height"]*180:.3f}" width="{d["radius"]*116:.3f}" height="{d["height"]*180:.3f}"/>')
        lines.append(f'<text x="{rx-ref["radius"]*58:.3f}" y="478">{esc(i["id"])}</text>')
    lines.append(f'<text x="20" y="510">Independent reference is used only after candidate freeze. Units: metres. Synthetic fixture; native fidelity NOT_RUN.</text>')
    return "\n".join(lines+["</svg>"])


def execute(case,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    obs,truth=make_fixture(case)
    sh=digest(obs)
    frozen=fit_scene(obs,sh)
    # Durable stage: freeze, serialize and independently validate the program.
    (out/"observations.json").write_bytes(canonical(obs)+b"\n")
    (out/"frozen.json").write_bytes(canonical(frozen)+b"\n")
    restored=json.loads((out/"frozen.json").read_text())
    if digest(restored)!=digest(frozen):raise AssertionError("frozen proposal readback failed")
    if frozen["program"]:
        validate_program(restored["program"])
        if digest(restored["program"])!=frozen["program_sha256"]:raise AssertionError("replay program hash mismatch")
        (out/"reconstructed.obj").write_text(mesh_obj(restored["program"]))
    held=held_metrics(restored,truth)
    (out/"comparison.svg").write_text(preview_svg(restored["program"],truth))
    receipt={"case":case,"host_scope":"original segmented calibrated synthetic observations; research only",
        "observation_sha256":sh,"frozen_sha256":digest(restored),
        "program_sha256":restored.get("program_sha256"),"choice":restored.get("selected"),
        "definitions":len(restored["program"]["definitions"]) if restored["program"] else 0,
        "instances":len(restored["program"]["instances"]) if restored["program"] else 0,
        "macros":len(restored["program"]["macros"]) if restored["program"] else 0,
        "unknown_objects":restored["unknown_objects"],"held":held,
        "native_graph_parity":"NOT_RUN","real_image_segmentation":"NOT_RUN","3d_motion":"NOT_RUN","product_admission":False}
    (out/"receipt.json").write_bytes(canonical(receipt)+b"\n")
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--case",choices=CASES,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();print(json.dumps(execute(a.case,a.out),indent=2))
