#!/usr/bin/env python3
"""Standalone original synthetic critic smoke test; not human or product QA.

Run: python3 rdte/critic_pilot/pilot.py --out /tmp/critic-pilot
No network, dependencies, models, real media, or private input. Each case has a
scene and three RGB/depth pairs. Truth and deterministic reports are kept
separate from model-input packets. All cases are development smoke fixtures.
"""
import argparse
import hashlib
import json
import struct
import zlib
from pathlib import Path

SIZE = 192
VIEWS = {"front": (0, 2, 1, -1), "top": (0, 1, 2, 1),
         "side": (1, 2, 0, 1)}
COLORS = ((207, 63, 54), (39, 101, 193))
REQUIREMENTS = {
    "clearance": "The red and blue solid boxes must not interpenetrate.",
    "support": "The red solid box must rest on the ground plane z=0.",
    "symmetry": "The red and blue boxes must be mirror images across x=0.",
    "depth": "The red box must be in front of the blue box in the front view (smaller y is nearer).",
    "containment": "The red solid box must be wholly inside the blue wireframe bounds.",
    "connection": "The red and blue boxes must touch face-to-face along x, with positive shared face area.",
}

def box(lo, hi, wire=False):
    assert len(lo) == len(hi) == 3 and all(-8 <= a < b <= 8 for a, b in zip(lo, hi))
    return {"lo": list(lo), "hi": list(hi), "wire": wire}

def cases():
    # Expected verdicts are authored independently from the numerical oracle.
    fixtures = {
        "clearance": [
            (box((-5,-2,0),(-1,2,4)),box((1,-2,0),(5,2,4))),
            (box((-5,-2,0),(2,2,4)),box((1,-2,0),(5,2,4)))],
        "support": [
            (box((-2,-2,0),(2,2,4)),box((4,-2,0),(6,2,1))),
            (box((-2,-2,2),(2,2,6)),box((4,-2,0),(6,2,1)))],
        "symmetry": [
            (box((-5,-2,0),(-2,2,3)),box((2,-2,0),(5,2,3))),
            (box((-5,-2,0),(-2,2,3)),box((1,-2,0),(4,2,3)))],
        "depth": [
            (box((-3,-4,1),(2,-2,5)),box((-2,2,2),(3,4,6))),
            (box((-3,2,1),(2,4,5)),box((-2,-4,2),(3,-2,6)))],
        "containment": [
            (box((-2,-2,1),(2,2,4)),box((-4,-4,0),(4,4,6),True)),
            (box((-2,-2,1),(5,2,4)),box((-4,-4,0),(4,4,6),True))],
        "connection": [
            (box((-5,-2,0),(0,2,4)),box((0,-1,1),(4,1,3))),
            (box((-5,-2,0),(-1,2,4)),box((0,-1,1),(4,1,3)))],
    }
    out = []
    for family, pair in fixtures.items():
        for i, objects in enumerate(pair):
            ident = hashlib.sha256(f"synthetic-pilot-v1/{family}/{i}".encode()).hexdigest()[:16]
            scene = {"id":ident, "requirement":REQUIREMENTS[family],
                     "objects":[dict(obj, id=name, rgb=list(color))
                                for obj,name,color in zip(objects,("red","blue"),COLORS)],
                     "units":"arbitrary", "coordinates":"right-handed x,y,z; z up",
                     "camera_views": {k: {"horizontal_axis": h, "vertical_axis": v,
                                          "depth_axis": d, "near_sign": s,
                                          "axis_bounds": [-8,8]}
                                      for k,(h,v,d,s) in VIEWS.items()},
                     "depth_encoding":"0 background, 1..255 normalized increasing nearness; wire excluded"}
            out.append((ident, family, i == 0, scene))
    return sorted(out)

def oracle(family, scene):
    a,b = scene["objects"]
    lo,hi,p,q = a["lo"],a["hi"],b["lo"],b["hi"]
    overlap = [min(hi[k],q[k])-max(lo[k],p[k]) for k in range(3)]
    if family == "clearance":
        return not all(x>0 for x in overlap), {"overlap_extents":overlap}
    if family == "support":
        return lo[2]==0, {"red_ground_offset":lo[2]}
    if family == "symmetry":
        error = [abs(lo[0]+q[0]),abs(hi[0]+p[0])] + [
            abs(x-y) for k in (1,2) for x,y in ((lo[k],p[k]),(hi[k],q[k]))]
        return max(error)==0, {"mirror_errors":error}
    if family == "depth":
        return hi[1]<p[1], {"front_clearance":p[1]-hi[1]}
    if family == "containment":
        outside = [max(p[k]-lo[k],hi[k]-q[k],0) for k in range(3)]
        return max(outside)==0, {"outside_extents":outside}
    if family == "connection":
        gap = max(p[0]-hi[0],lo[0]-q[0])
        return gap==0 and overlap[1]>0 and overlap[2]>0, {
            "signed_gap_x":gap,"shared_face_area":max(overlap[1],0)*max(overlap[2],0)}
    raise ValueError(family)

