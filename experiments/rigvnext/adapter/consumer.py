"""Actual Blender consumer; Go evaluated manifest is authoritative, no native rig solve in Blender."""
import bpy,math,sys,os,struct,hashlib,json
from pathlib import Path
from mathutils import Matrix,Quaternion,Vector
import numpy as np
P=Path(sys.argv[sys.argv.index("--")+1])
def rd(n):return json.loads((P/n).read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def mat(f):
    m=Quaternion(f["q_wxyz"]).to_matrix().to_4x4();m.translation=Vector(f["t_m"]);return m
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
def armature(man):
    assert man["accepted"] and man["status"]=="ACCEPTED_KINEMATIC"
    data=bpy.data.armatures.new("DerivedArmature");ob=bpy.data.objects.new("DerivedArmature",data);bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active=ob;ob.select_set(True);bpy.ops.object.mode_set(mode="EDIT")
    for f in man["frames"]:
        e=data.edit_bones.new(f["id"]);e.head=(0,0,0);e.tail=(0,.06,0)
        if f.get("parent"):e.parent=data.edit_bones[f["parent"]]
        e.use_connect=False;e.matrix=mat(f["rest"]);e.length=.06
    bpy.ops.object.mode_set(mode="OBJECT");bpy.context.view_layer.update()
    for f in man["frames"]:
        ob.pose.bones[f["id"]].matrix=mat(f["posed"]);bpy.context.view_layer.update()
    ob["source_revision"]=man["source_revision"];ob["authority"]="derived Go frame manifest; not canonical edit"
    return ob
def mesh(name,verts,faces,arm,id):
    data=bpy.data.meshes.new(name);data.from_pydata(verts,[],faces);data.update();ob=bpy.data.objects.new(name,data);bpy.context.collection.objects.link(ob)
    g=ob.vertex_groups.new(name=id);g.add(list(range(len(verts))),1.,"REPLACE");mod=ob.modifiers.new("Derived rigid binding","ARMATURE");mod.object=arm;mod.use_vertex_groups=True;mod.use_deform_preserve_volume=False
    ob["joint_id"]=id
    material=bpy.data.materials.new(name+" material");material.diffuse_color=(.76,.66,.48,1) if id!="tibia" else (.27,.55,.72,1);ob.data.materials.append(material)
    return ob
def stl(path,rec):
    raw=path.read_bytes();assert sha(raw)==rec["sha256"];n=struct.unpack_from("<I",raw,80)[0];assert n==rec["triangles"] and len(raw)==84+50*n
    verts=[];faces=[];idx={}
    for i in range(n):
        v=struct.unpack_from("<12fH",raw,84+50*i);f=[]
        for k in [3,6,9]:
            p=tuple(float(x)*.001 for x in v[k:k+3])
            if p not in idx:idx[p]=len(verts);verts.append(p)
            f.append(idx[p])
        faces.append(f)
    return verts,faces
def box(c):
    x,y,z=c;verts=[(x+i*.025,y+j*.025,z+k*.025) for i in [-1,1] for j in [-1,1] for k in [-1,1]]
    faces=[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
    return verts,faces
def check(man):
    arm=bpy.data.objects["DerivedArmature"];assert arm["source_revision"]==man["source_revision"];frames={x["id"]:x for x in man["frames"]};err=0.;count=0;tri=0;boneerr=0.
    for id,f in frames.items():
        p=arm.pose.bones[id];q=mat(f["posed"])
        boneerr=max(boneerr,max(abs(p.matrix[i][j]-q[i][j]) for i in range(4) for j in range(4)))
    dep=bpy.context.evaluated_depsgraph_get()
    for ob in bpy.context.scene.objects:
        if ob.type!="MESH" or "joint_id" not in ob:continue
        f=frames[ob["joint_id"]];D=np.array(mat(f["delta"]),dtype=np.float64);a=np.empty(len(ob.data.vertices)*3,dtype=np.float32);ob.data.vertices.foreach_get("co",a)
        ev=ob.evaluated_get(dep);v=ev.to_mesh();assert len(v.vertices)==len(ob.data.vertices) and len(v.polygons)==len(ob.data.polygons)
        b=np.empty(len(v.vertices)*3,dtype=np.float32);v.vertices.foreach_get("co",b);expected=a.reshape(-1,3).astype(np.float64)@D[:3,:3].T+D[:3,3]
        err=max(err,float(np.max(np.linalg.norm(expected-b.reshape(-1,3),axis=1))));count+=len(v.vertices);v.calc_loop_triangles();tri+=len(v.loop_triangles);ev.to_mesh_clear()
    assert count>0 and err<2e-5 and boneerr<2e-5,(err,boneerr)
    return dict(vertices=count,triangles=tri,max_vertex_error_m=err,max_bone_matrix_error=boneerr)
def render(name):
    scene=bpy.context.scene
    points=[]
    for ob in scene.objects:
        if ob.type=="MESH":
            ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());points.extend([ob.matrix_world@Vector(v) for v in ev.bound_box])
    lo=Vector([min(v[i] for v in points) for i in range(3)]);hi=Vector([max(v[i] for v in points) for i in range(3)]);c=(lo+hi)/2;size=max(hi-lo)
    bpy.ops.object.camera_add(location=c+Vector((size*1.6,-size*2.4,size*1.1)));cam=bpy.context.object;cam.rotation_euler=(c-cam.location).to_track_quat("-Z","Y").to_euler();cam.data.type="ORTHO";cam.data.ortho_scale=size*1.35;scene.camera=cam
    scene.world=bpy.data.worlds.new("Review world");scene.world.color=(.12,.12,.12)
    for pos,power in [(Vector((1,-2,3)),450),(Vector((-2,1,1)),250)]:
        bpy.ops.object.light_add(type="AREA",location=c+pos*size);l=bpy.context.object;l.rotation_euler=(c-l.location).to_track_quat("-Z","Y").to_euler();l.data.energy=power*size*size;l.data.shape="DISK";l.data.size=size
    scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=12;scene.render.resolution_x=720;scene.render.resolution_y=720;scene.render.resolution_percentage=100;scene.render.image_settings.file_format="PNG";scene.render.filepath=str(P/(name+".png"));bpy.ops.render.render(write_still=True)
def product(name,man,records=None):
    reset();arm=armature(man)
    if records:
        for rec in records:
            v,f=stl(P/rec["path"],rec);mesh(rec["id"],v,f,arm,rec["id"])
    else:
        for row in man["frames"]:
            v,f=box(row["rest"]["t_m"]);mesh("body_"+row["id"],v,f,arm,row["id"])
    a=check(man);render(name);path=P/(name+".blend");bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True);bpy.ops.wm.open_mainfile(filepath=str(path));b=check(man)
    assert a["vertices"]==b["vertices"] and a["triangles"]==b["triangles"]
    return dict(name=name,first=a,reopen=b,files={n:sha((P/n).read_bytes()) for n in [name+".png",name+".blend"]})
def main():
    generic=rd("generic-frames.json");ct=rd("ct-frames.json")
    results=[product("generic",generic),product("female-ct-knee",ct,rd("ct-meshes.json"))]
    receipt=dict(source_sha=os.environ["SOURCE_REVISION"],blender=bpy.app.version_string,scope="derived actual Blender armature, rigid mesh and saved scene transport; CT proxy not physiological; no Foundry/MPFB promotion",products=results)
    (P/"blender-receipt.json").write_text(json.dumps(receipt,sort_keys=True));print("BLENDER_RECEIPT",json.dumps(receipt,sort_keys=True))
if __name__=="__main__":main()
