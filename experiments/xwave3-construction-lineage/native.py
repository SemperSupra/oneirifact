"""Independent native consumer of original, already published GLB bytes."""
import bpy
import hashlib
import json
import math
import sys
from pathlib import Path
from mathutils import Vector

args=sys.argv[sys.argv.index("--")+1:]
pack,output=map(Path,args[:2])
source=args[2]
output.mkdir()
catalog=json.loads((pack/"catalog.json").read_bytes())
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
reports={}
for recipe in sorted(catalog["recipes"],key=lambda r:r["id"]):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    case=recipe["id"]
    model=pack/recipe["model"]
    assert digest(model)==catalog["files"][recipe["model"]]["sha256"]
    baseline=json.loads((pack/recipe["source"]).read_bytes())
    expected={p["id"]:p for p in baseline["scene"]["instances"]}
    bpy.ops.import_scene.gltf(filepath=str(model.resolve()))
    meshes=[o for o in bpy.context.scene.objects if o.type=="MESH"]
    actual={}
    for o in meshes:
        identity=o.get("oneirifact_instance_id")
        assert identity in expected and identity not in actual, (case,identity,o.name)
        assert o.get("oneirifact_definition_hash")==expected[identity]["definition_hash"]
        assert o.get("oneirifact_source_scene_sha256")==baseline["source_scene_sha256"]
        actual[identity]=o
    assert set(actual)==set(expected)
    corners=[o.matrix_world @ Vector(v) for o in meshes for v in o.bound_box]
    low=Vector(tuple(min(v[i] for v in corners) for i in range(3)))
    high=Vector(tuple(max(v[i] for v in corners) for i in range(3)))
    span=max(high-low); center=(low+high)/2
    assert all(math.isfinite(v) for v in list(low)+list(high)) and span>0
    triangles=0
    for o in meshes:
        o.data.calc_loop_triangles()
        triangles+=len(o.data.loop_triangles)
    row={"glb_sha256":digest(model),"scene_sha256":baseline["source_scene_sha256"],"instances":sorted(actual),"mesh_objects":len(meshes),"triangles":triangles,"bounds_m":[list(low),list(high)],"status":"NATIVE_IMPORT_PASS"}
    if case=="brick_bridge":
        sc=bpy.context.scene
        bpy.ops.object.camera_add(location=center+Vector((2.0,-3.0,1.8))*span)
        cam=bpy.context.object
        cam.rotation_euler=(center-cam.location).to_track_quat("-Z","Y").to_euler()
        cam.data.type="ORTHO";cam.data.ortho_scale=span*1.55;cam.data.clip_start=max(span/1000,1e-6);cam.data.clip_end=span*30
        sc.camera=cam
        sc.world=bpy.data.worlds.new("Diagnostic world") if sc.world is None else sc.world
        sc.world.use_nodes=True
        sc.world.node_tree.nodes.get("Background").inputs[0].default_value=(0.14,0.18,0.25,1)
        sc.world.node_tree.nodes.get("Background").inputs[1].default_value=0.6
        for loc,power in [((1,-2,3),1400),((-2,1,1.5),700)]:
            bpy.ops.object.light_add(type="AREA",location=center+Vector(loc)*span)
            light=bpy.context.object;light.rotation_euler=(center-light.location).to_track_quat("-Z","Y").to_euler()
            light.data.energy=power*span*span;light.data.shape="DISK";light.data.size=span*1.4
        sc.render.engine="CYCLES";sc.cycles.device="CPU";sc.cycles.samples=16
        sc.render.resolution_x=800;sc.render.resolution_y=600;sc.render.resolution_percentage=100
        sc.render.image_settings.file_format="PNG";sc.render.filepath=str((output/"brick-bridge-consumer.png").resolve())
        bpy.ops.render.render(write_still=True)
        image=output/"brick-bridge-consumer.png";assert image.is_file() and image.stat().st_size>100
        row["diagnostic_png"]={"sha256":digest(image),"bytes":image.stat().st_size,"camera":"independent orthographic; not original view parity"}
    reports[case]=row
receipt={"status":"PASS","source_commit":source,"blender":bpy.app.version_string,"cases":reports,"limits":["native GLB import and diagnostic render, not original renderer reproduction","no physical fit, structural loads, or inverse recipe acceptance"]}
(output/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
print(json.dumps(receipt,indent=2))
