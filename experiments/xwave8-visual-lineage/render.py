"""Render actual admitted GLBs, with source-instance masks and reopenable derived scenes."""
import bpy
import colorsys
import hashlib
import json
import math
import struct
import sys
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

pack,out=map(Path,sys.argv[sys.argv.index("--")+1:][:2])
head=sys.argv[sys.argv.index("--")+3]
out.mkdir(exist_ok=False)
catalog=json.loads((pack/"catalog.json").read_bytes())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def pin(p): return {"sha256":sha(p),"bytes":p.stat().st_size}
def inventory():
    result={}
    for o in bpy.context.scene.objects:
        if o.type!="MESH": continue
        key=o.get("oneirifact_instance_id")
        assert isinstance(key,str) and key not in result
        o.data.calc_loop_triangles()
        h=hashlib.sha256()
        for v in o.data.vertices: h.update(struct.pack("<3f",*v.co))
        for t in o.data.loop_triangles: h.update(struct.pack("<3I",*t.vertices))
        for row in o.matrix_world: h.update(struct.pack("<4f",*row))
        result[key]={"definition":o.get("oneirifact_definition_hash"),"scene":o.get("oneirifact_source_scene_sha256"),"vertices":len(o.data.vertices),"triangles":len(o.data.loop_triangles),"geometry_sha256":h.hexdigest()}
    return result
def linear(c): return c/12.92 if c<=0.04045 else ((c+0.055)/1.055)**2.4
def render(path):
    sc=bpy.context.scene
    sc.render.filepath=str(path.resolve())
    bpy.ops.render.render(write_still=True)
    assert path.is_file() and path.stat().st_size>500
