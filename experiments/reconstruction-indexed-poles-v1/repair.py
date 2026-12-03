#!/usr/bin/env python3
"""Source-first indexed pole correction; historical recipes, new-angle equivalence."""
import argparse, collections, hashlib, io, json, math, sys, time, zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"realistic-search-pareto-v1"))
import search as s
o=s.o
PINS={"museum":(15694384644,2365975,"a78d3802cf22f91c31dc0bfa4061781ce8402f85243681c678d38e1631215b7e",("mammoth","triceratops")),
"character":(15694848075,2173136,"18f6834918e90dab90b50caf57e8e0dc2a695baf234c81a11f78d1f815bd7c87",("r245-male185flat","r245-female155flat"))}
HEAD="9cc0c28066d6926d3147cd454ef5ffeb9198f7a9"
ANGLES=[(13,11),(77,-19),(139,32),(203,-28),(266,18),(331,-12)]
LAT,LON=12,16
def sha(x):return hashlib.sha256(x).hexdigest()
def blob(x):return hashlib.sha1(b"blob "+str(len(x)).encode()+b"\0"+x).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")

def indexed_part(part):
    center=np.asarray(part["center"],float);r=np.asarray(part["radii"],float);R=np.asarray(part["basis"],float);p=float(part["power"])
    if center.shape!=(3,) or r.shape!=(3,) or R.shape!=(3,3) or not np.isfinite(np.r_[center,r,R.ravel(),p]).all() or (r<=0).any() or not np.allclose(R.T@R,np.eye(3),atol=1e-6) or np.linalg.det(R)<.999 or part["kind"]!="superellipsoid" or not 2<=p<=4:raise ValueError("invalid indexed superellipsoid")
    v=[[0.,1.,0.]]
    for row in range(1,LAT):
        t=math.pi*row/LAT
        for col in range(LON):
            a=2*math.pi*col/LON
            u=np.array([math.sin(t)*math.cos(a),math.cos(t),math.sin(t)*math.sin(a)])
            v.append(u/(np.abs(u)**p).sum()**(1/p))
    bottom=len(v);v.append([0.,-1.,0.]);f=[]
    for col in range(LON):
        j=(col+1)%LON
        f.append((0,1+j,1+col))
        for row in range(LAT-2):
            a=1+row*LON+col;b=1+row*LON+j;c=a+LON;d=b+LON
            f.extend(((a,b,c),(b,d,c)))
        a=1+(LAT-2)*LON+col;b=1+(LAT-2)*LON+j
        f.append((a,b,bottom))
    return ((np.asarray(v)*r)@R.T+center).astype("<f4").astype(float),np.asarray(f,np.int64)

def audit(v,f):
    assert v.ndim==2 and f.ndim==2 and v.shape[1]==f.shape[1]==3
    assert np.isfinite(v).all() and f.min()>=0 and f.max()<len(v)
    n=np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]])
    areas=np.linalg.norm(n,axis=1)/2
    edges=collections.Counter();directed=collections.Counter()
    for a,b,c in f.tolist():
        for x,y in ((a,b),(b,c),(c,a)):
            edges[tuple(sorted((x,y)))]+=1;directed[(x,y)]+=1
    used=len(set(f.ravel().tolist()))
    q=v-v.mean(0);volume=float(np.einsum("ij,ij->i",q[f[:,0]],np.cross(q[f[:,1]],q[f[:,2]])).sum()/6)
    return {"vertices":len(v),"triangles":len(f),"degenerate":int((areas<=1e-12).sum()),"boundary_edges":sum(n==1 for n in edges.values()),"nonmanifold_edges":sum(n>2 for n in edges.values()),"orientation_edge_errors":sum(directed[(a,b)]!=directed[(b,a)] for a,b in edges),"euler":used-len(edges)+len(f),"signed_volume":volume,"all_vertices_used":used==len(v)}
def valid(a):
    return not any(a[k] for k in ("degenerate","boundary_edges","nonmanifold_edges","orientation_edge_errors")) and a["euler"]==2 and a["signed_volume"]>0 and a["all_vertices_used"]
def cyclic(t):
    t=tuple(t);return min(t,t[1:]+t[:1],t[2:]+t[:2])
