#!/usr/bin/env python3
"""Independent GLB/BVH ray verifier for exact prior procedural candidates."""
import argparse,collections,hashlib,io,json,math,struct,sys,time,zipfile
from pathlib import Path
import numpy as np
from numba import njit
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-fresh-realistic-hybrid-v1"))
import hybrid as h
p=h.p;o=h.o
PINS={"museum":(15701133304,1199151,"e1dc93958b4794a8484ee3396d28f24f674477d2130151056a4b82bc9b6e092d",("mammoth","triceratops")),"character":(15700993548,1159873,"b733cf7b6f48ab3ca45dbfe2e811e0e7bf07996d3e0811aa5544bbea012ca431",("r245-male185flat","r245-female155flat"))}
HEAD="5d9ff3d1d5d145754180338531630cd11ef22dc1"
NEW=[(18,-36),(271,29)]
N=160;PIX=72.;DIST=2.5
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,x):path.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def parse_glb(b):
    magic,version,length=struct.unpack_from("<4sII",b)
    assert magic==b"glTF" and version==2 and length==len(b)
    pos=12;chunks={}
    while pos<len(b):
        length,kind=struct.unpack_from("<I4s",b,pos);pos+=8
        assert length%4==0 and kind not in chunks and pos+length<=len(b)
        chunks[kind]=b[pos:pos+length];pos+=length
    assert pos==len(b) and set(chunks)=={b"JSON",b"BIN\x00"}
    d=json.loads(chunks[b"JSON"]);bin=chunks[b"BIN\x00"]
    assert len(d["meshes"])==1 and len(d["meshes"][0]["primitives"])==1 and len(d["buffers"])==1
    assert "uri" not in d["buffers"][0] and d["buffers"][0]["byteLength"]<=len(bin)
    q=d["meshes"][0]["primitives"][0];assert q.get("mode",4)==4
    def read(i,ctype,typ,dtype,n):
        a=d["accessors"][i];v=d["bufferViews"][a["bufferView"]]
        assert a["componentType"]==ctype and a["type"]==typ and v["buffer"]==0 and "sparse" not in a
        dt=np.dtype(dtype);assert v.get("byteStride",n*dt.itemsize)==n*dt.itemsize
        off=v.get("byteOffset",0)+a.get("byteOffset",0);size=a["count"]*n*dt.itemsize
        assert off>=v.get("byteOffset",0) and off+size<=v.get("byteOffset",0)+v["byteLength"] and off+size<=d["buffers"][0]["byteLength"]
        return np.frombuffer(bin,dtype=dt,count=a["count"]*n,offset=off).reshape(-1,n).copy()
    v=read(q["attributes"]["POSITION"],5126,"VEC3","<f4",3).astype(float);f=read(q["indices"],5125,"SCALAR","<u4",1).reshape(-1,3).astype(np.int64)
    assert 0<len(v)<=100000 and 0<len(f)<=200000 and np.isfinite(v).all() and f.min()>=0 and f.max()<len(v)
    return v,f
def camera(az,el):
    a=math.radians(az);e=math.radians(el);sa,ca=math.sin(a),math.cos(a);se,ce=math.sin(e),math.cos(e)
    return np.array([[ca,0.,-sa],[-sa*se,ce,-ca*se],[sa*ce,se,ca*ce]])
def bvh(tri):
    lo=tri.min(axis=1);hi=tri.max(axis=1);center=(lo+hi)/2
    lows=[];highs=[];nodes=[];order=[]
    def visit(ids):
        i=len(nodes);lows.append(lo[ids].min(axis=0));highs.append(hi[ids].max(axis=0));nodes.append([-1,-1,-1,-1])
        if len(ids)<=8:
            nodes[i]=[-1,-1,len(order),len(ids)];order.extend(ids.tolist());return i
        axis=int(np.argmax(np.ptp(center[ids],axis=0)));j=ids[np.argsort(center[ids,axis],kind="stable")];k=len(j)//2
        a=visit(j[:k]);b=visit(j[k:]);nodes[i]=[a,b,-1,-1];return i
    assert visit(np.arange(len(tri)))==0
    return np.asarray(lows),np.asarray(highs),np.asarray(nodes,np.int64),np.asarray(order,np.int64)
