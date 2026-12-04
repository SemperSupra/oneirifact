"""Actual Blender donor motion: exact Go frames, all weights, 2x2 key density/deformation."""
import bpy,sys,os,json,math,hashlib
from pathlib import Path
from mathutils import Quaternion,Vector,Matrix
import numpy as np
P=Path(sys.argv[sys.argv.index("--")+1])
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def M(f):
    a=Quaternion(f["q_wxyz"]).to_matrix().to_4x4();a.translation=Vector(f["t_m"]);return a
def setup(doc,meshdata,keyids):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.edit.keyframe_new_interpolation_type="LINEAR"
    frames=doc["poses"][0]["manifest"]["frames"];data=bpy.data.armatures.new("NativeDerived");arm=bpy.data.objects.new("NativeDerived",data);bpy.context.collection.objects.link(arm);bpy.context.view_layer.objects.active=arm;arm.select_set(True);bpy.ops.object.mode_set(mode="EDIT")
    for f in frames:
        e=data.edit_bones.new(f["id"]);e.head=(0,0,0);e.tail=(0,.025,0)
        if f.get("parent"):e.parent=data.edit_bones[f["parent"]]
        e.use_connect=False;e.matrix=M(f["rest"]);e.length=.025
    bpy.ops.object.mode_set(mode="OBJECT")
    arm["source_revision"]=doc["source_revision"];arm["authority"]="derived donor migration; not editable canonical source"
    for b in arm.pose.bones:b.rotation_mode="QUATERNION"
    previous={}
    for k in keyids:
        p=doc["poses"][k];assert p["manifest"]["accepted"] and p["manifest"]["source_revision"]==doc["source_revision"]==p["pose"]["source_revision"]
        bpy.context.scene.frame_set(p["frame"])
        for f in p["manifest"]["frames"]:
            b=arm.pose.bones[f["id"]];b.matrix=M(f["posed"]);bpy.context.view_layer.update()
            q=b.rotation_quaternion.copy()
            if f["id"] in previous and q.dot(previous[f["id"]])<0:q.negate();b.rotation_quaternion=q
            previous[f["id"]]=q.copy()
            for path in ["location","rotation_quaternion","scale"]:b.keyframe_insert(data_path=path,frame=p["frame"])
    v=meshdata["vertices"];faces=meshdata["faces"];ids=meshdata["ids"];w=meshdata["weights"]
    mesh=bpy.data.meshes.new("DonorSurface");mesh.from_pydata(v.tolist(),[],faces.tolist());mesh.update();ob=bpy.data.objects.new("DonorSurface",mesh);bpy.context.collection.objects.link(ob)
    for i in range(163):
        g=ob.vertex_groups.new(name=f"j{i:03d}")
        vi,wi=np.where((ids==i)&(w>0))
        for j,k in zip(vi,wi):g.add([int(j)],float(w[j,k]),"ADD")
    mod=ob.modifiers.new("Full donor influences","ARMATURE");mod.object=arm;mod.use_vertex_groups=True;mod.use_deform_preserve_volume=False
    for i,vert in enumerate(mesh.vertices):
        expected={f"j{int(j):03d}":float(k) for j,k in zip(ids[i],w[i]) if k>0};actual={ob.vertex_groups[g.group].name:g.weight for g in vert.groups}
        assert set(expected)==set(actual) and max(abs(actual[k]-expected[k]) for k in expected)<1e-6
    assert sum(len(v.groups) for v in mesh.vertices)==int(np.sum(w>0))
    scene=bpy.context.scene;scene.frame_start=1;scene.frame_end=49;scene.render.fps=24
    return arm,ob,mod
def evaluate(doc,data,keyids,density,method):
    arm=bpy.data.objects["NativeDerived"];ob=bpy.data.objects["DonorSurface"];mod=ob.modifiers["Full donor influences"];mod.use_deform_preserve_volume=method=="DQS";out=[];records=[]
    ref=data["go_reference"];faces=data["faces"];edges=np.unique(np.sort(np.concatenate([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]),axis=1),axis=0);v=data["vertices"];base=np.linalg.norm(v[edges[:,0]]-v[edges[:,1]],axis=1);good=base>1e-8
    for i,p in enumerate(doc["poses"]):
        bpy.context.scene.frame_set(p["frame"]);bpy.context.view_layer.update();ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh();assert len(me.vertices)==len(v) and len(me.polygons)==len(faces)
        a=np.empty(3*len(v),dtype=np.float32);me.vertices.foreach_get("co",a);a=a.reshape(-1,3).astype(float);ev.to_mesh_clear();assert np.isfinite(a).all();out.append(a)
        e=float(np.max(np.linalg.norm(a-ref[i],axis=1)));ratio=np.linalg.norm(a[edges[:,0]]-a[edges[:,1]],axis=1)[good]/base[good];log=np.abs(np.log(np.maximum(ratio,1e-12)))
        if method=="LBS" and i in keyids:assert e<2e-5,(density,i,e)
        if i in [0,8]:assert float(np.max(np.linalg.norm(a-v,axis=1)))<2e-5
        records.append(dict(time=p["time"],key=i in keyids,max_delta_from_go_lbs_m=e,edge_abs_log_p95=float(np.quantile(log,.95)),edge_abs_log_max=float(log.max()),edge_ratio_p05=float(np.quantile(ratio,.05)),edge_ratio_p95=float(np.quantile(ratio,.95))))
    return np.array(out),records