def configure(center,span,corners):
    sc=bpy.context.scene
    bpy.ops.object.camera_add(location=center+Vector((2,-3,1.8))*span)
    cam=bpy.context.object;cam.rotation_euler=(center-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.type="ORTHO";cam.data.ortho_scale=span*1.55;cam.data.clip_start=max(span/1000,1e-6);cam.data.clip_end=span*30
    sc.camera=cam
    sc.world=bpy.data.worlds.new("Review world") if sc.world is None else sc.world
    sc.world.use_nodes=True; bg=sc.world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value=(0.23,0.25,0.3,1);bg.inputs[1].default_value=0.45
    for loc,power in [((1,-2,3),650),((-2,1,1.5),350)]:
        bpy.ops.object.light_add(type="AREA",location=center+Vector(loc)*span)
        light=bpy.context.object;light.rotation_euler=(center-light.location).to_track_quat("-Z","Y").to_euler()
        light.data.energy=power*span*span;light.data.shape="DISK";light.data.size=span*1.4
    sc.render.engine="CYCLES";sc.cycles.device="CPU";sc.cycles.samples=12
    sc.render.resolution_x=640;sc.render.resolution_y=480;sc.render.resolution_percentage=100
    sc.render.film_transparent=True;sc.render.image_settings.file_format="PNG";sc.render.image_settings.color_mode="RGBA";sc.render.image_settings.color_depth="8"
    sc.render.threads_mode="FIXED";sc.render.threads=2
    # Center the actual conservative projected mesh bounds and fit the landscape aspect.
    q=cam.rotation_euler.to_quaternion()
    local=[q.inverted() @ (v-cam.location) for v in corners]
    xmin,xmax=min(v.x for v in local),max(v.x for v in local)
    ymin,ymax=min(v.y for v in local),max(v.y for v in local)
    cam.location+=q @ Vector(((xmin+xmax)/2,(ymin+ymax)/2,0))
    cam.data.ortho_scale=max(xmax-xmin,(ymax-ymin)*640/480)*1.23
    bpy.context.view_layer.update()
    uv=[world_to_camera_view(sc,cam,v) for v in corners]
    assert all(.075<=v.x<=.925 and .075<=v.y<=.925 and v.z>0 for v in uv), "projected camera margin"
    sc.view_settings.view_transform="AgX";sc.view_settings.exposure=-0.25;sc.view_settings.gamma=1
    return sc
cases={}
for recipe in sorted(catalog["recipes"],key=lambda r:r["id"]):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    case=recipe["id"]; model=pack/recipe["model"]; baseline=pack/recipe["source"]
    assert sha(model)==catalog["files"][recipe["model"]]["sha256"] and sha(baseline)==catalog["files"][recipe["source"]]["sha256"]
    doc=json.loads(baseline.read_bytes())
    expected={p["id"]:p for p in doc["scene"]["instances"]}
    assert len(expected)==len(doc["scene"]["instances"])
    bpy.ops.import_scene.gltf(filepath=str(model.resolve()))
    bpy.context.view_layer.update()
    orig=inventory()
    assert set(orig)==set(expected) and all(v["definition"]==expected[k]["definition_hash"] and v["scene"]==doc["source_scene_sha256"] for k,v in orig.items())
    meshes=[o for o in bpy.context.scene.objects if o.type=="MESH"]
    corners=[o.matrix_world @ Vector(v) for o in meshes for v in o.bound_box]
    low=Vector(tuple(min(v[i] for v in corners) for i in range(3))); high=Vector(tuple(max(v[i] for v in corners) for i in range(3)))
    span=max(high-low); assert span>0 and all(math.isfinite(v) for v in list(low)+list(high))
    sc=configure((low+high)/2,span,corners)
    beauty=out/(case+"-beauty.png"); mask=out/(case+"-instances.png"); blend=out/(case+".blend")
    render(beauty)
    sc.render.filepath="//"+beauty.name
    bpy.ops.wm.save_as_mainfile(filepath=str(blend.resolve()))
    assert blend.is_file() and blend.stat().st_size>10000
    palette={}
    # One emission material per semantic source instance, never modifying the admitted GLB.
    for i,o in enumerate(sorted(meshes,key=lambda o:o["oneirifact_instance_id"])):
        key=o["oneirifact_instance_id"]; rgb=tuple(round(v*255) for v in colorsys.hsv_to_rgb((i*0.61803398875)%1,.78,.92))
        palette[key]=list(rgb)
        o.data=o.data.copy()
        mat=bpy.data.materials.new("Source ID "+key);mat.use_nodes=True
        nodes=mat.node_tree.nodes;nodes.clear();em=nodes.new("ShaderNodeEmission");dest=nodes.new("ShaderNodeOutputMaterial")
        em.inputs["Color"].default_value=tuple(linear(x/255) for x in rgb)+(1,);em.inputs["Strength"].default_value=1
        mat.node_tree.links.new(em.outputs[0],dest.inputs["Surface"]);o.data.materials.clear();o.data.materials.append(mat)
        for p in o.data.polygons:p.material_index=0
    assert inventory()==orig
    sc.view_settings.view_transform="Standard";sc.view_settings.exposure=0;sc.view_settings.gamma=1
    sc.cycles.samples=8;sc.cycles.use_denoising=False
    render(mask)
    bpy.ops.wm.open_mainfile(filepath=str(blend.resolve()),load_ui=False)
    bpy.context.view_layer.update()
    assert inventory()==orig
    cases[case]={"source_model":recipe["model"],"source_glb_sha256":sha(model),"source_scene_sha256":doc["source_scene_sha256"],"source_instances":orig,"palette_srgb":palette,"bounds_m":[list(low),list(high)],"beauty":pin(beauty),"instance_mask":pin(mask),"blend":pin(blend),"native_reopen":"PASS"}
    print("NATIVE_REVIEW_PASS",case,len(orig),sum(v["triangles"] for v in orig.values()),flush=True)
receipt={"schema":"oneirifact.visual-lineage/v1","status":"PASS_NATIVE_RENDER_AND_REOPEN","source_commit":head,"blender":bpy.app.version_string,"cases":cases,"scope":"Actual public release GLBs; derived Blender views. Not canonical parametric source, structural or physical validation."}
(out/"native-receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