@njit
def shoot(tri,lo,hi,nodes,order,n,pix,dist):
    result=np.full((n,n),np.inf,np.float64);stack=np.empty(128,np.int64)
    for iy in range(n):
        y=(n/2-iy-.5)/pix
        for ix in range(n):
            x=(ix+.5-n/2)/pix;best=np.inf
            stack[0]=0;top=1
            while top>0:
                top-=1;i=stack[top]
                if x<lo[i,0]-1e-10 or x>hi[i,0]+1e-10 or y<lo[i,1]-1e-10 or y>hi[i,1]+1e-10:continue
                if dist-hi[i,2]>best or dist-lo[i,2]<0:continue
                if nodes[i,0]>=0:
                    assert top+2<=len(stack)
                    stack[top]=nodes[i,0];stack[top+1]=nodes[i,1];top+=2;continue
                for k in range(nodes[i,2],nodes[i,2]+nodes[i,3]):
                    t=tri[order[k]];a=t[0];b=t[1];c=t[2]
                    e1=b-a;e2=c-a
                    # Moller-Trumbore 3-D ray intersection, not projected edge rasterization.
                    hx=e2[1];hy=-e2[0];det=e1[0]*hx+e1[1]*hy
                    if abs(det)<1e-13:continue
                    sx=x-a[0];sy=y-a[1];sz=dist-a[2]
                    u=(sx*hx+sy*hy)/det
                    if u < -1e-10 or u > 1+1e-10:continue
                    qx=sy*e1[2]-sz*e1[1];qy=sz*e1[0]-sx*e1[2];qz=sx*e1[1]-sy*e1[0]
                    w=-qz/det
                    if w < -1e-10 or u+w > 1+1e-10:continue
                    depth=(e2[0]*qx+e2[1]*qy+e2[2]*qz)/det
                    if depth>0 and depth<best:best=depth
            result[iy,ix]=best
    return result
def ray(v,f,cam):
    tri=(v@cam.T)[f];lo,hi,nodes,order=bvh(tri);d=shoot(tri,lo,hi,nodes,order,N,PIX,DIST);m=np.isfinite(d)
    return {"mask":m,"depth":np.where(m,d,0)}
def compare(a,b):
    both=a["mask"]&b["mask"];union=a["mask"]|b["mask"];err=np.abs(a["depth"][both]-b["depth"][both])
    return {"iou":float(both.sum()/max(1,union.sum())),"xor_pixels":int(np.count_nonzero(a["mask"]!=b["mask"])),"overlap_pixels":int(both.sum()),"depth_max":float(err.max()) if len(err) else None,"depth_mae":float(err.mean()) if len(err) else None}
def independent_controls():
    v=np.array([[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]],float);f=np.array([[0,1,2],[0,2,3]],np.int64);c=camera(0,0)
    a=ray(v,f,c);assert a["mask"].sum()==72*72 and np.max(np.abs(a["depth"][a["mask"]]-DIST))<1e-12
    b=ray(np.concatenate([v,v+[0,0,.2]]),np.concatenate([f,f+4]),c)
    assert np.array_equal(a["mask"],b["mask"]) and np.max(np.abs(b["depth"][b["mask"]]-(DIST-.2)))<1e-12
    assert compare(b,ray(np.concatenate([v,v+[0,0,.2]]),np.concatenate([f,f+4])[:,::-1],c))["xor_pixels"]==0
    # Analytic tilted plane z=.25*x-.10*y, ray depth exactly known at pixel centers.
    w=v.copy();w[:,2]=.25*w[:,0]-.10*w[:,1];d=ray(w,f,c);yy,xx=np.nonzero(d["mask"]);x=(xx+.5-N/2)/PIX;y=(N/2-yy-.5)/PIX
    assert np.max(np.abs(d["depth"][yy,xx]-(DIST-.25*x+.10*y)))<1e-12
    assert np.isfinite(camera(37,-29)).all() and np.allclose(camera(37,-29)@camera(37,-29).T,np.eye(3),atol=1e-12)
    return {"analytic_square":True,"near_occluder":True,"two_sided_winding":True,"analytic_tilted_plane":True,"orthonormal_camera":True}
