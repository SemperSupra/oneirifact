"""Actual pinned Blender sampled motion, exact full-weight LBS and saved/reopened evaluation."""
import bpy,sys,os,json,math,hashlib
from pathlib import Path
from mathutils import Matrix,Quaternion,Vector
import numpy as np
P=Path(sys.argv[sys.argv.index("--")+1])
d=json.loads((P/"animation-source.json").read_text());poses=d["poses"]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def M(f):
    a=Quaternion(f["q_wxyz"]).to_matrix().to_4x4();a.translation=Vector(f["t_m"]);return a
def validate(doc):
    ps=doc["poses"];rev=ps[0]["manifest"]["source_revision"];ids={f["id"] for f in ps[0]["manifest"]["frames"]}
    for p in ps:
        assert p["manifest"]["accepted"] and p["manifest"]["status"]=="ACCEPTED_KINEMATIC" and p["manifest"]["source_revision"]==p["source"]["pose"]["source_revision"]==rev
        assert {f["id"] for f in p["manifest"]["frames"]}==ids
    assert len(doc["weights"])==len(doc["vertices"])
    for w in doc["weights"]:assert w and set(w)<=ids and all(math.isfinite(v) and v>0 for v in w.values()) and abs(sum(w.values())-1)<1e-10
validate(d)
import copy
neg=[]
for label in ["held","stale","unknown_weight","weight_sum"]:
    z=copy.deepcopy(d)
    if label=="held":z["poses"][1]["manifest"]["accepted"]=False
    elif label=="stale":z["poses"][1]["source"]["pose"]["source_revision"]="stale"
    elif label=="unknown_weight":z["weights"][0]={"unknown":1.}
    else:z["weights"][0]={"base":.9}
    try:validate(z)
    except AssertionError:neg.append(label)
    else:raise AssertionError(label)
bpy.ops.wm.read_factory_settings(use_empty=True)
data=bpy.data.armatures.new("NativeDerived");arm=bpy.data.objects.new("NativeDerived",data);bpy.context.collection.objects.link(arm);bpy.context.view_layer.objects.active=arm;arm.select_set(True);bpy.ops.object.mode_set(mode="EDIT")
for f in poses[0]["manifest"]["frames"]:
    e=data.edit_bones.new(f["id"]);e.head=(0,0,0);e.tail=(0,.06,0)
    if f.get("parent"):e.parent=data.edit_bones[f["parent"]]
    e.use_connect=False;e.matrix=M(f["rest"]);e.length=.06
bpy.ops.object.mode_set(mode="OBJECT")
mesh=bpy.data.meshes.new("StableBinding");mesh.from_pydata(d["vertices"],[],d["faces"]);mesh.update();ob=bpy.data.objects.new("StableBinding",mesh);bpy.context.collection.objects.link(ob)
for id in data.bones.keys():
    g=ob.vertex_groups.new(name=id)
    for i,w in enumerate(d["weights"]):
        if id in w:g.add([i],w[id],"REPLACE")
mod=ob.modifiers.new("Full weight LBS","ARMATURE");mod.object=arm;mod.use_vertex_groups=True;mod.use_deform_preserve_volume=False
arm["source_revision"]=poses[0]["manifest"]["source_revision"];arm["authority"]="derived sampled keys; not canonical edit"
for b in arm.pose.bones:b.rotation_mode="QUATERNION"
for p in poses:
    bpy.context.scene.frame_set(p["frame"])
    for f in p["manifest"]["frames"]:
        b=arm.pose.bones[f["id"]];b.matrix=M(f["posed"]);bpy.context.view_layer.update()
        for path in ["location","rotation_quaternion","scale"]:b.keyframe_insert(data_path=path,frame=p["frame"])
