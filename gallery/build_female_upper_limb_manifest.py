"""Reviewable geometric proxies for six exact, already admitted female CT bones.

This consumes the frozen reduced browser reference. It does not segment, invent,
fuse, or clinically qualify anatomy. Its source endcaps are geometric proxies.
"""
import argparse
import hashlib
import json
import math
import struct
from pathlib import Path

SHA256 = "bdc27ee603d1925744d1ce5268070a549f89ec44f0b58036f481831a713060a1"
IDS = {
    "L": ["bone_134_HUMERUS_LEFT", "bone_135_RADIUS_LEFT", "bone_137_ULNA_LEFT"],
    "R": ["bone_139_HUMERUS_RIGHT", "bone_140_RADIUS_RIGHT", "bone_142_ULNA_RIGHT"],
}


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def sub(a, b):
    return [x - y for x, y in zip(a, b)]


def unit(a):
    length = math.sqrt(dot(a, a))
    assert length > 1e-10, "degenerate source proxy"
    return [x / length for x in a]


def mean(points):
    return [sum(p[k] for p in points) / len(points) for k in range(3)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_parts(raw):
    assert sha(raw) == SHA256, "female CT reference identity differs"
    magic, version, length, json_length, chunk = struct.unpack_from("<5I", raw)
    assert (magic, version, length, chunk) == (0x46546C67, 2, len(raw), 0x4E4F534A)
    doc = json.loads(raw[20:20 + json_length])
    binary = 28 + json_length
    assert struct.unpack_from("<I", raw, 24 + json_length)[0] == 0x004E4942

    def accessor(index):
        item = doc["accessors"][index]
        view = doc["bufferViews"][item["bufferView"]]
        assert not item.get("sparse") and not view.get("byteStride")
        fmt = {5126: "f", 5125: "I", 5123: "H"}[item["componentType"]]
        width = {"VEC3": 3, "SCALAR": 1}[item["type"]]
        offset = binary + view.get("byteOffset", 0) + item.get("byteOffset", 0)
        values = list(struct.unpack_from("<" + fmt * item["count"] * width, raw, offset))
        return [values[i:i + 3] for i in range(0, len(values), 3)] if width == 3 else values

    parts = {}
    for node in doc["nodes"]:
        name = node.get("name")
        if name not in sum(IDS.values(), []):
            continue
        assert not any(key in node for key in ("matrix", "rotation", "translation", "scale")), "source frame differs"
        primitive, = doc["meshes"][node["mesh"]]["primitives"]
        vertices = accessor(primitive["attributes"]["POSITION"])
        indices = accessor(primitive["indices"])
        assert all(math.isfinite(x) for point in vertices for x in point)
        assert all(0 <= index < len(vertices) for index in indices) and len(indices) % 3 == 0
        parts[name] = {"vertices": vertices, "indices": indices}
    assert set(parts) == set(sum(IDS.values(), []))
    return parts


def segment_proxy(part_ids, parts, radial):
    rows = [(source_id, i, point) for source_id in part_ids for i, point in enumerate(parts[source_id]["vertices"])]
    center = mean([row[2] for row in rows])
    covariance = [[sum((p[2][i] - center[i]) * (p[2][j] - center[j]) for p in rows) for j in range(3)] for i in range(3)]
    axis = [0, 1, 0]
    for _ in range(64):
        axis = unit([dot(row, axis) for row in covariance])
    if axis[1] < 0:
        axis = [-x for x in axis]
    projections = [dot(sub(row[2], center), axis) for row in rows]
    lo, hi = min(projections), max(projections)
    cap = (hi - lo) * .10
    ends = []
    for upper in (True, False):
        chosen = [row for row, value in zip(rows, projections) if value >= hi - cap] if upper else [row for row, value in zip(rows, projections) if value <= lo + cap]
        witness = {source_id: [index for selected_id, index, _ in chosen if selected_id == source_id] for source_id in part_ids}
        ends.append({"point": mean([row[2] for row in chosen]), "vertices_by_source_id": witness})
    return {
        "source_ids": part_ids,
        "proximal": ends[0], "distal": ends[1],
        "radial_direction": radial,
        "method": "principal_axis_extreme_10_percent_vertex_means; radial-minus-ulnar_centroid_roll_proxy",
        "anatomical_landmark_status": "UNQUALIFIED_GEOMETRIC_PROXIES",
    }


def build(raw):
    parts = read_parts(raw)
    inventory, segments = [], []
    for side, ids in IDS.items():
        radial = sub(mean(parts[ids[1]]["vertices"]), mean(parts[ids[2]]["vertices"]))
        for source_id, bone in zip(ids, ("humerus", "radius", "ulna")):
            p = parts[source_id]
            flat = [x for point in p["vertices"] for x in point]
            inventory.append({
                "id": source_id, "name": ("Left" if side == "L" else "Right") + " " + bone,
                "source_node_name": source_id, "anatomical_configuration": "female_reference",
                "system": "skeletal", "side": side, "bone": bone,
                "vertices": len(p["vertices"]), "triangles": len(p["indices"]) // 3,
                "positions_float64_sha256": sha(struct.pack("<" + "d" * len(flat), *flat)),
                "indices_uint32_sha256": sha(struct.pack("<" + "I" * len(p["indices"]), *p["indices"])),
                "source_geometry": "R259 preserves the reduced browser vertices and indices exactly. Original higher-resolution STL is a separate upstream source.",
            })
        for label, selected, joint, end in (("upper-arm", ids[:1], "upperarm01", "lowerarm01"), ("forearm", ids[1:], "lowerarm01", "wrist")):
            segments.append({"id": label + "-" + side, "side": side, "joint": joint + "." + side, "end_joint": end + "." + side, **segment_proxy(selected, parts, radial)})
    return {
        "schema": "oneirifact.female-ct-upper-limb-source/v1",
        "source": {"dataset": "BoneHub Visible Human Female CT", "url": "https://huggingface.co/datasets/BoneHub/visible-human-3d-models", "publisher_revision": "9cdfccfc74a42ea657c2adf055513e6371239f49", "original_acquisition_run": "https://github.com/SemperSupra/oneirifact/actions/runs/46086684185", "license": "CC-BY-4.0", "attribution": "Seyed Hamidreza Alavi and Malte Asseln (2026), Visible-Human-3d-Models, DOI 10.57967/hf/10464. Underlying aligned CT: Andreassen et al. (2023), DOI 10.1038/s41597-022-01905-2.", "release": "anatomy-display-r257-v4", "source_archive_sha256": "9ca44d974bd6673d50be866ab12e63557a1d170641d55e0e49f19b72b1a06187", "file": "ct-regional.glb", "bytes": len(raw), "sha256": SHA256},
        "inventory": inventory, "segments": segments,
        "scope": "Optional registered CT reference supplement. Six named source meshes; distinct provenance from the HRA female atlas. Source is retained; registration is derived from geometric proxies and actual target rest rig.",
        "registration_status": "HOLD_ANATOMICAL_SURFACE_FIT",
        "source_quality": {
            "right_ulna": "The shorter segment is present in the original publisher STL, at the same immutable revision used by R222. R259 retains it rather than inventing a missing proximal surface.",
            "raw_source_left_ulna_sha256": "f1ad7953a1e693d6a275bbf31b24cc7087085435d64de87edd4b336daffd09ae",
            "raw_source_right_ulna_sha256": "291810ccbc225e3264a8fc91ec024784b29750297a3707a02063f23a90e7ffda",
            "raw_source_left_principal_axis_span_m": 0.23600254508447463,
            "raw_source_right_principal_axis_span_m": 0.15087966227438673,
            "raw_source_right_to_left_span_ratio": 0.6393137083347171,
            "display_right_to_left_span_ratio": 0.6353655567980285,
            "measurement_scope": "Source mesh extent diagnostic, not a patient measurement or accepted anatomical bone length.",
        },
        "limits": ["Endcap centers and radial/ulnar centroids are geometric proxies, not accepted anatomical joint centers or axes.", "The source right ulna has a substantially shorter sampled extent than the left; retain its original geometry and expose this source limitation.", "Forearm bones share one rigid transform; pronation/supination between radius and ulna is not simulated.", "No full skeleton, female muscle completion, shared-donor correspondence, articular contact or clinical qualification is claimed."],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(build(args.source.read_bytes()), indent=2) + "\n")
