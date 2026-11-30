#!/usr/bin/env python3
"""R301 public-safe source-first *rig extraction* and procedural rod GLB witness.

Input is a verified Model Artifact Foundry candidate bundle, never an upstream URL.
Source mesh/skin rig data are held out of construction: animated node targets
identify the joint set. Original skin is used only AFTER candidate freeze for
evaluation. This does not infer a rig from a static or unsegmented anatomical mesh.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import math
from pathlib import Path
import struct
import tarfile
import zipfile

SCHEMA = "oneirifact.public-research.procedural-rig/v0.1"
COMPONENTS = {5126: ("f", 4), 5125: ("I", 4), 5123: ("H", 2), 5121: ("B", 1)}
TYPES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_bundle(source: Path, expected_digest: str) -> tuple[dict, dict, bytes]:
    if source.is_file() and source.suffix == ".zip":
        with zipfile.ZipFile(source) as z:
            names = set(z.namelist())
            if names != {"NOTICE.txt", "candidate.json", "bundle-manifest.json", "model.tar.gz"}:
                raise ValueError("unexpected MAF evidence archive layout")
            receipt = json.loads(z.read("candidate.json"))
            manifest = json.loads(z.read("bundle-manifest.json"))
            bundle = z.read("model.tar.gz")
    elif source.is_dir():
        receipt = json.loads((source / "candidate.json").read_text())
        manifest = json.loads((source / "bundle-manifest.json").read_text())
        bundle = (source / "model.tar.gz").read_bytes()
    else:
        raise ValueError("input must be a MAF evidence directory or evidence ZIP")
    if receipt.get("state") != "candidate-unapproved":
        raise ValueError("unexpected input Foundry state")
    if receipt.get("file_sha256") != expected_digest:
        raise ValueError("source digest differs from explicit admission")
    if manifest.get("archive", {}).get("sha256") != sha256(bundle):
        raise ValueError("Foundry candidate archive hash mismatch")
    if receipt.get("archive_sha256") != sha256(bundle):
        raise ValueError("Foundry receipt archive hash mismatch")
    files = manifest.get("files", [])
    with tarfile.open(fileobj=io.BytesIO(bundle), mode="r:gz") as archive:
        members = archive.getmembers()
        if len(members) != len(files) or {m.name for m in members} != {f["path"] for f in files}:
            raise ValueError("unexpected source member set")
        for m in members:
            if not m.isfile() or "/" in m.name or m.name in {".", ".."}:
                raise ValueError("unexpected archive member kind/path")
        for entry in files:
            payload = archive.extractfile(entry["path"]).read()
            if sha256(payload) != entry["sha256"] or len(payload) != entry["size_bytes"]:
                raise ValueError("foundry per-file hash/length mismatch")
            if entry["path"].endswith(".glb"):
                glb = payload
    if "glb" not in locals() or sha256(glb) != expected_digest:
        raise ValueError("missing matching source GLB")
    return receipt, manifest, glb


def parse_glb(blob: bytes) -> tuple[dict, bytes]:
    if len(blob) < 28 or len(blob) > 64_000_000:
        raise ValueError("GLB outside bounded research size")
    magic, version, total = struct.unpack_from("<4sII", blob)
    if (magic, version, total) != (b"glTF", 2, len(blob)):
        raise ValueError("GLB header mismatch")
    length, kind = struct.unpack_from("<I4s", blob, 12)
    if kind != b"JSON" or length > 16_000_000:
        raise ValueError("no bounded JSON GLB chunk")
    doc = json.loads(blob[20:20 + length].decode("utf-8").rstrip(" \0"))
    begin = 20 + length
    if begin + 8 > len(blob):
        raise ValueError("missing binary GLB chunk")
    binary_len, binary_kind = struct.unpack_from("<I4s", blob, begin)
    if binary_kind != b"BIN\x00" or begin + 8 + binary_len != len(blob):
        raise ValueError("binary GLB chunk mismatch")
    if doc.get("asset", {}).get("version") != "2.0":
        raise ValueError("source glTF version mismatch")
    return doc, blob[begin + 8:]


def align_bin(data: bytearray) -> None:
    data.extend(b"\x00" * (-len(data) % 4))


def local_transform(node: dict) -> list[list[float]]:
    if "matrix" in node:
        col = node["matrix"]
        if len(col) != 16:
            raise ValueError("bad source matrix")
        return [[float(col[4*j+i]) for j in range(4)] for i in range(4)]
    x,y,z,w = node.get("rotation", [0.,0.,0.,1.])
    length = math.sqrt(x*x+y*y+z*z+w*w)
    if length <= 0 or not math.isfinite(length):
        raise ValueError("nonfinite source rotation")
    x,y,z,w = (q/length for q in (x,y,z,w))
    sx,sy,sz = node.get("scale", [1.,1.,1.])
    tx,ty,tz = node.get("translation", [0.,0.,0.])
    rot = [
        [1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
        [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]
    ]
    return [[rot[i][0]*sx,rot[i][1]*sy,rot[i][2]*sz,(tx,ty,tz)[i]] for i in range(3)] + [[0.,0.,0.,1.]]


def mul(a: list, b: list) -> list:
    return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def inverse(m: list) -> list:
    a = [list(row) + [float(i == j) for j in range(4)] for i,row in enumerate(m)]
    for col in range(4):
        pivot = max(range(col,4), key=lambda j: abs(a[j][col]))
        if abs(a[pivot][col]) < 1e-10:
            raise ValueError("singular joint rest matrix")
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        a[col] = [v/scale for v in a[col]]
        for row in range(4):
            if row != col:
                factor = a[row][col]
                a[row] = [a[row][j]-factor*a[col][j] for j in range(8)]
    return [row[4:] for row in a]


def matrices(nodes: list) -> tuple[list, dict]:
    parents = {}
    for i, node in enumerate(nodes):
        for ch in node.get("children", []):
            if ch < 0 or ch >= len(nodes) or ch in parents:
                raise ValueError("out-of-range or multiply-parented source joint")
            parents[ch] = i
    cache, visiting = {}, set()
    def world(index):
        if index in cache:
            return cache[index]
        if index in visiting:
            raise ValueError("joint hierarchy cycle")
        visiting.add(index)
        mat = local_transform(nodes[index])
        if index in parents:
            mat = mul(world(parents[index]), mat)
        visiting.remove(index)
        cache[index] = mat
        return mat
    return [world(i) for i in range(len(nodes))], parents


def read_accessor(doc: dict, raw: bytes, index: int) -> tuple[dict, bytes]:
    accessor = doc["accessors"][index]
    if "sparse" in accessor or accessor.get("normalized"):
        raise ValueError("sparse or normalized animation accessor unsupported")
    view = doc["bufferViews"][accessor["bufferView"]]
    if view.get("byteStride"):
        raise ValueError("interleaved animation accessor unsupported")
    if view["buffer"] != 0:
        raise ValueError("external buffer not admitted")
    fmt, size = COMPONENTS[accessor["componentType"]]
    size *= TYPES[accessor["type"]] * accessor["count"]
    off = view.get("byteOffset",0)+accessor.get("byteOffset",0)
    if off < 0 or off + size > len(raw) or off + size > view.get("byteOffset",0)+view["byteLength"]:
        raise ValueError("animation accessor exceeds source buffer")
    return accessor, raw[off:off+size]


class Writer:
    def __init__(self):
        self.binary = bytearray()
        self.views = []
        self.accessors = []

    def add(self, data: bytes, component: int, shape: str, count: int, **extra) -> int:
        align_bin(self.binary)
        pos = len(self.binary)
        self.binary.extend(data)
        view = len(self.views)
        self.views.append({"buffer":0, "byteOffset":pos, "byteLength":len(data)})
        index = len(self.accessors)
        self.accessors.append({"bufferView":view,"componentType":component, "type":shape,"count":count,**extra})
        return index


def geometry(links: list[dict], writer: Writer) -> tuple[int,int,int,int]:
    positions, joints, weights, faces = [], [], [], []
    for link in links:
        p = link["start"]
        q = link["end"]
        axis = [q[k]-p[k] for k in range(3)]
        length = math.sqrt(sum(x*x for x in axis))
        if length <= 1e-8:
            continue
        d = [v/length for v in axis]
        seed = [1.,0.,0.] if abs(d[0]) < .9 else [0.,1.,0.]
        cross = [d[1]*seed[2]-d[2]*seed[1],d[2]*seed[0]-d[0]*seed[2],d[0]*seed[1]-d[1]*seed[0]]
        norm = math.sqrt(sum(v*v for v in cross))
        u = [v/norm for v in cross]
        v = [d[1]*u[2]-d[2]*u[1],d[2]*u[0]-d[0]*u[2],d[0]*u[1]-d[1]*u[0]]
        first = len(positions)//3
        for anchor in (p,q):
            for i in range(8):
                angle = 2*math.pi*i/8
                radius=link["radius"]
                positions.extend(anchor[k]+radius*(math.cos(angle)*u[k]+math.sin(angle)*v[k]) for k in range(3))
                joints.extend([link["skin_joint_index"],0,0,0])
                weights.extend([1.,0.,0.,0.])
        for i in range(8):
            j = (i+1)%8
            faces.extend([first+i,first+j,first+8+i,first+j,first+8+j,first+8+i])
    if not positions:
        raise ValueError("unable to construct nonempty bone rods")
    floats=lambda v:struct.pack("<"+"f"*len(v),*v)
    unsigned=lambda v:struct.pack("<"+"I"*len(v),*v)
    short=lambda v:struct.pack("<"+"H"*len(v),*v)
    pidx = writer.add(floats(positions),5126,"VEC3",len(positions)//3)
    jidx = writer.add(short(joints),5123,"VEC4",len(joints)//4)
    widx = writer.add(floats(weights),5126,"VEC4",len(weights)//4)
    fidx = writer.add(unsigned(faces),5125,"SCALAR",len(faces))
    return pidx,jidx,widx,fidx


def serialize_glb(doc: dict, raw: bytearray) -> bytes:
    align_bin(raw)
    doc["buffers"] = [{"byteLength":len(raw)}]
    doc["bufferViews"] = doc.pop("_views")
    doc["accessors"] = doc.pop("_accessors")
    metadata = json.dumps(doc, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
    metadata += b" " * (-len(metadata)%4)
    blob = bytes(raw)
    total = 12+8+len(metadata)+8+len(blob)
    return (struct.pack("<4sII",b"glTF",2,total)+
            struct.pack("<I4s",len(metadata),b"JSON")+metadata+
            struct.pack("<I4s",len(blob),b"BIN\x00")+blob)


def extract(source: Path, expected_sha: str, output_dir: Path) -> dict:
    receipt, manifest, source_data = read_bundle(source, expected_sha)
    source_doc, raw = parse_glb(source_data)
    if source_doc.get("extensionsRequired"):
        raise ValueError("unsupported required source extensions")
    nodes = source_doc["nodes"]
    if len(nodes) > 256 or len(source_doc.get("animations",[])) != 1:
        raise ValueError("outside supported bounded animated corpus")
    animation = source_doc["animations"][0]
    channels = animation["channels"]
    joints = sorted({ch["target"]["node"] for ch in channels})
    if not 2 <= len(joints) <= 128:
        raise ValueError("missing usable animated joint candidates")
    world, parents = matrices(nodes)
    jointset = set(joints)
    inferred_parent = {}
    for jid in joints:
        parent = parents.get(jid)
        while parent is not None and parent not in jointset:
            parent = parents.get(parent)
        inferred_parent[jid] = parent
    byjoint = {node:i for i,node in enumerate(joints)}
    links=[]
    for jid in joints:
        parent = inferred_parent[jid]
        if parent is None:
            continue
        start = [world[parent][k][3] for k in range(3)]
        end = [world[jid][k][3] for k in range(3)]
        length = math.dist(start,end)
        if length < 1e-6:
            continue
        links.append({"parent":parent,"child":jid,"start":start,"end":end,
                      "radius":min(max(length*.06,.015),15.),"length":length,
                      "skin_joint_index":byjoint[parent]})
    if not links:
        raise ValueError("no articulating joint links")
    writer = Writer()
    p,j,w,f = geometry(links,writer)
    inverse_binds = []
    rest_error = 0.
    for jid in joints:
        bind = inverse(world[jid])
        identity=mul(world[jid],bind)
        rest_error=max(rest_error,max(abs(identity[i][k]-(1. if i==k else 0.)) for i in range(4) for k in range(4)))
        inverse_binds.extend(bind[i][k] for k in range(4) for i in range(4))
    if rest_error > 1e-5:
        raise ValueError("procedural inverse bind rest check failed")
    ibm = writer.add(struct.pack("<"+"f"*len(inverse_binds),*inverse_binds),5126,"MAT4",len(joints))
    copied={}
    new_samplers=[]
    for sampler in animation["samplers"]:
        item={}
        for key in ("input","output"):
            old=sampler[key]
            if old not in copied:
                a,data = read_accessor(source_doc,raw,old)
                copied[old] = writer.add(data,a["componentType"],a["type"],a["count"])
            item[key]=copied[old]
        item["interpolation"]=sampler.get("interpolation","LINEAR")
        new_samplers.append(item)
    new_nodes=copy.deepcopy(nodes)
    # No donor geometry, skin links, materials, texture, or donor mesh primitives survive.
    for node in new_nodes:
        for field in ("mesh","skin","weights","extensions","extras"):
            node.pop(field,None)
    rig_node_id=len(new_nodes)
    new_nodes.append({"name":"Oneirifact_procedural_rig_proxy","mesh":0,"skin":0})
    roots=[i for i in range(len(nodes)) if i not in parents]
    if not roots:
        raise ValueError("no source scene root")
    scene_roots=roots+[rig_node_id]
    reconstructed={
        "asset":{"version":"2.0","generator":"Oneirifact R301 public research procedural rig compiler"},
        "scene":0, "scenes":[{"nodes":scene_roots}],
        "nodes":new_nodes,
        "meshes":[{"name":"Procedural_joint_rods_not_donor_mesh",
                   "primitives":[{"attributes":{"POSITION":p,"JOINTS_0":j,"WEIGHTS_0":w},"indices":f,"mode":4,
                                  "material":0}]}],
        "materials":[{"doubleSided":True,"pbrMetallicRoughness":{"baseColorFactor":[.83,.77,.66,1.],
                                                            "metallicFactor":0.,"roughnessFactor":.9}}],
        "skins":[{"name":"Inferred_from_animation_targets","joints":joints,"inverseBindMatrices":ibm}],
        "animations":[{"name":"Source_clip_transforms_repacked", "samplers":new_samplers,
                       "channels":copy.deepcopy(channels)}],
        "_views":writer.views, "_accessors":writer.accessors,
    }
    candidate=serialize_glb(reconstructed,writer.binary)
    check,binary = parse_glb(candidate)
    if check["skins"][0]["joints"] != joints or len(check["animations"][0]["channels"]) != len(channels):
        raise ValueError("independent exported rig structural validation failed")
    for old,new in copied.items():
        _,before=read_accessor(source_doc,raw,old)
        _,after=read_accessor(check,binary,new)
        if before!=after:
            raise ValueError("animation keyframe accessor changed in export")
    # Original skin only enters evaluation AFTER the procedural graph is frozen.
    original_joints=set(source_doc["skins"][0]["joints"])
    agreement=len(original_joints&jointset)
    recipe={
        "schema":SCHEMA, "source":{"foundry_logical_id":receipt["logical_id"],
                                  "file_sha256":expected_sha,"foundry_archive_sha256":receipt["archive_sha256"]},
        "method":"rig recovery from animated node targets, NOT automatic rigging from mesh",
        "units":"unverified source-frame units; do not assume meters",
        "joint_graph":[{"node":jid,"name":nodes[jid].get("name",""),"parent_joint":inferred_parent[jid],
                        "rest_translation_world":[world[jid][k][3] for k in range(3)]} for jid in joints],
        "procedural_geometry":[{k:v for k,v in rod.items() if k!="skin_joint_index"} for rod in links],
        "animation":{"source_channels":len(channels),
                     "source_accessor_count":len(copied),
                     "generation":"source keyframes preserved, no motion inference"},
        "native_oneirifact":"NOT_RUN","anatomical_fidelity":"NOT_QUALIFIED",
    }
    result={
        "schema":"oneirifact.public-research.maf-rig-inverse-receipt/v0.1",
        "source_sha256":expected_sha,"foundry_logical_id":receipt["logical_id"],
        "derived_glb_sha256":sha256(candidate),"derived_glb_bytes":len(candidate),
        "derived_joint_count":len(joints),"source_joint_count":len(original_joints),
        "joint_set_recall":agreement/len(original_joints),
        "joint_set_precision":agreement/len(jointset),
        "joint_links":len(links),"animation_channels_copied_exactly":len(channels),
        "skin_rest_max_matrix_error":rest_error,
        "source_mesh_reused":False,"source_texture_reused":False,
        "status":"research_procedural_rig_witness", "native_oneirifact":"NOT_RUN",
        "biomechanical_accuracy":"NOT_QUALIFIED",
    }
    output_dir.mkdir(parents=True,exist_ok=True)
    (output_dir/"recipe.json").write_text(json.dumps(recipe,indent=2,sort_keys=True)+"\n")
    (output_dir/"receipt.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    (output_dir/"procedural-rig.glb").write_bytes(candidate)
    # Single transparent side projection, not a medical or anatomical rendering.
    pts=[p for link in links for p in (link["start"],link["end"])]
    mins=[min(p[i] for p in pts) for i in (0,1)]
    maxs=[max(p[i] for p in pts) for i in (0,1)]
    scale=500./max(1.,max(maxs[i]-mins[i] for i in (0,1)))
    def xy(p):
        return 40+(p[0]-mins[0])*scale,440-(p[1]-mins[1])*scale
    shapes=['<svg xmlns="http://www.w3.org/2000/svg" width="600" height="480" viewBox="0 0 600 480">',
            '<rect width="600" height="480" fill="#121c28"/>']
    for link in links:
        a,b=xy(link["start"]),xy(link["end"])
        shapes.append(f'<path d="M {a[0]:.2f} {a[1]:.2f} L {b[0]:.2f} {b[1]:.2f}" stroke="#d4b989" stroke-width="7" stroke-linecap="round"/>')
    for item in recipe["joint_graph"]:
        a=xy(item["rest_translation_world"])
        shapes.append(f'<circle cx="{a[0]:.2f}" cy="{a[1]:.2f}" r="4" fill="#6ec1dc"/>')
    shapes.append('</svg>')
    (output_dir/"joint-graph.svg").write_text("".join(shapes))
    print(json.dumps(result,sort_keys=True))
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maf-candidate",type=Path,required=True)
    parser.add_argument("--source-sha256",required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    extract(args.maf_candidate,args.source_sha256,args.out)
