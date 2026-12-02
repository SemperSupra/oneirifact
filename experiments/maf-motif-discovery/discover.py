#!/usr/bin/env python3
"""Public research: repeat/mirror hypotheses and shared procedural recipes.
Topology islands are observations, not bones. No inference of historical authorship.
"""
import argparse
import hashlib
import importlib.util
import itertools
import json
import math
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree

ROOT=Path(__file__).resolve().parents[1]
SIGNS=list(itertools.product((-1.,1.),repeat=3))
MAX_PARTS=96
MAX_POINTS=256
# Fixed before source experiments. These are exploratory normalized thresholds.
RATIO_GATE=.14
MEAN_GATE=.10
P95_GATE=.24

def static_module():
    spec=importlib.util.spec_from_file_location("museum_static_input", ROOT/"maf-static-inverse"/"reconstruct.py")
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def digest(data):
    return hashlib.sha256(data).hexdigest()

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def components(v,faces,weld):
    if weld:
        points,indices=np.unique(v,axis=0,return_inverse=True)
        tri=indices[np.asarray(faces)]
    else:
        points=v
        tri=np.asarray(faces)
    parent=list(range(len(points)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for a,b,c in tri.reshape(-1,3):
        a,b,c=root(int(a)),root(int(b)),root(int(c))
        parent[b]=a;parent[c]=a
    groups={}
    for i,p in enumerate(points):
        groups.setdefault(root(i),[]).append(p)
    ordered=sorted(groups.values(),key=len,reverse=True)
    stats={"islands":len(ordered),"unique_positions":len(points),
           "largest_vertices":len(ordered[0]),"eligible_ge_80":sum(len(g)>=80 for g in ordered)}
    selected=[np.asarray(g,dtype=float) for g in ordered[:MAX_PARTS] if len(g)>=80]
    return selected,stats

def sample(p,limit=MAX_POINTS):
    if len(p)<=limit:return p
    return p[np.linspace(0,len(p)-1,limit,dtype=int)]

def describe(p):
    # All hypothesis selection and fitting use observed vertices only.
    # This deterministic vertex-index split is not an independent spatial region.
    train=p[np.arange(len(p))%5!=0]
    held=p[np.arange(len(p))%5==0]
    center=train.mean(axis=0)
    q=train-center
    cov=q.T@q/len(q)
    eig,frame=np.linalg.eigh(cov)
    eig,frame=eig[::-1],frame[:,::-1]
    if eig[-1]<=1e-12 or not np.isfinite(eig).all():return None
    if np.linalg.det(frame)<0:frame[:,-1]*=-1
    scale=float(np.sqrt(eig.sum()))
    axes=np.sqrt(3*eig)/scale
    normalized=(q@frame)/scale
    radial=np.linalg.norm(normalized,axis=1)
    return {"center":center,"frame":frame,"scale":scale,"axes":axes,
            "descriptor":np.r_[axes,np.quantile(radial,[.1,.5,.9])],
            "train":sample(normalized),"held":held,"count":len(p)}

def sym_distance(a,b):
    # Sample-to-sample nearest neighbors in both directions, not exact surface distance.
    ab=cKDTree(b).query(a)[0]
    ba=cKDTree(a).query(b)[0]
    d=np.r_[ab,ba]
    return float(d.mean()),float(np.quantile(d,.95))

def pair(a,b):
    if np.linalg.norm(a["descriptor"]-b["descriptor"])>RATIO_GATE:return None
    results=[]
    for signs in SIGNS:
        mean,p95=sym_distance(a["train"],b["train"]*np.array(signs))
        results.append((mean,p95,int(np.prod(signs)),signs))
    best=min(results)
    proper=min(x[0] for x in results if x[2]==1)
    reflected=min(x[0] for x in results if x[2]==-1)
    if best[0]>MEAN_GATE or best[1]>P95_GATE:return None
    return {"mean":best[0],"p95":best[1],"proper_mean":proper,"reflected_mean":reflected,
            "parity_hypothesis":"reflection_better" if reflected+.02<proper else "proper_or_ambiguous"}

def discover(desc):
    groups=[]
    for i,d in enumerate(desc):
        accepted=[]
        for k,g in enumerate(groups):
            score=pair(desc[g["members"][0]],d)
            if score is not None:accepted.append((score["mean"],k,score))
        if accepted:
            _,k,score=min(accepted,key=lambda t:(t[0],t[1]))
            groups[k]["members"].append(i)
            groups[k]["comparisons"].append(dict(member=i,**score))
        else:
            groups.append({"members":[i],"comparisons":[]})
    return groups

def serial(centers):
    if len(centers)<3:return None
    c=np.asarray(centers);q=c-c.mean(axis=0)
    _,s,vt=np.linalg.svd(q,full_matrices=False)
    positions=np.sort(q@vt[0]);steps=np.diff(positions)
    if steps.mean()<=1e-12:return None
    return {"principal_axis_variance_fraction":float(s[0]**2/(s@s)),
            "projected_spacing_cv":float(steps.std()/steps.mean()),
            "claim":"candidate serial arrangement, not inferred growth law"}

def make_recipes(d,groups):
    independent={"family":"oriented-ellipsoid","templates":[],"instances":[]}
    shared={"family":"oriented-ellipsoid","templates":[],"instances":[]}
    for i,a in enumerate(d):
        independent["templates"].append(a["axes"].tolist())
        inst={"component":i,"center":a["center"].tolist(),"frame":a["frame"].tolist(),
              "scale":a["scale"],"template":i}
        independent["instances"].append(inst)
    for k,g in enumerate(groups):
        # Shared analytic geometry, not an exemplar mesh or copied vertex list.
        axes=np.median([d[i]["axes"] for i in g["members"]],axis=0)
        shared["templates"].append(axes.tolist())
        for i in g["members"]:
            inst=dict(independent["instances"][i]);inst["template"]=k
            shared["instances"].append(inst)
        g["serial_candidate"]=serial([d[i]["center"] for i in g["members"]])
    return independent,shared

def sphere(n):
    k=np.arange(n,dtype=float)
    y=1-2*(k+.5)/n
    phi=k*math.pi*(3-math.sqrt(5))
    r=np.sqrt(1-y*y)
    return np.c_[r*np.cos(phi),y,r*np.sin(phi)]

def generated_samples(recipe,inst,n=512):
    a=np.asarray(recipe["templates"][inst["template"]])
    return ((sphere(n)*a*inst["scale"])@np.asarray(inst["frame"]).T)+inst["center"]

def evaluate(recipe,desc):
    scores=[]
    for inst in recipe["instances"]:
        d=desc[inst["component"]];held=sample(d["held"],512)
        proxy=generated_samples(recipe,inst)
        mean,p95=sym_distance(held,proxy)
        scores.append((mean/d["scale"],p95/d["scale"]))
    return {"mean_normalized_bidirectional_sample_distance":float(np.mean([x[0] for x in scores])),
            "mean_component_p95_normalized":float(np.mean([x[1] for x in scores])),
            "component_count":len(scores),"metric_scope":"sampled two-way vertex distances, not exact surface; per-instance vertex holdout"}

def synth_obj(recipe):
    lines=["# New analytic procedural ellipsoids; no source vertices retained."]
    offset=1
    for inst in recipe["instances"]:
        axes=np.asarray(recipe["templates"][inst["template"]])
        points=[]
        for row in range(13):
            for col in range(16):
                p=math.pi*row/12;t=2*math.pi*col/16
                points.append([math.sin(p)*math.cos(t),math.cos(p),math.sin(p)*math.sin(t)])
        verts=((np.asarray(points)*axes*inst["scale"])@np.asarray(inst["frame"]).T)+inst["center"]
        lines.append("o part_%d"%inst["component"])
        lines.extend("v %.8g %.8g %.8g"%tuple(p) for p in verts)
        for row in range(12):
            for col in range(16):
                a=offset+row*16+col;b=offset+row*16+(col+1)%16
                c=a+16;d=b+16
                if row!=0:lines.append(f"f {a} {b} {c}")
                if row!=11:lines.append(f"f {b} {d} {c}")
        offset+=len(verts)
    return ("\n".join(lines)+"\n").encode()

def svg(desc,groups):
    centers=np.asarray([d["center"] for d in desc])
    lo=centers.min(axis=0);hi=centers.max(axis=0)
    extent=max(float(max(hi-lo)),1e-8)
    def xy(p):return 35+530*(p[0]-lo[0])/extent,565-530*(p[2]-lo[2])/extent
    colors=["#69a9bb","#dca36b","#92b986","#c49dcb","#d5ca75","#7e91bc"]
    lines=['<svg xmlns="http://www.w3.org/2000/svg" width="600" height="600">','<rect width="600" height="600" fill="#15212b"/>']
    for k,g in enumerate(groups):
        color=colors[k%len(colors)] if len(g["members"])>1 else "#71808a"
        first=xy(desc[g["members"][0]]["center"])
        for i in g["members"]:
            x,y=xy(desc[i]["center"])
            if len(g["members"])>1:
                lines.append(f'<path d="M {first[0]:.1f} {first[1]:.1f} L {x:.1f} {y:.1f}" stroke="{color}" opacity=".45"/>')
            lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{color}"/>')
    lines.append('</svg>')
    return "".join(lines)

def synthetic():
    # Six instances of the same analytic asymmetric elongated motif, rotated,
    # scaled, translated and optionally mirrored. Two distinct negative controls.
    base=sphere(800)*[1.8,.85,.38]
    base[:,0]+=0.18*base[:,1]**2
    arrays=[]
    for i in range(6):
        angle=i*.31
        rot=np.array([[math.cos(angle),-math.sin(angle),0],[math.sin(angle),math.cos(angle),0],[0,0,1.]])
        reflection=np.diag([-1 if i%2 else 1,1,1])
        arrays.append(base@reflection@rot.T*(1+.09*i)+[i*4.,0,0])
    arrays.append(sphere(800)*[1.,1.,1.]+[0,8,0])
    arrays.append(sphere(800)*[1.8,1.7,.15]+[8,8,0])
    return arrays

def run(case,source,source_sha,out):
    if case=="synthetic":
        parts=synthetic();topology={"source":"known analytic fixture; six repeated instances + two distinct negatives"}
    else:
        m=static_module()
        receipt,_,blob=m.read_bundle(Path(source),source_sha)
        doc,b=m.parse_glb(blob)
        verts,faces=m.mesh_arrays(doc,b)
        v=np.asarray(verts)
        _,raw=components(v,faces,False)
        parts,welded=components(v,faces,True)
        topology={"raw_index_islands":raw,"exact_position_welded_islands":welded,
                  "warning":"exact-position welding can merge touching parts; no anatomical semantics",
                  "maf_logical_id":receipt["logical_id"],"file_sha256":source_sha}
    desc=[d for p in parts if (d:=describe(p)) is not None]
    if not desc:raise ValueError("no nondegenerate supported components")
    groups=discover(desc)
    if case=="synthetic":
        assert sorted(groups[0]["members"])==list(range(6)),groups
        assert sorted(len(g["members"]) for g in groups)==[1,1,6],groups
    independent,shared=make_recipes(desc,groups)
    frozen=digest(canonical({"groups":groups,"recipe":shared}))
    # Evaluation uses held vertices, not used in shape grouping or recipe fitting.
    before,after=evaluate(independent,desc),evaluate(shared,desc)
    obj=synth_obj(shared)
    repeat=[g for g in groups if len(g["members"])>1]
    result={"schema":"oneirifact.public-research.motif-discovery/v1","case":case,"topology":topology,
            "analyzed_components":len(desc),"analyzed_vertices":sum(d["count"] for d in desc),
            "candidate_families":len(groups),"repeated_candidate_families":len(repeat),
            "members_in_repeated_families":sum(len(g["members"]) for g in repeat),
            "reflection_better_pairs":sum(c["parity_hypothesis"]=="reflection_better" for g in groups for c in g["comparisons"]),
            "independent_shape_scalars":3*len(desc),"shared_shape_scalars":3*len(groups),
            "independent_recipe_bytes":len(canonical(independent)),"shared_recipe_bytes":len(canonical(shared)),
            "independent_holdout":before,"shared_holdout":after,
            "frozen_hypothesis_sha256":frozen,"generated_obj_sha256":digest(obj),
            "source_generation":"UNKNOWN; regularity is not evidence of historical procedural authorship",
            "anatomy":"NOT_RUN","native_oneirifact":"NOT_RUN",
            "limits":"PCA descriptor/anchor grouping, exact-position welded islands, vertex holdout not spatial, only analytic ellipsoids, no whole-instance blind transfer"}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    for name,value in [("motif-graph",groups),("recipe-independent",independent),("recipe-shared",shared),("receipt",result)]:
        (out/(name+".json")).write_bytes(canonical(value)+b"\n")
    (out/"procedural.obj").write_bytes(obj)
    (out/"motifs.svg").write_text(svg(desc,groups))
    # Verify generation is replayable solely from serialized recipe, not source geometry.
    replay=synth_obj(json.loads((out/"recipe-shared.json").read_text()))
    assert replay==obj
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--case",choices=["synthetic","mammoth","triceratops"],required=True)
    p.add_argument("--source");p.add_argument("--source-sha")
    p.add_argument("--out",required=True)
    a=p.parse_args();run(a.case,a.source,a.source_sha,a.out)