bpy.context.scene.frame_start=1;bpy.context.scene.frame_end=49
def check():
    a=bpy.data.objects["NativeDerived"];o=bpy.data.objects["StableBinding"];rows=[]
    for p in poses:
        bpy.context.scene.frame_set(p["frame"]);bpy.context.view_layer.update();frames={f["id"]:f for f in p["manifest"]["frames"]};err=0.
        for id,f in frames.items():err=max(err,max(abs(a.pose.bones[id].matrix[i][j]-M(f["posed"])[i][j]) for i in range(4) for j in range(4)))
        ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh();assert len(me.vertices)==len(d["vertices"]) and len(me.polygons)==len(d["faces"])
        actual=[list(v.co) for v in me.vertices];expected=[]
        for v,w in zip(d["vertices"],d["weights"]):
            s=Vector((0,0,0))
            for id,weight in w.items():s+=(M(frames[id]["delta"])@Vector(v))*weight
            expected.append(list(s))
        e=max(math.dist(a,b) for a,b in zip(actual,expected));assert e<2e-5 and err<2e-5
        # exact vertex group census, all authored positive weights retained (float32).
        for i,v in enumerate(o.data.vertices):
            g={o.vertex_groups[x.group].name:x.weight for x in v.groups};assert set(g)==set(d["weights"][i]) and max(abs(g[k]-d["weights"][i][k]) for k in g)<1e-6
        ev.to_mesh_clear();rows.append(dict(frame=p["frame"],matrix_error=err,vertex_error_m=e,actual=actual))
    return rows
first=check()
# Same camera for rest and posed frames; render actual evaluated geometry.
scene=bpy.context.scene
for name,color in [("Rig pieces",(.22,.55,.72,1)),("Weighted strip",(.85,.45,.2,1))]:
    ma=bpy.data.materials.new(name);ma.diffuse_color=color;ma.use_nodes=True;ma.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=color;ob.data.materials.append(ma)
for f in ob.data.polygons:f.material_index=0 if f.index<20 else 1
allv=np.array([v for p in first for v in p["actual"]]);lo=allv.min(0);hi=allv.max(0);center=Vector((lo+hi)/2);size=float(max(hi-lo))
bpy.ops.object.camera_add(location=center+Vector((1.6,-2.4,1.4))*size);cam=bpy.context.object;cam.rotation_euler=(center-cam.location).to_track_quat("-Z","Y").to_euler();cam.data.type="ORTHO";cam.data.ortho_scale=size*1.55;scene.camera=cam
scene.world=bpy.data.worlds.new("Review");scene.world.use_nodes=True;scene.world.node_tree.nodes["Background"].inputs[0].default_value=(.17,.19,.24,1);scene.world.node_tree.nodes["Background"].inputs[1].default_value=.5
for pos,power in [(Vector((1,-2,3)),450),(Vector((-2,1,2)),250)]:
    bpy.ops.object.light_add(type="AREA",location=center+pos*size);l=bpy.context.object;l.rotation_euler=(center-l.location).to_track_quat("-Z","Y").to_euler();l.data.energy=power*size*size;l.data.size=size
scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=12;scene.render.resolution_x=720;scene.render.resolution_y=720;scene.render.resolution_percentage=100;scene.render.image_settings.file_format="PNG"
for f,name in [(1,"rest"),(13,"pose-a"),(37,"pose-b")]:
    scene.frame_set(f);scene.render.filepath=str(P/(name+".png"));bpy.ops.render.render(write_still=True)
scene.frame_set(13);path=P/"sampled-motion.blend";bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True);bpy.ops.wm.open_mainfile(filepath=str(path));reopen=check()
assert max(math.dist(a,b) for r,s in zip(first,reopen) for a,b in zip(r["actual"],s["actual"]))<1e-8
receipt=dict(source_sha=os.environ["SOURCE_REVISION"],blender=bpy.app.version_string,scope="actual sampled Go-derived LBS animation keys; no continuous interpolation or anatomical/MPFB/Foundry claim",vertices=len(d["vertices"]),triangles=len(d["faces"]),max_influences=max(map(len,d["weights"])),weighted_vertices=sum(len(w)>1 for w in d["weights"]),sampled_frames=len(poses),negative_rejected=neg,first=first,reopen=reopen,files={n:sha(P/n) for n in ["animation-source.json","rest.png","pose-a.png","pose-b.png","sampled-motion.blend"]})
(P/"receipt.json").write_text(json.dumps(receipt,sort_keys=True));print("BLENDER_RECEIPT",json.dumps({k:v for k,v in receipt.items() if k not in ["first","reopen"]},sort_keys=True));print("BLENDER_MAX",max(x["vertex_error_m"] for x in first+reopen),max(x["matrix_error"] for x in first+reopen))
