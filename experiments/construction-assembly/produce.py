#!/usr/bin/env python3
"""Blender 5.2.4 source-first animated construction assembly consumer.

Consumes ONLY original public OpenSCAD binary STL meshes and an unchanged,
source-pinned 10-instance assembly scene. Movement is a procedural assembly
STUDY, not contact-clearance, engineering fit, or physical safety proof.
No geometry is resculpted, welded, removed or inferred.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import struct
import sys

import bpy
from mathutils import Vector

PARTS = ("frame_rod", "socket_hub_0", "socket_hub_1", "socket_hub_2", "socket_hub_3")
SCHEDULE = (
    ("hub_0", 4, 30),
    ("hub_1", 10, 36),
    ("hub_2", 18, 44),
    ("rod_0_1", 43, 66),
    ("rod_0_2", 54, 77),
    ("rod_1_2", 65, 88),
    ("rod_0_3", 82, 111),
    ("rod_1_3", 94, 123),
    ("rod_2_3", 106, 135),
    ("hub_3", 132, 159),
)
COLORS = {
    "frame_rod": (.28, .65, .78, 1),
    "socket_hub_0": (.86, .60, .36, 1),
    "socket_hub_1": (.56, .75, .45, 1),
    "socket_hub_2": (.69, .51, .78, 1),
    "socket_hub_3": (.92, .74, .37, 1),
}
FRAMES = (1, 44, 93, 170)
FINAL_FRAME = 170


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    return sha(Path(path).read_bytes())


def valid_hash(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def validate_scene(scene):
    require(scene.get("schema") == "oneirifact.scene/v0.1", "WRONG_SCENE_SCHEMA")
    require(scene.get("id") == "rod_hub_frame" and scene.get("composition_mode") == "scene_assembly",
            "WRONG_SCENE_ID")
    rows = scene.get("instances")
    require(isinstance(rows, list) and len(rows) == 10, "WRONG_INSTANCE_COUNT")
    require(set(item.get("id") for item in rows) == {x[0] for x in SCHEDULE}, "INSTANCE_ID_MISMATCH")
    bom = {}
    for item in rows:
        definition = item.get("definition_id")
        require(definition in PARTS, "UNKNOWN_SOURCE_PART")
        require(item.get("composition_mode") == "scene_assembly", "MISSING_ASSEMBLY_MODE")
        require(str(item.get("definition_hash", "")).startswith("sha256:") and
                valid_hash(str(item.get("definition_hash", ""))[7:]), "MISSING_DEFINITION_PIN")
        pose = item.get("transform", {})
        location, rotation, scale = pose.get("translation"), pose.get("rotation"), pose.get("scale")
        require(isinstance(location, list) and isinstance(rotation, list) and
                len(location) == 3 and len(rotation) == 3, "INVALID_POSE_DIMENSIONS")
        require(all(type(v) in (int, float) and math.isfinite(v) for v in location+rotation),
                "NONFINITE_SOURCE_POSE")
        require(type(scale) in (int, float) and math.isfinite(scale) and 0 < scale <= 4,
                "INVALID_SOURCE_SCALE")
        bom[definition] = bom.get(definition, 0) + 1
    require(bom == {"frame_rod": 6, **{name: 1 for name in PARTS[1:]}}, "SOURCE_BOM_CHANGED")
    return rows


def stl_triangles(raw):
    require(84 <= len(raw) <= 32_000_000, "STL_SIZE_INVALID")
    count = struct.unpack_from("<I", raw, 80)[0]
    require(0 < count <= 400_000 and len(raw) == 84 + count * 50, "STL_COUNT_INVALID")
    vertices, polygons = [], []
    for j in range(count):
        row = struct.unpack_from("<12fH", raw, 84 + 50*j)
        points = [tuple(row[i:i+3]) for i in (3, 6, 9)]
        require(all(math.isfinite(v) for p in points for v in p), "STL_NONFINITE")
        start = len(vertices)
        vertices.extend(points)
        polygons.append((start, start+1, start+2))
    return vertices, polygons


def negative_controls(scene, stl_raw):
    saved = json.loads(json.dumps(scene))
    validated = validate_scene(saved)
    require(len(validated) == 10, "POSITIVE_SCENE_FAILURE")
    for label, mutate in (
        ("duplicate_id", lambda d: d["instances"][1].__setitem__("id", "hub_0")),
        ("unknown_part", lambda d: d["instances"][0].__setitem__("definition_id", "unadmitted")),
        ("bad_definition_pin", lambda d: d["instances"][0].__setitem__("definition_hash", "bad")),
        ("nonfinite_pose", lambda d: d["instances"][0]["transform"]["translation"].__setitem__(0, float("nan"))),
    ):
        candidate = json.loads(json.dumps(saved))
        mutate(candidate)
        try:
            validate_scene(candidate)
        except ValueError:
            pass
        else:
            raise AssertionError("Negative scene escaped: " + label)
    for label, value in (("truncated_stl", stl_raw[:-1]), ("bad_header_count", stl_raw[:80] + b"\0\0\0\0" + stl_raw[84:])):
        try:
            stl_triangles(value)
        except ValueError:
            pass
        else:
            raise AssertionError("Negative STL escaped: " + label)
    return {"source_schema_and_bom": "PASS", "negative_cases": 6, "negative_result": "ALL_REJECTED"}


def material(name, rgba, metallic=.20):
    m = bpy.data.materials.new(name=name)
    m.diffuse_color = rgba
    m.use_nodes = True
    node = m.node_tree.nodes.get("Principled BSDF")
    if node:
        node.inputs["Base Color"].default_value = rgba
        node.inputs["Metallic"].default_value = metallic
        node.inputs["Roughness"].default_value = .39
    return m


def camera_target(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def setup_studio():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.resolution_x = 1000
    scene.render.resolution_y = 750
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("NeutralDarkStudio")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.095, .12, .17, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .65

    bpy.ops.mesh.primitive_plane_add(size=.26, location=(0, 0, -.004))
    ground = bpy.context.object
    ground.name = "PresentationGround_NOT_EXPORTED"
    ground.data.materials.append(material("Floor", (.105, .16, .24, 1), 0))

    def area(name, location, energy, size):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy
        data.shape = "DISK"
        data.size = size
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = location
        camera_target(obj, (0, 0, .025))

    # Original 35/23/26-W miniature lights saturated 50% of actual PNG pixels.
    # Correct physical light energy at the source's 0.1-metre scene scale.
    area("Key", (.08, -.10, .14), .75, .18)
    area("Fill", (-.09, .08, .18), .40, .22)
    area("Edge", (.09, .10, .16), .55, .16)

    camera_data = bpy.data.cameras.new("OrthoCamera")
    camera = bpy.data.objects.new("OrthoCamera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = (.20, -.21, .15)
    camera_target(camera, (0, 0, .035))
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = .235
    scene.camera = camera
    scene.render.filepath = ""
    return scene


def measured_visual_contrast(path):
    """Read actual Blender-rendered PNG pixels; no synthetic visual PASS."""
    im = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = tuple(im.size)
        require((w, h) == (1000, 750), "ACTUAL_IMAGE_DIMENSIONS_CHANGED")
        p = im.pixels
        total = white = color = 0
        for index in range(0, w * h, 64):
            i = 4 * index
            rgb = (p[i], p[i+1], p[i+2])
            total += 1
            if min(rgb) > .92:
                white += 1
            if max(rgb) > .11 and max(rgb)-min(rgb) > .09:
                color += 1
        return {"sample_count": total, "near_white_fraction": round(white/total, 5),
                "colored_fraction": round(color/total, 5)}
    finally:
        bpy.data.images.remove(im)


def staged_location(final_location, instance_id, index):
    # Visible exploded orientation is a presentation choreography, not
    # an inferred collision-free insertion path.
    final = Vector(final_location)
    reference = Vector((0, 0, .029))
    direction = final - reference
    direction.z *= .5
    if direction.length < 1e-8:
        angle = index * 2.399963229728653
        direction = Vector((math.cos(angle), math.sin(angle), .2))
    direction.normalize()
    radial = .036 + .004 * (index % 3)
    lift = .025 + .006 * (index % 2)
    if instance_id == "hub_3":
        lift += .030
    return tuple(final + direction * radial + Vector((0, 0, lift)))


def animate(obj, final, schedule, idx):
    ident, start, finish = schedule
    initial = staged_location(final, ident, idx)
    obj.rotation_mode = "XYZ"
    for frame, xyz in ((1, initial), (start, initial), (finish, final), (FINAL_FRAME, final)):
        obj.location = xyz
        obj.keyframe_insert(data_path="location", frame=frame, group="ConstructionAssembly")
    # Blender inserts Bezier keys by default. Avoid deprecated Action.fcurves
    # direct access: Blender 5.x layered actions use action slots.
    obj["source_final_translation_m"] = tuple(final)
    obj["animation_start_frame"] = start
    obj["animation_finish_frame"] = finish
    obj["source_instance_id"] = ident


def export_animated_glb(output, objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects.values():
        obj.select_set(True)
    bpy.context.view_layer.objects.active = next(iter(objects.values()))
    # Blender 5.2 ACTIVE_ACTIONS merges all ten active object actions into one glTF animation.
    op = bpy.ops.export_scene.gltf
    prop = op.get_rna_type().properties.get("export_animation_mode")
    accepted = {x.identifier for x in prop.enum_items} if prop else set()
    require("ACTIVE_ACTIONS" in accepted, "GLTF_ACTIVE_ACTIONS_MERGE_MODE_UNAVAILABLE")
    result = op(
        filepath=str(output), export_format="GLB",
        use_selection=True, export_animations=True,
        export_animation_mode="ACTIVE_ACTIONS", export_frame_range=True,
        export_apply=False,
    )
    require("FINISHED" in result, "GLTF_EXPORT_NOT_FINISHED")
    return {"mode": "ACTIVE_ACTIONS", "animation_frame_start": 1, "animation_frame_end": FINAL_FRAME}


def execute(parts_dir, scene_path, reference_path, out, source_sha):
    require(len(source_sha) == 40 and all(x in "0123456789abcdef" for x in source_sha), "SOURCE_SHA_INVALID")
    require(not out.exists(), "DESTINATION_ALREADY_EXISTS")
    out.mkdir(parents=True)
    source_data = scene_path.read_bytes()
    reference_data = reference_path.read_bytes()
    source = json.loads(source_data)
    rows = validate_scene(source)
    reference = json.loads(reference_data)
    require(reference.get("schema") == "oneirifact.public-construction-reference/v1" and
            reference.get("status") == "PASS" and
            reference.get("public_source_commit") == source_sha, "REFERENCE_RECEIPT_OR_SOURCE_MISMATCH")
    by_name = {item["definition_id"]: item for item in reference["parts"]}
    require(set(by_name) == set(PARTS), "REFERENCE_PARTS_MISMATCH")
    meshes, part_records = {}, {}
    one_raw = None
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = setup_studio()
    for name in PARTS:
        path = parts_dir / (name + ".stl")
        data = path.read_bytes()
        require(sha(data) == by_name[name]["stl_sha256"], "SOURCE_PART_HASH_MISMATCH_" + name)
        verts, faces = stl_triangles(data)
        if one_raw is None:
            one_raw = data
        mesh = bpy.data.meshes.new("OriginalOpenSCAD_" + name)
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        require(len(mesh.polygons) == len(faces), "SOURCE_TRIANGLE_CHANGED_" + name)
        mesh.materials.append(material("Material_" + name, COLORS[name]))
        meshes[name] = mesh
        part_records[name] = {"stl_sha256": sha(data), "actual_triangles": len(faces),
                              "export_input_mesh_polygons": len(mesh.polygons)}
    controls = negative_controls(source, one_raw)

    by_id = {i["id"]: i for i in rows}
    objects = {}
    for idx, schedule in enumerate(SCHEDULE):
        identity = schedule[0]
        item = by_id[identity]
        definition = item["definition_id"]
        obj = bpy.data.objects.new(identity, meshes[definition])
        scene.collection.objects.link(obj)
        pose = item["transform"]
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = tuple(math.radians(v) for v in pose["rotation"])
        obj.scale = (pose["scale"],) * 3
        obj["definition_id"] = definition
        obj["definition_hash"] = item["definition_hash"]
        animate(obj, pose["translation"], schedule, idx)
        objects[identity] = obj

    scene.frame_start = 1
    scene.frame_end = FINAL_FRAME
    scene.render.fps = 24
    scene.frame_set(1)
    blend = out / "r280-construction-assembly.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
    glb = out / "r280-animated-assembly.glb"
    gltf_meta = export_animated_glb(glb, objects)

    stills = []
    for frame in FRAMES:
        scene.frame_set(frame)
        image_file = out / f"r280-frame-{frame:03d}.png"
        scene.render.filepath = str(image_file)
        bpy.ops.render.render(write_still=True)
        assert image_file.exists()
        image = image_file.read_bytes()
        require(image.startswith(b"\x89PNG\r\n\x1a\n") and len(image) > 5000,
                "PNG_RENDER_INVALID")
        visual = measured_visual_contrast(image_file)
        require(visual["near_white_fraction"] < .12 and visual["colored_fraction"] > .002,
                "ACTUAL_CYCLES_IMAGE_WASHOUT_OR_CONTRAST_FAIL")
        stills.append({"frame": frame, "file": image_file.name, "sha256": sha(image),
                       "bytes": len(image), "visual_qa": visual})

    # Fresh .blend reopen is independent of authoring object references.
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    reopened = bpy.context.scene
    reopened.frame_set(FINAL_FRAME)
    for item in rows:
        obj = bpy.data.objects.get(item["id"])
        require(obj is not None and obj.type == "MESH", "BLEND_REOPEN_LOST_INSTANCE")
        require(obj["definition_hash"] == item["definition_hash"], "BLEND_DEFINITION_PIN_CHANGED")
        for got, expected in zip(obj.location, item["transform"]["translation"]):
            require(abs(got - expected) < 1e-6, "BLEND_FINAL_POSE_CHANGED")
        require(obj.animation_data is not None and obj.animation_data.action is not None,
                "BLEND_LOST_ANIMATION")

    receipt = {
        "schema": "oneirifact.r280.construction-assembly-actual/v1",
        "status": "SOURCE_REPLAY_AND_BLENDER_REOPEN_PASS",
        "source_head": source_sha,
        "scene_sha256": sha(source_data),
        "reference_receipt_sha256": sha(reference_data),
        "script_sha256": digest(Path(__file__)),
        "blender_version": bpy.app.version_string,
        "source_parts": part_records,
        "source_instance_count": len(objects),
        "unique_definition_count": len(meshes),
        "original_source_triangle_instances": sum(part_records[i["definition_id"]]["actual_triangles"] for i in rows),
        "timeline_frames": FINAL_FRAME,
        "fps": reopened.render.fps,
        "schedule": [{"id": x[0], "start": x[1], "finish": x[2]} for x in SCHEDULE],
        "negative_controls": controls,
        "save_reopen": "PASS_EXACT_TEN_FINAL_SOURCE_POSES_AND_ANIMATION_ACTIONS",
        "glb": {"file": glb.name, "sha256": digest(glb), "bytes": glb.stat().st_size,
                **gltf_meta},
        "blend": {"file": blend.name, "sha256": digest(blend), "bytes": blend.stat().st_size},
        "stills": stills,
        "limits": "Choreographed source-mesh translation with exact final source poses. No continuous path clearance, fit, pressure, force, materials realism, engineering tolerance, physics/contact qualification or private native backend."
    }
    (out / "r280-receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n")
    print("R280_ACTUAL_BLENDER_SOURCE_ASSEMBLY_PASS", json.dumps({
        "source": source_sha, "objects": len(objects), "triangles": receipt["original_source_triangle_instances"],
        "glb_bytes": glb.stat().st_size, "blend_bytes": blend.stat().st_size,
        "stills": len(stills),
    }, sort_keys=True))


if __name__ == "__main__":
    require("--" in sys.argv, "BLENDER_SCRIPT_ARGUMENT_SEPARATOR_REQUIRED")
    args = sys.argv[sys.argv.index("--")+1:]
    require(len(args) == 5, "REQUIRED_FIVE_ARGUMENTS")
    execute(Path(args[0]), Path(args[1]), Path(args[2]), Path(args[3]), args[4])
