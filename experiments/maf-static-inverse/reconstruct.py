#!/usr/bin/env python3
"""R302 real museum GLB -> coarse procedural ellipsoid proxy, held-out evidence.

This research baseline does not assign bone names or infer articulation. It uses
verified MAF candidate inputs, never downloads sources, and independently
synthesizes NEW geometry from fitted parameters (not original mesh replay).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "maf-rig-inverse"))
from reconstruct import read_bundle,parse_glb,Writer,serialize_glb


def mesh_arrays(doc: dict, buf: bytes) -> tuple[list[tuple],list[int]]:
    if len(doc.get("meshes",[])) != 1 or len(doc["meshes"][0].get("primitives",[])) != 1:
        raise ValueError("outside supported single-primitive museum research fixture")
    primitive=doc["meshes"][0]["primitives"][0]
    if primitive.get("mode",4) != 4:
        raise ValueError("expected indexed triangle mesh")
    accessors=doc["accessors"]
    views=doc["bufferViews"]
    pa=accessors[primitive["attributes"]["POSITION"]]
    ia=accessors[primitive["indices"]]
    if pa["componentType"] != 5126 or pa["type"] != "VEC3" or not 1<=pa["count"]<=500000:
        raise ValueError("unsupported vertex position encoding")
    if ia["componentType"] not in (5123,5125) or ia["type"] != "SCALAR" or ia["count"]%3:
        raise ValueError("unsupported triangle index encoding")
    if ia["count"]>1_800_000:
        raise ValueError("triangle budget exceeded")
    def byteslice(a):
        if "sparse" in a:
            raise ValueError("sparse accessor not admitted")
        view=views[a["bufferView"]]
        if view.get("byteStride") or view.get("buffer")!=0:
            raise ValueError("interleaved/external buffer not supported")
        offset=view.get("byteOffset",0)+a.get("byteOffset",0)
        size=a["count"] * (12 if a is pa else (2 if ia["componentType"]==5123 else 4))
        if offset<0 or offset+size>len(buf) or offset+size>view.get("byteOffset",0)+view["byteLength"]:
            raise ValueError("accessor outside view")
        return buf[offset:offset+size]
    verts=list(struct.iter_unpack("<fff",byteslice(pa)))
    if any(not all(math.isfinite(x) and abs(x)<10000 for x in v) for v in verts):
        raise ValueError("nonfinite/out-of-bounds vertices")
    fmt="<H" if ia["componentType"]==5123 else "<I"
    triangles=[item[0] for item in struct.iter_unpack(fmt,byteslice(ia))]
    if any(idx >= len(verts) for idx in triangles):
        raise ValueError("out-of-range triangle index")
    return verts,triangles


def topology_stats(vertex_count: int, faces: list[int]) -> dict:
    parent=list(range(vertex_count))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    for i in range(0,len(faces),3):
        a,b,c=faces[i:i+3]
        ra,rb,rc=root(a),root(b),root(c)
        parent[rb]=ra
        parent[rc]=ra
    counts={}
    for i in range(vertex_count):
        r=root(i)
        counts[r]=counts.get(r,0)+1
    sizes=sorted(counts.values(),reverse=True)
    return {
        "connected_components":len(sizes),
        "largest_component_vertices":sizes[0],
        "largest_component_fraction":sizes[0]/vertex_count,
        "components_ge_100_vertices":sum(n>=100 for n in sizes),
        "components_lt_10_vertices":sum(n<10 for n in sizes),
        "components_are_bones":False,
        "claim":"mesh topology islands, not anatomical bone segmentation"
    }


def quantile(values: list[float], f: float) -> float:
    v=sorted(values)
    i=min(len(v)-1,int((len(v)-1)*f))
    return v[i]


def fit_parts(observed: list[tuple], count: int=32) -> list[dict]:
    # Deterministic spatial binary partition: 32 observed clusters, not 32 bones.
    groups=[observed]
    while len(groups)<count:
        i=max(range(len(groups)),key=lambda i:(len(groups[i]),i))
        group=groups.pop(i)
        if len(group)<50:
            break
        lo=[min(p[k] for p in group) for k in range(3)]
        hi=[max(p[k] for p in group) for k in range(3)]
        axis=max(range(3),key=lambda k:(hi[k]-lo[k],-k))
        group=sorted(group,key=lambda p:p[axis])
        mid=len(group)//2
        groups.extend([group[:mid],group[mid:]])
    fitted=[]
    for group in groups:
        center=[quantile([p[k] for p in group],.5) for k in range(3)]
        radius=[max(.018,(quantile([p[k] for p in group],.9)-
                           quantile([p[k] for p in group],.1))*.58) for k in range(3)]
        fitted.append({"family":"axis-aligned-ellipsoid","center":center,"radii":radius,
                       "training_vertices":len(group)})
    return sorted(fitted,key=lambda e:tuple(round(v,6) for v in e["center"]))


def reconstruction(fits: list[dict]) -> bytes:
    positions,indices=[],[]
    latitude,longitude=12,16
    for ellipsoid in fits:
        first=len(positions)//3
        c,r=ellipsoid["center"],ellipsoid["radii"]
        for row in range(latitude+1):
            polar=math.pi*row/latitude
            for col in range(longitude):
                az=2*math.pi*col/longitude
                sphere=[math.sin(polar)*math.cos(az),math.cos(polar),math.sin(polar)*math.sin(az)]
                positions.extend(c[k]+r[k]*sphere[k] for k in range(3))
        for row in range(latitude):
            for col in range(longitude):
                nxt=(col+1)%longitude
                a=first+row*longitude+col
                b=first+row*longitude+nxt
                c0=first+(row+1)*longitude+col
                d=first+(row+1)*longitude+nxt
                indices.extend([a,b,c0,b,d,c0])
    writer=Writer()
    p=writer.add(struct.pack("<"+"f"*len(positions),*positions),5126,"VEC3",len(positions)//3)
    f=writer.add(struct.pack("<"+"I"*len(indices),*indices),5125,"SCALAR",len(indices))
    doc={
        "asset":{"version":"2.0","generator":"Oneirifact R302 synthetic geometric ellipsoid baseline"},
        "scene":0, "scenes":[{"nodes":[0]}],
        "nodes":[{"name":"Procedural_mesh_from_32_ellipsoids","mesh":0}],
        "meshes":[{"primitives":[{"attributes":{"POSITION":p},"indices":f,"mode":4,"material":0}]}],
        "materials":[{"doubleSided":True,"pbrMetallicRoughness":{
            "baseColorFactor":[.75,.68,.55,1.],"metallicFactor":0.,"roughnessFactor":.9}}],
        "_views":writer.views,"_accessors":writer.accessors,
    }
    return serialize_glb(doc,writer.binary)


def heldout_score(observed: list[tuple], fits: list[dict]) -> dict:
    errors=[]
    for point in observed:
        min_distance=math.inf
        for ell in fits:
            c,r=ell["center"],ell["radii"]
            norm=math.sqrt(sum(((point[k]-c[k])/r[k])**2 for k in range(3)))
            surrogate=abs(norm-1)*min(r)
            min_distance=min(min_distance,surrogate)
        errors.append(min_distance)
    if not errors:
        raise ValueError("empty held-out set")
    errors.sort()
    return {
        "kind":"sample_to_implicit_ellipsoid_shell_SURROGATE_not_Chamfer",
        "heldout_count":len(errors),
        "mean_source_units":sum(errors)/len(errors),
        "median_source_units":errors[len(errors)//2],
        "p95_source_units":errors[int(.95*(len(errors)-1))],
        "max_source_units":max(errors),
        "metric": "unverified GLB source coordinate units; not independently calibrated metres",
    }


def overlay_svg(observed: list[tuple], fits: list[dict]) -> str:
    lo=[min(p[k] for p in observed) for k in (0,2)]
    hi=[max(p[k] for p in observed) for k in (0,2)]
    scale=540/max(1e-8,max(hi[i]-lo[i] for i in (0,1)))
    def xy(p):
        return 30+(p[0]-lo[0])*scale,570-(p[2]-lo[1])*scale
    result=['<svg xmlns="http://www.w3.org/2000/svg" width="600" height="600">',
            '<rect width="600" height="600" fill="#121c28"/>']
    step=max(1,len(observed)//4000)
    for p in observed[::step]:
        x,y=xy(p)
        result.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r=".75" fill="#8cbcd0" opacity=".3"/>')
    for f in fits:
        x,y=xy(f["center"])
        result.append(f'<ellipse cx="{x:.2f}" cy="{y:.2f}" rx="{f["radii"][0]*scale:.2f}" ry="{f["radii"][2]*scale:.2f}" fill="none" stroke="#d4ae75" stroke-width="1.5"/>')
    result.append("</svg>")
    return "".join(result)


def extract(source: Path, expected_sha: str, dest: Path) -> dict:
    receipt, manifest, glb = read_bundle(source,expected_sha)
    doc,buf=parse_glb(glb)
    if doc.get("skins") or doc.get("animations"):
        raise ValueError("this lane is for static museum scans")
    verts,triangles=mesh_arrays(doc,buf)
    topology=topology_stats(len(verts),triangles)
    train=[p for i,p in enumerate(verts) if i%13!=0]
    held=[p for i,p in enumerate(verts) if i%13==0]
    fits=fit_parts(train)
    proxy=reconstruction(fits)
    proxy_doc,_=parse_glb(proxy)
    if proxy_doc.get("skins") or proxy_doc.get("animations"):
        raise ValueError("static proxy accidentally claims rigging")
    if len(proxy_doc["accessors"])!=2:
        raise ValueError("procedural mesh must not reuse donor attributes")
    score=heldout_score(held,fits)
    recipe={
        "schema":"oneirifact.public-research.museum-procedural-baseline/v0.1",
        "source":{"maf_logical_id":receipt["logical_id"],
                  "source_sha256":expected_sha,"foundry_archive_sha256":receipt["archive_sha256"]},
        "training_vertices":len(train),"heldout_vertices":len(held),
        "method":"deterministic spatial partition into parametric ellipsoids",
        "parts":fits,"semantic_bone_segmentation":"NOT_RUN",
        "native_oneirifact":"NOT_RUN",
        "scientific_anatomy":"NOT_QUALIFIED",
    }
    result={
        "schema":"oneirifact.public-research.museum-procedural-qualification/v0.1",
        "maf_source_sha256":expected_sha, "maf_logical_id":receipt["logical_id"],
        "source_vertices":len(verts),"source_triangles":len(triangles)//3,
        "geometry_topology":topology,"procedural_parts":len(fits),
        "proxy_glb_sha256":hashlib.sha256(proxy).hexdigest(),
        "proxy_glb_bytes":len(proxy),
        "proxy_triangles":proxy_doc["accessors"][1]["count"]//3,
        "heldout_score":score,"source_mesh_reused":False,
        "native_oneirifact":"NOT_RUN","anatomical_classification":"NOT_RUN",
        "rigging":"NOT_RUN","status":"real_geometry_coarse_research_baseline",
    }
    dest.mkdir(parents=True,exist_ok=True)
    (dest/"recipe.json").write_text(json.dumps(recipe,sort_keys=True,indent=2)+"\n")
    (dest/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    (dest/"procedural-proxy.glb").write_bytes(proxy)
    (dest/"overlay.svg").write_text(overlay_svg(verts,fits))
    print(json.dumps(result,sort_keys=True))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--maf-candidate",type=Path,required=True)
    p.add_argument("--source-sha256",required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    extract(a.maf_candidate,a.source_sha256,a.out)