def verify_equivalence(part):
    old,of=s.mesh_part(part);v,f=indexed_part(part)
    assert old.shape==(208,3) and of.shape==(384,3) and v.shape==(178,3) and f.shape==(352,3)
    mapping=np.r_[np.zeros(LON,dtype=int),np.arange(1,1+(LAT-1)*LON),np.full(LON,len(v)-1,dtype=int)]
    assert np.array_equal(old[LON:-LON],v[1:-1])
    error=float(np.max(np.abs(old-v[mapping])))
    mapped=mapping[of]
    surviving=[cyclic(t) for t in mapped.tolist() if len(set(t))==3]
    assert collections.Counter(surviving)==collections.Counter(cyclic(t) for t in f.tolist())
    a=audit(v,f);b=audit(old,of)
    assert error<=1e-7 and b["degenerate"]>=32 and valid(a)
    return old,of,v,f,a,b,error
def combine(vs,fs):
    off=0;out=[]
    for v,f in zip(vs,fs):out.append(f+off);off+=len(v)
    return np.concatenate(vs),np.concatenate(out)
def glb(v,f):
    w=o.rig.Writer()
    pi=w.add(v.astype("<f4").tobytes(),5126,"VEC3",len(v));fi=w.add(f.astype("<u4").tobytes(),5125,"SCALAR",f.size)
    doc={"asset":{"version":"2.0","generator":"Oneirifact indexed pole diagnostic"},"scene":0,"scenes":[{"nodes":[0]}],"nodes":[{"mesh":0}],"meshes":[{"primitives":[{"attributes":{"POSITION":pi},"indices":fi,"mode":4}]}],"_views":w.views,"_accessors":w.accessors}
    return o.rig.serialize_glb(doc,w.binary)
def raster_compare(ov,of,v,f):
    rows=[]
    for az,el in ANGLES:
        a=o.render(ov,of,o.camera(az,el));b=o.render(v,f,o.camera(az,el))
        both=a["mask"]&b["mask"];xor=int(np.count_nonzero(a["mask"]!=b["mask"]))
        d=float(np.max(np.abs(a["depth"][both]-b["depth"][both]))) if both.any() else None
        rows.append({"angle":[az,el],"mask_xor_pixels":xor,"overlap_max_depth_delta":d,"passed":xor<=2 and d is not None and d<=1e-5})
    return rows
def montage(path,ov,of,v,f):
    c=Image.new("RGB",(o.N*2,o.N*len(ANGLES)+28),"white");d=ImageDraw.Draw(c)
    d.text((4,7),"Original",fill="black");d.text((o.N+4,7),"Indexed poles",fill="black")
    for j,(az,el) in enumerate(ANGLES):
        for i,(p,t) in enumerate(((ov,of),(v,f))):
            c.paste(Image.fromarray(o.render(p,t,o.camera(az,el))["rgb"]),(i*o.N,28+j*o.N))
    c.save(path)
def controls():
    p=s.primitive([.05,-.1,.02],[.2,.3,.1],np.eye(3),4.)
    v,f=indexed_part(p);assert valid(audit(v,f))
    assert not valid(audit(v,f[:-1]))
    q=f.copy();q[0]=q[0][::-1];assert not valid(audit(v,q))
    q=f.copy();q[0,1]=q[0,0];assert not valid(audit(v,q))
    q=dict(p);q["radii"]=[.2,0,.1]
    try:indexed_part(q)
    except ValueError:pass
    else:raise AssertionError("zero radius admitted")
    o.control()
    return {"valid_primitive":True,"hole_rejected":True,"reversed_face_rejected":True,"collapsed_face_rejected":True,"zero_radius_rejected":True,"raster_controls":True}