def png(path, pixels, channels):
    def chunk(tag, data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data)&0xffffffff)
    rows = b"".join(b"\0"+bytes(pixels[i:i+SIZE*channels])
                    for i in range(0,len(pixels),SIZE*channels))
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+
        chunk(b"IHDR",struct.pack(">IIBBBBB",SIZE,SIZE,8,2 if channels==3 else 0,0,0,0))+
        chunk(b"IDAT",zlib.compress(rows,9))+chunk(b"IEND",b""))

def render(scene, view, folder):
    h,v,d,sign=VIEWS[view]
    rgb=bytearray([242,242,242]*(SIZE*SIZE))
    depth=bytearray(SIZE*SIZE)
    # Ground reference line in views that contain z.
    if v==2:
        for x in range(SIZE):
            i=(SIZE//2*SIZE+x)*3
            rgb[i:i+3]=bytes((100,100,100))
    def px(x): return round((x+8)*SIZE/16)
    def py(x): return SIZE-px(x)
    for obj in sorted(scene["objects"],key=lambda x:x["wire"]):
        lo,hi=obj["lo"],obj["hi"]
        x0,x1,y0,y1=px(lo[h]),px(hi[h]),py(hi[v]),py(lo[v])
        near=sign*(hi[d] if sign>0 else lo[d])
        value=1+round((near+8)*254/16)
        for y in range(y0,y1):
            for x in range(x0,x1):
                i=y*SIZE+x
                if obj["wire"]:
                    if min(x-x0,x1-1-x,y-y0,y1-1-y)<2:
                        rgb[i*3:i*3+3]=bytes(obj["rgb"])
                elif value>depth[i]:
                    depth[i]=value
                    rgb[i*3:i*3+3]=bytes(obj["rgb"])
    png(folder/(view+".png"),rgb,3)
    png(folder/(view+"-depth.png"),depth,1)

def write_json(path, value):
    path.write_text(json.dumps(value,sort_keys=True,indent=2)+"\n",encoding="utf-8")

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify(root):
    manifest=json.loads((root/"manifest.json").read_text())
    actual={p.relative_to(root).as_posix():digest(p) for p in root.rglob("*")
            if p.is_file() and p.name!="manifest.json"}
    if actual!=manifest["files"]:
        raise ValueError("manifest mismatch")
    return len(actual)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    root=args.out
    root.mkdir(parents=True,exist_ok=False)
    truth, reports=[],[]
    for ident,family,expected,scene in cases():
        folder=root/"inputs"/ident
        folder.mkdir(parents=True)
        write_json(folder/"scene.json",scene)
        write_json(folder/"task.json",{"id":ident,"requirement":scene["requirement"],
                                        "colors":{"red":"red","blue":"blue"},
                                        "view_names":list(VIEWS),"ground_line":"gray where visible"})
        for view in VIEWS:
            render(scene,view,folder)
        observed,evidence=oracle(family,scene)
        truth.append({"id":ident,"family":family,"valid":expected})
        reports.append({"id":ident,"valid":observed,"evidence":evidence,
                        "scene_sha256":digest(folder/"scene.json")})
        if observed!=expected:
            raise AssertionError(f"oracle disagrees with authored truth: {ident}")
    if len(truth)!=12 or sum(t["valid"] for t in truth)!=6:
        raise AssertionError("incorrect fixture balance")
    write_json(root/"truth.json",truth)
    write_json(root/"oracle.json",reports)
    write_json(root/"summary.json",{"fixture_count":12,"valid":6,"invalid":6,
        "oracle_correct":12,"rgb_views":36,"depth_views":36,
        "model_evaluations":0,"qualification":"synthetic development smoke only"})
    write_json(root/"manifest.json",{"schema":"synthetic-critic-pilot/v1",
        "files":{p.relative_to(root).as_posix():digest(p) for p in sorted(root.rglob("*")) if p.is_file()}})
    count=verify(root)
    # Confirm the custody checker rejects a deliberately altered artifact.
    target=next((root/"inputs").glob("*/front.png"))
    original=target.read_bytes()
    target.write_bytes(original+b"tamper")
    try:
        verify(root)
    except ValueError:
        pass
    else:
        raise AssertionError("tamper incorrectly admitted")
    finally:
        target.write_bytes(original)
    if verify(root)!=count:
        raise AssertionError("restore failed")
    print(json.dumps({"fixtures":12,"oracle_correct":12,"files_verified":count,
                      "tamper_rejected":True,"model_evaluations":0},sort_keys=True))

if __name__=="__main__":
    main()