def review(name,out,data):
    # Upper body, fixed camera for all three real samples, no textures or clinical claim.
    ob=bpy.data.objects["DonorSurface"];scene=bpy.context.scene;mat=bpy.data.materials.new("Neutral inspection");mat.use_nodes=True;mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=(.51,.64,.73,1);ob.data.materials.append(mat)
    verts=data["vertices"];lo=verts.min(0);hi=verts.max(0);h=hi[1]-lo[1];center=Vector(((lo[0]+hi[0])/2,lo[1]+.76*h,(lo[2]+hi[2])/2))
    bpy.ops.object.camera_add(location=center+Vector((.85,.08,2.5))*h);cam=bpy.context.object;back=(cam.location-center).normalized();right=Vector((0,1,0)).cross(back).normalized();up=back.cross(right);cam.rotation_euler=Matrix((right,up,back)).transposed().to_euler();cam.data.type="ORTHO";cam.data.ortho_scale=h*.88;scene.camera=cam
    scene.world=bpy.data.worlds.new("Review");scene.world.use_nodes=True;scene.world.node_tree.nodes["Background"].inputs[0].default_value=(.15,.17,.22,1);scene.world.node_tree.nodes["Background"].inputs[1].default_value=.5
    for pos,power in [(Vector((1,1,2)),450),(Vector((-1,.7,1)),250)]:
        bpy.ops.object.light_add(type="AREA",location=center+pos*h);l=bpy.context.object;l.rotation_euler=(center-l.location).to_track_quat("-Z","Y").to_euler();l.data.energy=power*h*h;l.data.size=h
    scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=10;scene.render.resolution_x=720;scene.render.resolution_y=480;scene.render.resolution_percentage=100;scene.render.image_settings.file_format="PNG"
    mod=ob.modifiers["Full donor influences"]
    for title,frame,method in [("rest",1,"LBS"),("pose-lbs",25,"LBS"),("pose-dqs",25,"DQS")]:
        mod.use_deform_preserve_volume=method=="DQS";scene.frame_set(frame);scene.render.filepath=str(out/(title+".png"));bpy.ops.render.render(write_still=True)
    mod.use_deform_preserve_volume=False
def main():
    receipt=[]
    for name in ["male-athletic","female-athletic"]:
        out=P/name;doc=json.loads((out/"source.json").read_text());data=np.load(out/"mesh.npz");arrays={};rows=[]
        for density,keyids in [("sparse",[0,4,8]),("dense",[0,2,4,6,8])]:
            setup(doc,data,keyids)
            for method in ["LBS","DQS"]:
                a,r=evaluate(doc,data,keyids,density,method);arrays[density+"_"+method]=a;rows.append(dict(density=density,method=method,samples=r))
            if density=="dense":
                review(name,out,data);bpy.context.scene.frame_set(25);path=out/"derived-motion.blend";bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True);bpy.ops.wm.open_mainfile(filepath=str(path))
                a,r=evaluate(doc,data,keyids,density,"LBS");assert float(np.max(np.linalg.norm(a-arrays["dense_LBS"],axis=2)))<1e-8;arrays["reopen_dense_LBS"]=a
        np.savez_compressed(out/"actual.npz",**arrays)
        for t in rows:
            non=[x for x in t["samples"] if not x["key"]];pose=[x for x in t["samples"] if x["time"] not in [0,2]]
            t["max_between_key_lbs_delta_m"]=max(x["max_delta_from_go_lbs_m"] for x in non);t["median_pose_edge_abs_log_p95"]=float(np.median([x["edge_abs_log_p95"] for x in pose]));t["worst_pose_edge_abs_log_p95"]=max(x["edge_abs_log_p95"] for x in pose)
        report=dict(donor=name,source_sha=os.environ["SOURCE_REVISION"],blender=bpy.app.version_string,scope="actual sampled donor migration and Blender modifier comparison; DQS difference from LBS is not accuracy; no biological or continuous claim",rows=rows,reopened=True,files={n:sha(out/n) for n in ["source.json","mesh.npz","actual.npz","derived-motion.blend","rest.png","pose-lbs.png","pose-dqs.png"]})
        (out/"blender-receipt.json").write_text(canon(report));receipt.append(dict(donor=name,source_sha=report["source_sha"],blender=report["blender"],reopened=True,summary=[{k:v for k,v in x.items() if k!="samples"} for x in rows]))
        print("DONOR",canon(receipt[-1]))
    (P/"receipt.json").write_text(canon(dict(source_sha=os.environ["SOURCE_REVISION"],donors=receipt,scope="two actual donor meshes, derived Go source and sampled Blender comparison")))
if __name__=="__main__":main()
