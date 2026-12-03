#!/usr/bin/env python3
"""Bounded Boolean-solid experiment on exact frozen public proxy component recipes."""
import argparse,collections,hashlib,importlib.metadata,io,json,sys,time,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
import manifold3d as md
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-fresh-realistic-hybrid-v1"))
import hybrid as h
p=h.p;o=h.o
PINS={"museum":(15701133304,1199151,"e1dc93958b4794a8484ee3396d28f24f674477d2130151056a4b82bc9b6e092d",("mammoth","triceratops")),"character":(15700993548,1159873,"b733cf7b6f48ab3ca45dbfe2e811e0e7bf07996d3e0811aa5544bbea012ca431",("r245-male185flat","r245-female155flat"))}
HEAD="5d9ff3d1d5d145754180338531630cd11ef22dc1"
ANGLES=h.OBS+h.HELD
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,x):path.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def mesh(v,f):
    return md.Manifold(mesh=md.Mesh(vert_properties=np.ascontiguousarray(v,dtype=np.float32),tri_verts=np.ascontiguousarray(f,dtype=np.uint32)))
def good(m):
    return str(m.status()).split(".")[-1]=="NoError" and not m.is_empty()
def arrays(m):
    q=m.to_mesh();v=np.asarray(q.vert_properties)[:,:3].astype(float);f=np.asarray(q.tri_verts,dtype=np.int64)
    assert 0<len(v)<=200000 and 0<len(f)<=400000 and np.isfinite(v).all() and f.min()>=0 and f.max()<len(v)
    return v,f
def audit(v,f):
    edges=collections.Counter();directed=collections.Counter()
    for a,b,c in f.tolist():
        for i,j in ((a,b),(b,c),(c,a)):edges[tuple(sorted((i,j)))]+=1;directed[(i,j)]+=1
    area=np.linalg.norm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]),axis=1)/2
    q=v-v.mean(0);volume=float(np.einsum("ij,ij->i",q[f[:,0]],np.cross(q[f[:,1]],q[f[:,2]])).sum()/6)
    return {"vertices":len(v),"triangles":len(f),"degenerate":int((area<=1e-12).sum()),"boundary":sum(n==1 for n in edges.values()),"nonmanifold":sum(n>2 for n in edges.values()),"orientation_errors":sum(directed[(a,b)]!=directed[(b,a)] for a,b in edges),"signed_volume":volume}
def closed(a):
    return not any(a[k] for k in ("degenerate","boundary","nonmanifold","orientation_errors")) and a["signed_volume"]>0
def union(parts):
    ms=[]
    for part in parts:
        v,f=h.mesh(part);m=mesh(v,f)
        if not good(m):raise ValueError("input status: "+str(m.status()))
        ms.append(m)
    total=sum(float(m.volume()) for m in ms);u=ms[0]
    for m in ms[1:]:
        u=u+m
        if not good(u):raise ValueError("union status: "+str(u.status()))
    v,f=arrays(u);a=audit(v,f);vol=float(u.volume())
    return v,f,{"component_volume_sum":total,"kernel_union_volume":vol,"independent_triangle_audit":a,"union_volume_le_component_sum":vol<=total+1e-6,"volume_agreement":abs(vol-a["signed_volume"])<=max(1e-7,1e-5*vol),"volume_reduction_fraction":max(0.,(total-vol)/total),"closed_oriented":closed(a)}
def controls():
    a=md.Manifold.cube((1,1,1))
    for label,b,expected in (("overlap",a.translate((.5,0,0)),1.5),("disjoint",a.translate((2,0,0)),2.),("nested",md.Manifold.cube((.5,.5,.5)).translate((.25,.25,.25)),1.),("face_touch",a.translate((1,0,0)),2.)):
        u=a+b;assert good(u);v,f=arrays(u);r=audit(v,f);assert closed(r) and abs(float(u.volume())-expected)<1e-6 and abs(r["signed_volume"]-expected)<1e-6,label
    v,f=arrays(a);bad=mesh(v,f[:-1]);assert not good(bad)
    return {"analytic_overlap":True,"analytic_disjoint":True,"analytic_nested":True,"analytic_face_touch":True,"open_mesh_rejected":True}
def views(v,f,uv,uf):
    rows=[];images=[]
    for az,el in ANGLES:
        a=o.render(v,f,o.camera(az,el));b=o.render(uv,uf,o.camera(az,el));both=a["mask"]&b["mask"];xor=int(np.count_nonzero(a["mask"]!=b["mask"]))
        diff=float(np.max(np.abs(a["depth"][both]-b["depth"][both]))) if both.any() else None
        rows.append({"angle":[az,el],"mask_xor":xor,"overlap_max_depth_delta":diff,"within_tolerance":xor<=2 and diff is not None and diff<=2e-5})
        images.append((a,b))
    return rows,images
