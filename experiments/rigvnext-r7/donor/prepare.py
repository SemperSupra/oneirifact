"""Exact R239 donor GLB -> R5 Go source, nine key and between-key samples."""
import sys,os,zipfile,io,struct,hashlib,json,math,subprocess
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation,Slerp
P=Path("evidence");P.mkdir(exist_ok=True)
PIN="f40250cbed7a5758aac5ffe9bec9f9a535b282e2b0b10f5b9d75dfad316bd34f"
TIMES=[0,.25,.5,.75,1,1.25,1.5,1.75,2]
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def glb(raw):
    magic,ver,n=struct.unpack_from("<4sII",raw);assert (magic,ver,n)==(b"glTF",2,len(raw));l,tag=struct.unpack_from("<I4s",raw,12);assert tag==b"JSON";d=json.loads(raw[20:20+l]);n,tag=struct.unpack_from("<I4s",raw,20+l);assert tag==b"BIN\0" and 28+l+n==len(raw);return d,raw[28+l:]
def acc(d,b,i):
    a=d["accessors"][i];v=d["bufferViews"][a["bufferView"]];assert "sparse" not in a and "byteStride" not in v and not a.get("normalized")
    dt={5123:"<u2",5125:"<u4",5126:"<f4"}[a["componentType"]];k={"SCALAR":1,"VEC3":3,"VEC4":4,"MAT4":16}[a["type"]]
    return np.frombuffer(b,dtype=dt,count=a["count"]*k,offset=v.get("byteOffset",0)+a.get("byteOffset",0)).copy().reshape(-1,k)
def frame(t,q):return dict(t_m=list(t),q_wxyz=list(q))
def W(q):return Rotation.from_quat(np.asarray(q)[[1,2,3,0]])
def Q(r):return r.as_quat()[[3,0,1,2]].tolist()
def M(f):
    m=np.eye(4);m[:3,:3]=W(f["q_wxyz"]).as_matrix();m[:3,3]=f["t_m"];return m
