#!/usr/bin/env python3
"""Independent 3-D ray comparison of exact original proxy meshes and explicit unions."""
import argparse,hashlib,io,json,sys,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-independent-ray-v1"))
import verify as v
p=v.p;h=v.h;o=v.o
PINS={"museum":((15701133304,1199151,"e1dc93958b4794a8484ee3396d28f24f674477d2130151056a4b82bc9b6e092d"),(15705566625,839948,"270bb95a4e733dbac573c82ab80035213dddbbf4a2502384890d2496e81c298d"),("mammoth","triceratops")),"character":((15700993548,1159873,"b733cf7b6f48ab3ca45dbfe2e811e0e7bf07996d3e0811aa5544bbea012ca431"),(15704029249,820031,"446af3345f3fb8dea63c2cb387ff8077a720bf73e0ed8284997f29a14b09cbee"),("r245-male185flat","r245-female155flat"))}
HEADS=("5d9ff3d1d5d145754180338531630cd11ef22dc1","613104138d3c711486fdc9d76b1c5e10dc8300a5")
ANGLES=[(31,-41),(96,35),(171,-26),(218,42),(277,-17),(348,23)]
def sha(b):return hashlib.sha256(b).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def archive(path,spec,head):
    b=path.read_bytes();assert len(b)==spec[1] and sha(b)==spec[2]
    z=zipfile.ZipFile(io.BytesIO(b));assert len(z.infolist())<=500 and sum(i.file_size for i in z.infolist())<=64000000 and z.testzip() is None
    assert len(set(z.namelist()))==len(z.namelist()) and z.read("source-commit.txt").decode().strip()==head
    return z
def volume(q,f):
    q=q-q.mean(0)
    return float(np.einsum("ij,ij->i",q[f[:,0]],np.cross(q[f[:,1]],q[f[:,2]])).sum()/6)
def intent_policy(operation,relation,common_frame,articulation):
    # Explicit semantics only. An unknown relationship cannot be inferred from geometry overlap.
    return operation=="solid_union" and relation=="same_authored_solid" and common_frame is True and articulation=="rigid_common"
def controls():
    d=v.independent_controls()
    cases=[("solid_union","same_authored_solid",True,"rigid_common",True),("solid_union","independent_parts",True,"rigid_common",False),("solid_union","same_authored_solid",True,"independent_motion",False),("solid_union","unknown",True,"rigid_common",False),("solid_union","same_authored_solid",False,"rigid_common",False),("assembly","same_authored_solid",True,"rigid_common",False)]
    for op,r,frame,a,expected in cases:assert intent_policy(op,r,frame,a)==expected
    d["intent_controls"]=len(cases);return d
def case(a,b,name,out):
    out.mkdir();orig=json.loads(a.read(name+"/report.json"));freeze=a.read(name+"/frozen-candidates.json");assert sha(freeze)==orig["freeze_sha256"]
    ur=json.loads(b.read(name+"/report.json"));rows={};panels=[]
    for tag,rec in sorted(json.loads(freeze)["rows"].items()):
        sr=ur["rows"][tag];assert sr["state"]=="PRODUCED"
        g=a.read(name+"/"+tag+"-candidate.glb");r=a.read(name+"/"+tag+"-recipe.json");u=b.read(name+"/"+tag+"-union.glb");rr=b.read(name+"/"+tag+"-union-recipe.json")
        assert sha(g)==rec["glb_sha256"]==sr["source_glb_sha256"] and sha(r)==rec["recipe_sha256"]==sr["source_recipe_sha256"]
        assert sha(u)==sr["union_sha256"] and sha(rr)==sr["union_recipe_sha256"]
        recipe=json.loads(rr);assert recipe["operation"]=="explicit_intentional_solid_union" and recipe["source_recipe_sha256"]==sha(r) and recipe["parts"]==json.loads(r)["parts"]
        q,f=v.parse_glb(g);w,t=v.parse_glb(u)
        topo=v.topology(w,t);assert not any(topo[k] for k in ("degenerate","boundary","nonmanifold","orientation_errors"))
        ov=volume(q,f);uv=volume(w,t);assert ov>0 and uv>0
        stats=sr["stats"];assert abs(ov-stats["component_volume_sum"])<=max(1e-7,1e-5*ov) and abs(uv-stats["kernel_union_volume"])<=max(1e-7,1e-5*uv) and uv<=ov+1e-6
        vv=[]
        for angle in ANGLES:
            cam=v.camera(*angle);old=v.ray(q,f,cam);new=v.ray(w,t,cam);m=v.compare(old,new)
            vv.append({"angle":angle,**m,"within_tolerance":m["xor_pixels"]<=2 and m["depth_max"] is not None and m["depth_max"]<=2e-5})
            if tag=="hybrid-512":panels.append((old["mask"],new["mask"]))
        rows[tag]={"source_sha256":sha(g),"union_sha256":sha(u),"topology":topo,"component_sum_volume":ov,"union_volume":uv,"volume_reduction_fraction":max(0.,(ov-uv)/ov),"views":vv,"scoped_pass":all(x["within_tolerance"] for x in vv),"composition_intent":"explicit diagnostic union only; not anatomical relation inference"}
    v.panel(out/"review.png",panels)
    rep={"subject":name,"candidates":len(rows),"passed":sum(x["scoped_pass"] for x in rows.values()),"triangles":sum(x["topology"]["triangles"] for x in rows.values()),"views":sum(len(x["views"]) for x in rows.values()),"xor_pixels":sum(r["xor_pixels"] for x in rows.values() for r in x["views"]),"max_xor":max(r["xor_pixels"] for x in rows.values() for r in x["views"]),"max_depth_delta":max((r["depth_max"] or 0.) for x in rows.values() for r in x["views"]),"rows":rows}
    write(out/"report.json",rep);print(json.dumps({k:x for k,x in rep.items() if k!="rows"},sort_keys=True),flush=True);return rep
def main():
    a=argparse.ArgumentParser();a.add_argument("--group",choices=list(PINS),required=True);a.add_argument("--source",type=Path,required=True);a.add_argument("--union",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert h.p.blob(Path(h.__file__).read_bytes())=="c323f16aa1df8003cc9ed16306cbf0ca80628fed"
    assert sha(Path(v.__file__).read_bytes())=="af68081afc57515efa504bef5212c3656f4e4812ff237c61cd579cc804e15ded"
    ctrl=controls();ps,pu,names=PINS[a.group]
    with archive(a.source,ps,HEADS[0]) as z,archive(a.union,pu,HEADS[1]) as u:
        rows=[case(z,u,n,a.out/n) for n in names]
    write(a.out/"report.json",{"group":a.group,"source_sha256":sha(Path(__file__).read_bytes()),"controls":ctrl,"source_artifact":ps[0],"union_artifact":pu[0],"subjects":[{k:x for k,x in r.items() if k!="rows"} for r in rows],"scope":"Independent ray and index/volume check; fresh comparison angles, not fresh reconstruction truth or continuous collision qualification. Explicit intent policy is a synthetic control, not integrated native semantics."})
if __name__=="__main__":main()