def main():
    p=argparse.ArgumentParser();p.add_argument("--group",choices=list(PINS),required=True);p.add_argument("--archive",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    start=time.monotonic();a.out.mkdir(parents=True,exist_ok=False)
    assert blob(Path(s.__file__).read_bytes())=="d56be266e0064e66df6d4245765ea181046f781c"
    assert blob(Path(o.__file__).read_bytes())=="4d3831a79ab06a5468d948dacefcfb00e4dbdd4a"
    control=controls();aid,size,digest,subjects=PINS[a.group];raw=a.archive.read_bytes()
    assert len(raw)==size and sha(raw)==digest
    results=[];total_parts=0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert len(z.infolist())<=500 and sum(i.file_size for i in z.infolist())<=64_000_000 and z.testzip() is None
        assert z.read("source-commit.txt").decode().strip()==HEAD
        for subject in subjects:
            out=a.out/subject;out.mkdir();prefix=subject+"/"
            frozen_raw=z.read(prefix+"frozen-candidates.json");r=json.loads(z.read(prefix+"report.json"))
            assert sha(frozen_raw)==r["freeze_sha256"];frozen=json.loads(frozen_raw);assert len(frozen)==9
            for tag,rec in sorted(frozen.items()):
                rb=z.read(prefix+tag+"-recipe.json");gb=z.read(prefix+tag+"-candidate.glb")
                assert sha(rb)==rec["recipe_sha256"] and sha(gb)==rec["candidate_sha256"]
                recipe=json.loads(rb);parts=recipe["parts"];assert len(parts)==rec["parts"] and s.glb(parts)==gb
                ov,of,v,f,stats,prior,errs=zip(*(verify_equivalence(part) for part in parts))
                ov,of=combine(ov,of);v,f=combine(v,f)
                b=glb(v,f);doc,binary=o.static.parse_glb(b);vv,ff=o.static.mesh_arrays(doc,binary)
                assert np.array_equal(np.asarray(vv),v) and np.array_equal(np.asarray(ff).reshape(-1,3),f)
                recipe.update({"schema":"oneirifact.public-rdte.indexed-pole-reconstruction/v1","compiler":"single-indexed-poles-v1","historical_recipe_sha256":sha(rb),"historical_candidate_sha256":sha(gb),"unknown_hidden_geometry":True,"not_native_graph":True})
                write(out/(tag+"-recipe.json"),recipe);(out/(tag+"-candidate.glb")).write_bytes(b)
                rebuilt=json.loads((out/(tag+"-recipe.json")).read_text())["parts"]
                pv,pf=zip(*(indexed_part(x) for x in rebuilt));rv,rf=combine(pv,pf);assert glb(rv,rf)==b
                angles=raster_compare(ov,of,v,f)
                if tag=="mixed-32-rewrite":
                    montage(out/"review.png",ov,of,v,f)
                    changed=json.loads(json.dumps(parts));changed[0]["radii"][0]*=1.1
                    ev,ef=zip(*(indexed_part(x) for x in changed));ev,ef=combine(ev,ef)
                    edited=glb(ev,ef);assert edited!=b
                    (out/"edited-example.glb").write_bytes(edited)
                    write(out/"edited-recipe.json",{"schema":recipe["schema"],"parts":changed})
                total_parts+=len(parts)
                results.append({"subject":subject,"tag":tag,"parts":len(parts),"old_triangles":len(of),"new_triangles":len(f),"old_degenerate":sum(x["degenerate"] for x in prior),"new_degenerate":sum(x["degenerate"] for x in stats),"all_components_closed_oriented":all(valid(x) for x in stats),"max_vertex_delta":max(errs),"same_oriented_nondegenerate_triangle_set":True,"recipe_replay":True,"original_sha256":sha(gb),"corrected_sha256":sha(b),"corrected_recipe_sha256":sha((out/(tag+"-recipe.json")).read_bytes()),"raster":angles,"raster_equivalent":all(x["passed"] for x in angles)})
    assert len(results)==18
    report={"scope":"Historical actual-source proxy recipes, new-angle geometric before/after raster using same frozen raster implementation; per-component topology only, not union, anatomy, physical mesh or fresh reconstruction accuracy.","group":a.group,"archive_id":aid,"archive_sha256":digest,"producer_head":HEAD,"controls":control,"candidate_count":len(results),"part_count":total_parts,"old_degenerate":sum(x["old_degenerate"] for x in results),"new_degenerate":sum(x["new_degenerate"] for x in results),"topology_passed":all(x["all_components_closed_oriented"] and x["new_degenerate"]==0 for x in results),"raster_passed":all(x["raster_equivalent"] for x in results),"max_vertex_delta":max(x["max_vertex_delta"] for x in results),"max_mask_xor":max(y["mask_xor_pixels"] for x in results for y in x["raster"]),"max_overlap_depth_delta":max(y["overlap_max_depth_delta"] or 0 for x in results for y in x["raster"]),"results":results,"seconds":time.monotonic()-start,"source_sha256":sha(Path(__file__).read_bytes())}
    write(a.out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="results"},sort_keys=True),flush=True)
    if not report["topology_passed"] or not report["raster_passed"]:raise SystemExit(2)
if __name__=="__main__":main()