def topology(v,f):
    edges=collections.Counter(tuple(sorted((i,j))) for a,b,c in f.tolist() for i,j in ((a,b),(b,c),(c,a)))
    directed=collections.Counter((i,j) for a,b,c in f.tolist() for i,j in ((a,b),(b,c),(c,a)))
    area=np.linalg.norm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]),axis=1)/2
    return {"vertices":len(v),"triangles":len(f),"degenerate":int((area<=1e-12).sum()),"boundary":sum(n==1 for n in edges.values()),"nonmanifold":sum(n>2 for n in edges.values()),"orientation_errors":sum(directed[(a,b)]!=directed[(b,a)] for a,b in edges)}
def winding(point,v,f):
    # Solid-angle winding about a tested interior point. Not a complete pair intersection test.
    tri=v[f]-point;a,b,c=tri[:,0],tri[:,1],tri[:,2]
    na=np.linalg.norm(a,axis=1);nb=np.linalg.norm(b,axis=1);nc=np.linalg.norm(c,axis=1)
    if min(na.min(),nb.min(),nc.min())<1e-9:return None
    det=np.einsum("ij,ij->i",a,np.cross(b,c));den=na*nb*nc+np.einsum("ij,ij->i",a,b)*nc+np.einsum("ij,ij->i",b,c)*na+np.einsum("ij,ij->i",c,a)*nb
    if np.any((np.abs(det)<1e-12)&(np.abs(den)<1e-12)):return None
    return float(np.sum(2*np.arctan2(det,den))/(4*np.pi))
def overlaps(parts,v,f):
    # Decode components by verified recipe dimensions; ensure exact compiled GLB geometry.
    blocks=[];off=0;foff=0
    for part in parts:
        q,g=h.mesh(part);n=len(q);m=len(g)
        assert np.array_equal(v[off:off+n],q) and np.array_equal(f[foff:foff+m],g+off)
        center=np.asarray(part["center"]) if part["kind"]!="loft" else np.asarray([part["stations"][1][1],part["stations"][1][0],part["stations"][1][2]])@np.asarray(part["basis"]).T+np.asarray(part["origin"])
        w=winding(center,q,g);assert w is not None and abs(abs(w)-1)<1e-6
        blocks.append((q,g,center,q.min(0),q.max(0)));off+=n;foff+=m
    assert off==len(v) and foff==len(f)
    broad=[];witness=[];unknown=0
    for i,(a,fa,ca,la,ha) in enumerate(blocks):
        for j in range(i+1,len(blocks)):
            b,fb,cb,lb,hb=blocks[j]
            if np.all(np.minimum(ha,hb)-np.maximum(la,lb)>1e-8):
                broad.append([i,j]);hits=[]
                for pt,vs,fs,k,low,high in ((ca,b,fb,i,lb,hb),(cb,a,fa,j,la,ha)):
                    if np.all(pt>low+1e-8) and np.all(pt<high-1e-8):
                        w=winding(pt,vs,fs)
                        if w is None:unknown+=1
                        elif abs(abs(w)-1)<1e-6:hits.append(k)
                if hits:witness.append({"pair":[i,j],"center_of":hits})
    return {"components":len(blocks),"aabb_positive_pairs":len(broad),"sampled_center_inside_both_pairs":len(witness),"boundary_ambiguous_tests":unknown,"witnesses":witness,"scope":"positive sampled strict center containment witnesses only; absence is not proof of no intersection; closed components are not a Boolean union"}
def read_ref(z,subject,kind,i):
    root=subject+"/"+kind+"-"+str(i);m=np.asarray(Image.open(io.BytesIO(z.read(root+"-mask.png"))).convert("L"))>127
    d=np.load(io.BytesIO(z.read(root+"-depth.npy")),allow_pickle=False);assert m.shape==d.shape==(N,N) and np.isfinite(d).all()
    return {"mask":m,"depth":d}
def panel(path,images):
    im=Image.new("RGB",(N*3,N*len(images)+25),"white");draw=ImageDraw.Draw(im)
    for i,label in enumerate(("Producer mask","Ray mask","Disagreement")):draw.text((i*N+3,7),label,fill="black")
    for j,(a,b) in enumerate(images):
        for i,m in enumerate((a,b,a!=b)):
            pix=np.full((N,N,3),245,np.uint8);pix[m]=[196,38,38] if i==2 else [83,117,146]
            im.paste(Image.fromarray(pix),(i*N,25+j*N))
    im.save(path)