def extract(z,name,receipt,rig):
    out=P/name;out.mkdir(exist_ok=True)
    rr=next(x for x in receipt["variants"] if x["id"]==name);raw=z.read(name+"-animated.glb");assert sha(raw)==rr["glb_sha256"]
    d,b=glb(raw);s=d["skins"][0];nodes=d["nodes"];jn=s["joints"];assert len(jn)==163 and jn==list(range(163))
    a=d["meshes"][0]["primitives"][0]["attributes"];verts=acc(d,b,a["POSITION"]).astype(float);faces=acc(d,b,d["meshes"][0]["primitives"][0]["indices"]).reshape(-1,3)
    ids=np.concatenate([acc(d,b,a[f"JOINTS_{k}"]) for k in range(3)],axis=1);w=np.concatenate([acc(d,b,a[f"WEIGHTS_{k}"]) for k in range(3)],axis=1).astype(float);assert np.isfinite(w).all() and (w>=0).all() and np.max(np.abs(w.sum(1)-1))<2e-7
    assert ids.max()<163 and np.sum(w>0)==rr["positive_influences"] and int(np.sum(w>0,axis=1).max())==9 and len(verts)==13380
    w/=w.sum(1)[:,None];ib=acc(d,b,s["inverseBindMatrices"]).reshape(-1,4,4).transpose(0,2,1).astype(float)
    names=[nodes[i]["name"] for i in jn];assert len(set(names))==163
    par={c:i for i in jn for c in nodes[i].get("children",[]) if c in jn};assert len(par)==162 and all(i<j for j,i in par.items())
    tracks={}
    for c in d["animations"][0]["channels"]:
        assert c["target"]["path"]=="rotation";i=c["target"]["node"];v=d["animations"][0]["samplers"][c["sampler"]];assert v["interpolation"]=="LINEAR"
        t=acc(d,b,v["input"]).ravel();assert list(t)==[0.,1.,2.];tracks[i]=Slerp(t,Rotation.from_quat(acc(d,b,v["output"])))
    joints=[];rest=[];mapping=[]
    for i in jn:
        n=nodes[i];assert "matrix" not in n and "scale" not in n
        id=f"j{i:03d}";r=Rotation.from_quat(n["rotation"]);f=frame(n["translation"],Q(r));rest.append(f)
        joints.append(dict(id=id,parent=f"j{par[i]:03d}" if i in par else "",kind="spherical" if i in tracks else "fixed",rest=f,axis=[0,0,0],min=0,max=0));mapping.append(dict(id=id,donor_name=names[i],node=i))
    source=dict(schema="oneirifact.rig/v0.2",joints=joints,constraints=[])
    f=out/"bundle.tmp";f.write_text(canon(dict(source=source,pose=dict(source_revision="",coordinates={}))))
    rev=subprocess.check_output([rig,"revision",str(f)],text=True).strip();poses=[];legacy=[];ref=[];maxframe=0.;maxskin=0.;hom=np.column_stack([verts,np.ones(len(verts))])
    for ti,t in enumerate(TIMES):
        coord={};world=[]
        for i in jn:
            r=W(rest[i]["q_wxyz"]);v=tracks[i](t) if i in tracks else r
            if i in tracks:coord[f"j{i:03d}"]=Q(r.inv()*v)
            loc=np.eye(4);loc[:3,:3]=v.as_matrix();loc[:3,3]=rest[i]["t_m"];world.append((world[par[i]] if i in par else np.eye(4))@loc)
        pose=dict(source_revision=rev,coordinates=coord);f.write_text(canon(dict(source=source,pose=pose)));ev=json.loads(subprocess.check_output([rig,"eval",str(f)],text=True));assert ev["accepted"] and ev["source_revision"]==rev
        by={x["id"]:x for x in ev["frames"]};dt=np.array([M(by[f"j{i:03d}"]["delta"]) for i in jn]);err=max(float(np.max(abs(M(by[f"j{i:03d}"]["posed"])-world[i]))) for i in jn);maxframe=max(maxframe,err)
        v=np.einsum("vi,vijk,vk->vj",w,dt[ids],hom)[:,:3];old=np.einsum("vi,vijk,vk->vj",w,(np.array(world)@ib)[ids],hom)[:,:3]
        maxskin=max(maxskin,float(np.max(np.linalg.norm(v-old,axis=1))));ref.append(v);legacy.append(old);poses.append(dict(time=t,frame=1+ti*6,pose=pose,manifest=ev))
    assert maxframe<1e-9 and maxskin<2e-6
    archived=np.load(io.BytesIO(z.read(name+"-cpu-reference.npz")));assert np.array_equal(faces,archived["faces"])
    olderr=float(np.max(np.linalg.norm(np.array(ref)[[0,4,8]]-archived["frames"],axis=2)));assert olderr<2e-6
    f.unlink();doc=dict(donor=name,archive_sha256=PIN,glb_sha256=rr["glb_sha256"],source=source,mapping=mapping,poses=poses,source_revision=rev,scope="donor animation mapping, not native anatomical placement")
    (out/"source.json").write_text(canon(doc));np.savez_compressed(out/"mesh.npz",vertices=verts,faces=faces,ids=ids,weights=w,go_reference=np.array(ref),legacy_reference=np.array(legacy))
    report=dict(donor=name,vertices=len(verts),triangles=len(faces),bones=len(joints),animated=len(tracks),positive_influences=int(np.sum(w>0)),max_influences=int(np.sum(w>0,axis=1).max()),source_revision=rev,glb_sha256=rr["glb_sha256"],frame_error=maxframe,legacy_skin_error_m=maxskin,archived_key_error_m=olderr)
    (out/"prepare-receipt.json").write_text(canon(report));print("PREPARE",canon(report))
def main():
    raw=Path(sys.argv[1]).read_bytes();assert sha(raw)==PIN
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None;receipt=json.loads(z.read("receipt.json"))
        for n in ["LICENSE.md","LICENSE.ASSETS.md"]:(P/n).write_bytes(z.read(n))
        for name in ["male-athletic","female-athletic"]:extract(z,name,receipt,sys.argv[2])
    (P/"scope.txt").write_text("R239 pinned MakeHuman CC0 source-derived diagnostic animation, native-ready Go adapter; original names preserved in mapping. No biological joint placement, full physiology, native Foundry or MPFB production qualification.\n")
if __name__=="__main__":main()