def review(path,images):
    im=Image.new("RGB",(o.N*3,o.N*len(images)+25),"white");d=ImageDraw.Draw(im)
    for i,t in enumerate(("Source components","Boolean union","Mask difference")):d.text((i*o.N+3,7),t,fill="black")
    for j,(a,b) in enumerate(images):
        diff=np.full((o.N,o.N,3),245,np.uint8);diff[a["mask"]!=b["mask"]]=[195,40,40]
        for i,x in enumerate((a["rgb"],b["rgb"],diff)):im.paste(Image.fromarray(x),(i*o.N,25+j*o.N))
    im.save(path)
def case(z,name,out):
    out.mkdir();prior=json.loads(z.read(name+"/report.json"));freeze=z.read(name+"/frozen-candidates.json");assert sha(freeze)==prior["freeze_sha256"]
    rows={}
    for tag,r in sorted(json.loads(freeze)["rows"].items()):
        start=time.monotonic();rb=z.read(name+"/"+tag+"-recipe.json");gb=z.read(name+"/"+tag+"-candidate.glb")
        assert sha(rb)==r["recipe_sha256"] and sha(gb)==r["glb_sha256"]
        parts=json.loads(rb)["parts"];v,f=h.compile_parts(parts);assert p.glb(v,f)==gb
        result={"source_recipe_sha256":sha(rb),"source_glb_sha256":sha(gb),"parts":len(parts),"source_triangles":len(f)}
        try:
            q,g,stats=union(parts);b=p.glb(q,g);d,data=o.static.parse_glb(b);vv,ff=o.static.mesh_arrays(d,data);assert np.array_equal(np.asarray(vv),q) and np.array_equal(np.asarray(ff).reshape(-1,3),g)
            rec={"schema":"oneirifact.public-rdte.boolean-union/v1","operation":"explicit_intentional_solid_union","parts":parts,"source_recipe_sha256":sha(rb),"unknown_hidden_geometry":True,"not_native_graph":True,"kernel":"manifold3d==3.2.1"}
            write(out/(tag+"-union-recipe.json"),rec);(out/(tag+"-union.glb")).write_bytes(b)
            q2,g2,_=union(json.loads((out/(tag+"-union-recipe.json")).read_text())["parts"]);same=p.glb(q2,g2)==b
            rr,im=views(v,f,q,g)
            result.update({"state":"PRODUCED","union_sha256":sha(b),"union_recipe_sha256":sha((out/(tag+"-union-recipe.json")).read_bytes()),"recipe_replay_exact":same,"stats":stats,"views":rr,"render_equivalent":all(x["within_tolerance"] for x in rr),"qualified_scoped":same and all(x["within_tolerance"] for x in rr) and stats["closed_oriented"] and stats["volume_agreement"] and stats["union_volume_le_component_sum"]})
            if tag=="hybrid-512":review(out/"review.png",im[:4]+im[-4:])
        except (ValueError,RuntimeError,AssertionError) as e:
            result.update({"state":"HELD","reason":type(e).__name__+": "+str(e),"qualified_scoped":False})
        result["seconds"]=time.monotonic()-start;rows[tag]=result
    report={"subject":name,"scope":"Explicit union of previously generated proxy solids; not inferred anatomical semantics, not source-solid ground truth, not collision-free anatomy or native integration. Independent index/volume and existing raster comparisons.","candidate_count":len(rows),"produced":sum(x["state"]=="PRODUCED" for x in rows.values()),"qualified_scoped":sum(x["qualified_scoped"] for x in rows.values()),"rows":rows}
    write(out/"report.json",report);print(json.dumps({**{k:v for k,v in report.items() if k!="rows"},"summary":{k:{"state":v["state"],"qualified":v["qualified_scoped"],"volume_reduction":v.get("stats",{}).get("volume_reduction_fraction"),"triangles":v.get("stats",{}).get("independent_triangle_audit",{}).get("triangles"),"render_equivalent":v.get("render_equivalent"),"reason":v.get("reason")} for k,v in rows.items()}},sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--group",choices=list(PINS),required=True);a.add_argument("--archive",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(h.__file__).read_bytes())=="c323f16aa1df8003cc9ed16306cbf0ca80628fed"
    assert importlib.metadata.version("manifold3d")=="3.2.1"
    ctrl=controls();aid,size,digest,names=PINS[a.group];raw=a.archive.read_bytes();assert len(raw)==size and sha(raw)==digest
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert len(z.infolist())<=500 and sum(i.file_size for i in z.infolist())<=64000000 and z.testzip() is None
        assert z.read("source-commit.txt").decode().strip()==HEAD
        rows=[case(z,name,a.out/name) for name in names]
    write(a.out/"report.json",{"group":a.group,"archive_id":aid,"archive_sha256":digest,"kernel_version":"3.2.1","kernel_license":"Apache-2.0; research dependency, no redistributed binary","controls":ctrl,"source_sha256":sha(Path(__file__).read_bytes()),"subjects":[{k:v for k,v in x.items() if k!="rows"} for x in rows]})
if __name__=="__main__":main()
