# Original fixed software regression scene. No user-provided code or assets.
import bpy, math, os, json, hashlib, pathlib
from mathutils import Vector
out=pathlib.Path(os.environ["TD07_OUT"])
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
def mat(name,color,metal=0.0,rough=0.4):
    m=bpy.data.materials.new(name); m.use_nodes=True
    n=m.node_tree.nodes.get("Principled BSDF")
    n.inputs["Base Color"].default_value=(*color,1)
    n.inputs["Metallic"].default_value=metal
    n.inputs["Roughness"].default_value=rough
    return m
bpy.ops.mesh.primitive_plane_add(size=200)
bpy.context.object.data.materials.append(mat("Ground",(0.18,0.2,0.24)))
bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=0.8,location=(-0.85,0,0.8))
bpy.context.object.data.materials.append(mat("Copper",(0.72,0.28,0.12),0.8,0.25))
bpy.ops.mesh.primitive_cube_add(size=1.2,location=(0.9,0,0.6))
bpy.context.object.rotation_euler.z=0.3
bpy.context.object.data.materials.append(mat("Blue",(0.12,0.36,0.7)))
def aim(obj,target): obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
bpy.ops.object.camera_add(location=(4,-7,4.0))
cam=bpy.context.object; aim(cam,(0,0,0.65))
s=bpy.context.scene; s.camera=cam
bpy.ops.object.light_add(type="AREA",location=(0,-3,5))
light=bpy.context.object; light.data.energy=900; light.data.shape="DISK"; light.data.size=4; aim(light,(0,0,0))
s.render.engine="CYCLES"; s.cycles.device="CPU"; s.cycles.samples=8; s.cycles.seed=42; s.cycles.use_denoising=False
s.render.threads_mode="FIXED"; s.render.threads=2
s.render.resolution_x=320; s.render.resolution_y=180; s.render.resolution_percentage=100
s.render.image_settings.file_format="PNG"; s.render.filepath=str(out/"render.png")
bpy.ops.render.render(write_still=True)
image=bpy.data.images.load(str(out/"render.png"),check_existing=False)
pixels=list(image.pixels); luma=[sum(pixels[i:i+3])/3 for i in range(0,len(pixels),4)]
if tuple(image.size)!=(320,180) or not all(math.isfinite(x) for x in luma) or max(luma)-min(luma)<0.05: raise RuntimeError("invalid or uniform rendered output")
receipt={"scope":"original fixed software qualification only","source_sha":os.environ["TD07_SHA"],"run_id":os.environ.get("GITHUB_RUN_ID"),"run_attempt":os.environ.get("GITHUB_RUN_ATTEMPT"),"blender":bpy.app.version_string,"engine":s.render.engine,"device":s.cycles.device,"samples":s.cycles.samples,"denoising":s.cycles.use_denoising,"threads":s.render.threads,"width":320,"height":180,"render_sha256":sha(out/"render.png"),"scene_sha256":sha(pathlib.Path(__file__)),"luma_min":min(luma),"luma_max":max(luma),"source_write":False}
(out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
print("ACTUAL_RENDER_RECEIPT",json.dumps(receipt,sort_keys=True))
