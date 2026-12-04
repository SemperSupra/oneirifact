"""Independent matrix/mesh replay of exact archived donor, Go manifests and Blender results."""
import os,sys,hashlib,json,zipfile,io,struct,math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation,Slerp
P=Path("evidence");sha=lambda b:hashlib.sha256(b).hexdigest()
def mat(f):
    w,x,y,z=f["q_wxyz"];t=f["t_m"]
    assert abs(w*w+x*x+y*y+z*z-1)<1e-9
    return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),t[0]],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),t[1]],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),t[2]],[0,0,0,1]])
def fk(s,p,rest=False):
    out={};pending={j["id"]:j for j in s["joints"]}
    while pending:
        for i,j in list(pending.items()):
            par=j["parent"]
            if par and par not in out:continue
            move=mat(dict(t_m=[0,0,0],q_wxyz=p["coordinates"][i] if j["kind"]=="spherical" and not rest else [1,0,0,0]));out[i]=(out[par] if par else np.eye(4))@mat(j["rest"])@move;del pending[i];break
        else:raise ValueError("cycle")
    return out
def main():
    raw=Path(sys.argv[1]).read_bytes();assert sha(raw)=="f40250cbed7a5758aac5ffe9bec9f9a535b282e2b0b10f5b9d75dfad316bd34f"
    rows=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        prior=json.loads(z.read("receipt.json"))
        for name in ["male-athletic","female-athletic"]:
            out=P/name;d=json.loads((out/"source.json").read_text());rec=json.loads((out/"blender-receipt.json").read_text());assert rec["source_sha"]==os.environ["SOURCE_REVISION"]
            for n,h in rec["files"].items():assert sha((out/n).read_bytes())==h
            glb=z.read(name+"-animated.glb");pr=next(x for x in prior["variants"] if x["id"]==name);assert sha(glb)==d["glb_sha256"]==pr["glb_sha256"]
            l,tag=struct.unpack_from("<I4s",glb,12);g=json.loads(glb[20:20+l]);b=glb[28+l:]
            def acc(i):
                a=g["accessors"][i];v=g["bufferViews"][a["bufferView"]];cols={"SCALAR":1,"VEC3":3,"VEC4":4,"MAT4":16}[a["type"]]
                return np.frombuffer(b,dtype={5123:"<u2",5125:"<u4",5126:"<f4"}[a["componentType"]],count=a["count"]*cols,offset=v.get("byteOffset",0)+a.get("byteOffset",0)).reshape(-1,cols)
            attr=g["meshes"][0]["primitives"][0]["attributes"];v=acc(attr["POSITION"]).astype(float);faces=acc(g["meshes"][0]["primitives"][0]["indices"]).reshape(-1,3)
            ids=np.concatenate([acc(attr[f"JOINTS_{i}"]) for i in range(3)],axis=1);w=np.concatenate([acc(attr[f"WEIGHTS_{i}"]) for i in range(3)],axis=1).astype(float);w/=w.sum(1)[:,None]
            mesh=np.load(out/"mesh.npz");actual=np.load(out/"actual.npz");assert np.array_equal(v,mesh["vertices"]) and np.array_equal(faces,mesh["faces"]) and np.array_equal(ids,mesh["ids"]) and np.array_equal(w,mesh["weights"])
            assert int(np.sum(w>0))==pr["positive_influences"] and int(np.sum(w>0,axis=1).max())==9 and [x["donor_name"] for x in d["mapping"]]==[n["name"] for n in g["nodes"][:163]]
            # Independent glTF rest and slerp, compare to Go manifest and reference.
            tracks={}
            for c in g["animations"][0]["channels"]:
                a=g["animations"][0]["samplers"][c["sampler"]];tracks[c["target"]["node"]]=Slerp(acc(a["input"]).ravel(),Rotation.from_quat(acc(a["output"])))
            par={c:i for i,n in enumerate(g["nodes"][:163]) for c in n.get("children",[])}
            ib=acc(g["skins"][0]["inverseBindMatrices"]).reshape(-1,4,4).transpose(0,2,1)
            hom=np.column_stack([v,np.ones(len(v))]);rest=fk(d["source"],d["poses"][0]["pose"],True);maxref=0.;maxframe=0.
            for k,p in enumerate(d["poses"]):
                assert p["manifest"]["accepted"] and p["pose"]["source_revision"]==d["source_revision"]==p["manifest"]["source_revision"]
                posed=fk(d["source"],p["pose"]);legacy=[]
                for i,n in enumerate(g["nodes"][:163]):
                    m=np.eye(4);m[:3,3]=n["translation"];m[:3,:3]=(tracks[i](p["time"]) if i in tracks else Rotation.from_quat(n["rotation"])).as_matrix();legacy.append((legacy[par[i]] if i in par else np.eye(4))@m)
                fs={x["id"]:x for x in p["manifest"]["frames"]};D=np.array([posed[f"j{i:03d}"]@np.linalg.inv(rest[f"j{i:03d}"]) for i in range(163)])
                for i in range(163):
                    id=f"j{i:03d}";maxframe=max(maxframe,float(np.max(abs(mat(fs[id]["delta"])-D[i]))),float(np.max(abs(posed[id]-legacy[i]))))
                ref=np.einsum("vi,vijk,vk->vj",w,D[ids],hom)[:,:3];old=np.einsum("vi,vijk,vk->vj",w,(np.array(legacy)@ib)[ids],hom)[:,:3];maxref=max(maxref,float(np.max(np.linalg.norm(ref-old,axis=1))))
                assert np.max(np.linalg.norm(ref-mesh["go_reference"][k],axis=1))<1e-9
            assert maxframe<1e-9 and maxref<2e-6
            edges=np.unique(np.sort(np.concatenate([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]),axis=1),axis=0);base=np.linalg.norm(v[edges[:,0]]-v[edges[:,1]],axis=1);good=base>1e-8;checks=0
            for r in rec["rows"]:
                a=actual[r["density"]+"_"+r["method"]];assert a.shape==(9,len(v),3)
                for k,s in enumerate(r["samples"]):
                    e=float(np.max(np.linalg.norm(a[k]-mesh["go_reference"][k],axis=1)));assert abs(e-s["max_delta_from_go_lbs_m"])<1e-9
                    ratio=np.linalg.norm(a[k,edges[:,0]]-a[k,edges[:,1]],axis=1)[good]/base[good];log=np.abs(np.log(np.maximum(ratio,1e-12)));assert abs(float(np.quantile(log,.95))-s["edge_abs_log_p95"])<1e-9
                    if r["method"]=="LBS" and s["key"]:assert e<2e-5
                    checks+=len(v)
            assert np.max(np.linalg.norm(actual["dense_LBS"]-actual["reopen_dense_LBS"],axis=2))<1e-8
            rows.append(dict(donor=name,vertex_samples=checks,frame_error=maxframe,source_reference_error_m=maxref,reopen=True))
    report=dict(donors=rows,vertex_samples=sum(x["vertex_samples"] for x in rows),scope="independent archived GLB identity, scalar matrix/skin and recorded actual Blender vertex/edge checks; sampled only")
    (P/"independent-verification.json").write_text(json.dumps(report,sort_keys=True));print("INDEPENDENT",json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
