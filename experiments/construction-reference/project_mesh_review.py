#!/usr/bin/env python3
"""Source-bound orthographic SVG views of actual public OpenSCAD STL assemblies.

This is a deterministic *review image*, not a renderer parity, occlusion,
continuous collision, load, manufacturing, or physical-fit certificate.
No private Oneirifact source or external Python packages are needed.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
from pathlib import Path
import re
import struct

PARTS = ("frame_rod", "socket_hub_0", "socket_hub_1", "socket_hub_2", "socket_hub_3")
VIEWS = (("isometric", -42.0, 32.0), ("front", 0.0, 0.0), ("top", 0.0, 90.0))
MAX_FILE_BYTES = 32_000_000
MAX_TRIANGLES = 400_000
FACES_PER_INSTANCE = 6000
COLORS = ("#6ab5cf", "#c4b56a", "#ab91d1", "#8fbf91", "#db9b77")


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def finite(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def read_binary_stl(raw):
    """Require the exact binary STL length and finite vertices."""
    require(len(raw) >= 84 and len(raw) <= MAX_FILE_BYTES, "STL_SIZE_INVALID")
    count = struct.unpack_from("<I", raw, 80)[0]
    require(0 < count <= MAX_TRIANGLES and len(raw) == 84 + 50 * count,
            "STL_TRIANGLE_COUNT_OR_SIZE_INVALID")
    triangles = []
    for index in range(count):
        row = struct.unpack_from("<12fH", raw, 84 + 50 * index)
        vertices = (tuple(row[3:6]), tuple(row[6:9]), tuple(row[9:12]))
        require(all(finite(v) for p in vertices for v in p), "STL_NONFINITE_VERTEX")
        triangles.append(vertices)
    return triangles


def rotate_xyz(point, degrees):
    """Intrinsic XYZ Euler applied as Rz * Ry * Rx; scene unit is metres."""
    x, y, z = point
    ax, ay, az = (math.radians(a) for a in degrees)
    cx, sx = math.cos(ax), math.sin(ax)
    cy, sy = math.cos(ay), math.sin(ay)
    cz, sz = math.cos(az), math.sin(az)
    y, z = y * cx - z * sx, y * sx + z * cx
    x, z = x * cy + z * sy, -x * sy + z * cy
    return (x * cz - y * sz, x * sz + y * cz, z)


def transform(point, pose):
    rot = rotate_xyz(tuple(p * pose["scale"] for p in point), pose["rotation"])
    return tuple(rot[i] + pose["translation"][i] for i in range(3))


def validated_scene(scene):
    require(scene.get("schema") == "oneirifact.scene/v0.1" and
            scene.get("id") == "rod_hub_frame" and
            scene.get("composition_mode") == "scene_assembly",
            "SCENE_IDENTITY_OR_SCHEMA_INVALID")
    instances = scene.get("instances")
    require(isinstance(instances, list) and len(instances) == 10,
            "SCENE_INSTANCE_COUNT_INVALID")
    ids = [x.get("id") for x in instances]
    require(len(set(ids)) == 10 and all(isinstance(x, str) for x in ids),
            "SCENE_DUPLICATE_ID")
    found = {}
    for item in instances:
        name = item.get("definition_id")
        require(name in PARTS and item.get("composition_mode") == "scene_assembly" and
                re.fullmatch(r"sha256:[0-9a-f]{64}", item.get("definition_hash", "")),
                "SCENE_UNPINNED_DEFINITION")
        pose = item.get("transform", {})
        require(isinstance(pose.get("scale"), (float, int)) and
                finite(pose["scale"]) and 0 < pose["scale"] <= 100 and
                len(pose.get("translation", [])) == 3 and
                len(pose.get("rotation", [])) == 3 and
                all(finite(v) for v in pose["translation"] + pose["rotation"]),
                "SCENE_TRANSFORM_INVALID")
        found[name] = found.get(name, 0) + 1
    require(found == {"frame_rod": 6, **{n: 1 for n in PARTS[1:]}},
            "SCENE_BOM_INVALID")
    return instances


def project(point, yaw, elevation):
    x, y, z = (v * 1000 for v in point)
    ay, ae = math.radians(yaw), math.radians(elevation)
    cx, sx = math.cos(ay), math.sin(ay)
    ce, se = math.cos(ae), math.sin(ae)
    u, v = x * cx - y * sx, x * sx + y * cx
    return (u, v * se - z * ce, v * ce + z * se)


def blend_color(color, amount):
    values = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{max(0, min(255, round(v * amount))):02x}" for v in values)


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def shade(tri):
    p, q, r = tri
    u, v = tuple(q[i]-p[i] for i in range(3)), tuple(r[i]-p[i] for i in range(3))
    n = cross(u, v)
    length = math.sqrt(sum(w*w for w in n))
    if length <= 1e-14:
        return None
    # Two-sided thumbnail lighting. Occlusion is painter's approximation.
    return 0.51 + 0.47 * abs((n[0]*0.39 + n[1]*0.47 + n[2]*0.79)/length)


def render_svg(view, instances, meshes, source, root):
    title, yaw, elevation = view
    faces = []
    full_counts = {}
    chosen_counts = {}
    for item in instances:
        name = item["definition_id"]
        triangles = meshes[name]
        stride = max(1, math.ceil(len(triangles) / FACES_PER_INSTANCE))
        selection = triangles[::stride]
        full_counts[item["id"]] = len(triangles)
        chosen_counts[item["id"]] = len(selection)
        color = COLORS[PARTS.index(name)]
        for triangle in selection:
            moved = tuple(transform(p, item["transform"]) for p in triangle)
            light = shade(moved)
            if light is None:
                continue
            projected = tuple(project(p, yaw, elevation) for p in moved)
            faces.append((sum(v[2] for v in projected)/3,
                          tuple((p[0], p[1]) for p in projected),
                          blend_color(color, light)))
    require(faces and len(faces) < 25_000, "VIEW_TRIANGLE_BUDGET_INVALID")
    uv = [point for _, triangle, _ in faces for point in triangle]
    lo_x, hi_x = min(p[0] for p in uv), max(p[0] for p in uv)
    lo_y, hi_y = min(p[1] for p in uv), max(p[1] for p in uv)
    width, height = 1440, 900
    scale = min(1150 / max(hi_x-lo_x, 0.01), 670 / max(hi_y-lo_y, 0.01))
    center_x, center_y = (lo_x+hi_x)/2, (lo_y+hi_y)/2
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#101927"/>',
        '<text x="48" y="65" fill="#eff5ff" font-family="Arial, sans-serif" font-size="31">Oneirifact | Construction source-mesh review</text>',
        f'<text x="48" y="101" fill="#a9c1d7" font-family="Arial, sans-serif" font-size="21">{html.escape(title)} | 10 source-defined instances | metres to millimetres</text>',
        '<g stroke="#0b1019" stroke-width=".06" stroke-linejoin="round">'
    ]
    # Painter sorting is intentionally a visualization, not a mesh-intersection oracle.
    for _, tri, fill in sorted(faces, key=lambda f: f[0], reverse=True):
        coords = " ".join(f"{720+(p[0]-center_x)*scale:.2f},{465-(p[1]-center_y)*scale:.2f}" for p in tri)
        lines.append(f'<polygon points="{coords}" fill="{fill}"/>')
    lines.append("</g>")
    for index, name in enumerate(PARTS):
        x = 48 + 276 * index
        lines.append(f'<rect x="{x}" y="821" width="15" height="15" fill="{COLORS[index]}"/>')
        lines.append(f'<text x="{x+24}" y="835" fill="#d0dfeb" font-family="Arial, sans-serif" font-size="17">{html.escape(name)}</text>')
    lines.append(f'<text x="48" y="869" fill="#8eabc3" font-family="Arial, sans-serif" font-size="13">source HEAD {html.escape(source)} | mesh-derived complete frozen-source faces; approximate occlusion; NOT physical fit</text>')
    lines.append("</svg>")
    svg = "\n".join(lines) + "\n"
    target = root / f"projection-{title}.svg"
    target.write_text(svg, encoding="utf-8")
    require(target.stat().st_size <= 12_000_000, "VIEW_OUTPUT_SIZE_LIMIT")
    return {"file": target.name, "sha256": digest(target.read_bytes()),
            "bytes": target.stat().st_size, "drawn_faces": len(faces),
            "native_part_faces_by_instance": full_counts,
            "sampled_faces_by_instance": chosen_counts}


def self_test():
    raw = bytearray(84 + 50)
    struct.pack_into("<I", raw, 80, 1)
    struct.pack_into("<12fH", raw, 84, 0., 0., 1., 0., 0., 0.,
                     1., 0., 0., 0., 1., 0., 0)
    tri = read_binary_stl(bytes(raw))
    require(len(tri) == 1 and tri[0][2] == (0., 1., 0.), "SELF_TEST_STL")
    for invalid in (raw[:-1], raw[:84], bytes(raw[:80]) + b"\0\0\0\0" + bytes(raw[84:])):
        try:
            read_binary_stl(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("Malformed STL accepted")
    tip = rotate_xyz((0, 0, 1), [0, 90, 0])
    require(all(abs(a-b) < 1e-12 for a, b in zip(tip, (1, 0, 0))),
            "SELF_TEST_EULER")
    print("R277_STL_NEGATIVE_AND_XYZ_ROTATION_PASS")


def execute(args):
    require(re.fullmatch(r"[a-f0-9]{40}", args.source_sha), "SOURCE_SHA_REQUIRED")
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    scene_bytes, report_bytes = args.scene.read_bytes(), args.report.read_bytes()
    scene, report = json.loads(scene_bytes), json.loads(report_bytes)
    instances = validated_scene(scene)
    require(report.get("status") == "PASS" and
            report.get("schema") == "oneirifact.public-construction-reference/v1" and
            report.get("public_source_commit") == args.source_sha,
            "QUALIFIED_REPLAY_RECEIPT_REQUIRED")
    by_name = {p["definition_id"]: p for p in report["parts"]}
    require(set(by_name) == set(PARTS), "EXACT_PARTS_REQUIRED")
    meshes, paths = {}, {}
    for name in PARTS:
        path = args.parts_dir / (name + ".stl")
        raw = path.read_bytes()
        require(digest(raw) == by_name[name]["stl_sha256"],
                "EXACT_ORIGINAL_PART_SHA_MISMATCH_" + name)
        meshes[name] = read_binary_stl(raw)
        paths[name] = {"stl_sha256": digest(raw), "actual_triangle_count": len(meshes[name])}
    images = [render_svg(v, instances, meshes, args.source_sha, root) for v in VIEWS]
    receipt = {
        "schema": "oneirifact.r277.public-mesh-projection/v1",
        "status": "PASS",
        "source_commit": args.source_sha,
        "scene_sha256": digest(scene_bytes),
        "verified_reference_receipt_sha256": digest(report_bytes),
        "renderer_script_sha256": digest(Path(__file__).read_bytes()),
        "units": "m input; mm projection",
        "scene_instances": len(instances),
        "actual_meshes": paths,
        "images": images,
        "claim_limits": "Actual public OpenSCAD mesh source; all faces from frozen five-part reference with approximate painter occlusion. Not exact raster visibility, collision, insertion clearance, manufacturing, force, structural loads, private native mesh parity or product release."
    }
    (root / "r277-receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "source": args.source_sha,
                      "images": [x["file"] for x in images],
                      "source_triangles": sum(x["actual_triangle_count"] for x in paths.values())},
                     sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--scene", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--parts-dir", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--source-sha")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    else:
        require(all((args.scene, args.report, args.parts_dir, args.output, args.source_sha)),
                "REQUIRED_ARGUMENT_MISSING")
        execute(args)