def case(z,subject,out):
    out.mkdir();prior=json.loads(z.read(subject+"/report.json"));freeze=z.read(subject+"/frozen-candidates.json");assert sha(freeze)==prior["freeze_sha256"]
    frozen=json.loads(freeze);assert frozen["observed_cameras"]==[list(x) for x in h.OBS] and frozen["held_cameras"]==[list(x) for x in h.HELD]
    rows={};panels=[]
    for tag,rec in sorted(frozen["rows"].items()):
        gb=z.read(subject+"/"+tag+"-candidate.glb");rb=z.read(subject+"/"+tag+"-recipe.json");assert sha(gb)==rec["glb_sha256"] and sha(rb)==rec["recipe_sha256"]
        v,f=parse_glb(gb);top=topology(v,f);assert not any(top[k] for k in ("degenerate","boundary","nonmanifold","orientation_errors"))
        ov=overlaps(json.loads(rb)["parts"],v,f);views=[]
        for kind,angles in (("observed",h.OBS),("held",h.HELD),("new",NEW)):
            for i,(az,el) in enumerate(angles):
                cam=camera(az,el);assert np.allclose(cam,o.camera(az,el),atol=1e-12)
                r=ray(v,f,cam);a=o.render(v,f,cam);cmp=compare(a,r)
                row={"kind":kind,"angle":[az,el],"index":i,"renderer":cmp,"within_declared_tolerance":cmp["xor_pixels"]<=2 and cmp["depth_max"] is not None and cmp["depth_max"]<=2e-5}
                if kind!="new":
                    ref=read_ref(z,subject,kind,i);old=compare(ref,a);new=compare(ref,r);producer=prior["scores"][tag][kind]["views"][i]
                    assert abs(old["iou"]-producer["silhouette_iou"])<1e-9
                    row.update({"source_producer":old,"source_ray":new,"source_iou_delta":new["iou"]-old["iou"]})
                views.append(row)
                if tag=="hybrid-512" and kind in ("held","new"):panels.append((a["mask"],r["mask"]))
        rows[tag]={"topology":top,"overlap":ov,"views":views,"renderer_tolerance_pass":all(x["within_declared_tolerance"] for x in views),"max_xor":max(x["renderer"]["xor_pixels"] for x in views),"max_depth_delta":max((x["renderer"]["depth_max"] or 0) for x in views),"max_abs_source_iou_delta":max(abs(x.get("source_iou_delta",0)) for x in views)}
    panel(out/"independent-ray-review.png",panels)
    report={"subject":subject,"candidate_count":len(rows),"view_count":sum(len(r["views"]) for r in rows.values()),"strict_tolerance_pass":sum(r["renderer_tolerance_pass"] for r in rows.values()),"max_xor":max(r["max_xor"] for r in rows.values()),"max_depth_delta":max(r["max_depth_delta"] for r in rows.values()),"max_abs_source_iou_delta":max(r["max_abs_source_iou_delta"] for r in rows.values()),"candidates_with_overlap_witness":sum(r["overlap"]["sampled_center_inside_both_pairs"]>0 for r in rows.values()),"overlap_witness_pairs":sum(r["overlap"]["sampled_center_inside_both_pairs"] for r in rows.values()),"triangles":sum(r["topology"]["triangles"] for r in rows.values()),"rows":rows}
    write(out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="rows"},sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--group",choices=list(PINS),required=True);a.add_argument("--archive",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(h.__file__).read_bytes())=="c323f16aa1df8003cc9ed16306cbf0ca80628fed"
    assert o.N==N and o.PIX==PIX and o.DIST==DIST
    ctrl=independent_controls();aid,size,digest,names=PINS[a.group];raw=a.archive.read_bytes();assert len(raw)==size and sha(raw)==digest
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert len(z.infolist())<=500 and sum(i.file_size for i in z.infolist())<=64_000_000 and z.testzip() is None
        assert z.read("source-commit.txt").decode().strip()==HEAD
        rows=[case(z,name,a.out/name) for name in names]
    write(a.out/"report.json",{"scope":"Independent BVH 3-D ray-triangle verification on exact GLB and known cameras; reference source masks/depth still from original producer, not independent source capture; sampled center overlap only","group":a.group,"archive_id":aid,"archive_sha256":digest,"controls":ctrl,"source_sha256":sha(Path(__file__).read_bytes()),"subjects":[{k:v for k,v in x.items() if k!="rows"} for x in rows]})
if __name__=="__main__":main()
