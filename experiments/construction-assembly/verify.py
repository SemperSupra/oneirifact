#!/usr/bin/env python3
"""Independent stdlib verification of Blender R280 production, including negatives."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decode_glb(raw):
    require(len(raw) >= 20, "GLB_TOO_SMALL")
    magic, version, size = struct.unpack_from("<4sII", raw, 0)
    require(magic == b"glTF" and version == 2 and size == len(raw), "GLB_HEADER_INVALID")
    pos, chunks = 12, {}
    while pos < size:
        require(pos+8 <= size, "GLB_CHUNK_HEADER_MISSING")
        count, kind = struct.unpack_from("<I4s", raw, pos)
        pos += 8
        require(count <= 100_000_000 and pos + count <= size, "GLB_CHUNK_OVERRUN")
        require(kind not in chunks, "GLB_DUPLICATE_CHUNK")
        chunks[kind] = raw[pos:pos+count]
        pos += count
    require(pos == size and b"JSON" in chunks and b"BIN\x00" in chunks, "GLB_MISSING_JSON_OR_BINARY")
    parsed = json.loads(chunks[b"JSON"].decode("utf-8"))
    require(parsed.get("asset", {}).get("version") == "2.0", "GLTF_ASSET_VERSION")
    return parsed


def check_animation(raw, required_names):
    data = decode_glb(raw)
    nodes = data.get("nodes", [])
    meshes = data.get("meshes", [])
    require(len(meshes) >= 5, "GLTF_LOST_ORIGINAL_UNIQUE_MESHES")
    matches = {
        node.get("name"): i for i, node in enumerate(nodes)
        if node.get("name") in required_names and isinstance(node.get("mesh"), int)
    }
    require(set(matches) == required_names, "GLTF_SOURCE_INSTANCES_MISSING")
    require(all(0 <= nodes[idx]["mesh"] < len(meshes) for idx in matches.values()),
            "GLTF_MESH_INDEX_INVALID")
    required_node_ids = set(matches.values())
    animations = data.get("animations", [])
    require(bool(animations), "GLTF_ANIMATION_MISSING")
    complete = []
    for animation in animations:
        actual = {x.get("target", {}).get("node") for x in animation.get("channels", [])
                  if x.get("target", {}).get("path") == "translation"}
        if actual == required_node_ids:
            complete.append(animation)
    require(len(complete) >= 1, "GLTF_NO_SINGLE_SYNCHRONIZED_TEN_PART_ASSEMBLY_ANIMATION")
    require(len(data.get("accessors", [])) >= 10, "GLTF_ACCESSORS_MISSING")
    return {
        "gltf_nodes": len(nodes), "gltf_meshes": len(meshes),
        "gltf_animation_count": len(animations),
        "synchronized_source_nodes": len(required_node_ids),
        "gltf_validated": "PASS"
    }


def check_raw_png(raw):
    require(len(raw) > 5000 and raw[:8] == b"\x89PNG\r\n\x1a\n", "PNG_SIGNATURE_INVALID")
    require(raw[12:16] == b"IHDR", "PNG_IHDR_MISSING")
    width, height = struct.unpack_from(">II", raw, 16)
    require((width, height) == (1000, 750), "PNG_DIMENSIONS_CHANGED")
    return width, height


def execute(out, scene, reference, source_sha):
    receipt_raw = (out / "r280-receipt.json").read_bytes()
    receipt = json.loads(receipt_raw)
    require(receipt.get("schema") == "oneirifact.r280.construction-assembly-actual/v1" and
            receipt.get("status") == "SOURCE_REPLAY_AND_BLENDER_REOPEN_PASS", "PRODUCER_NOT_PASSED")
    require(receipt.get("source_head") == source_sha and
            receipt["scene_sha256"] == digest(scene.read_bytes()) and
            receipt["reference_receipt_sha256"] == digest(reference.read_bytes()), "SOURCE_RECEIPT_MISMATCH")
    require(receipt["source_instance_count"] == 10 and receipt["unique_definition_count"] == 5 and
            receipt["original_source_triangle_instances"] == 22688, "SOURCE_MESH_INVENTORY_CHANGED")
    require(receipt["negative_controls"]["negative_result"] == "ALL_REJECTED" and
            receipt["negative_controls"]["negative_cases"] == 6 and
            receipt["save_reopen"] == "PASS_EXACT_TEN_FINAL_SOURCE_POSES_AND_ANIMATION_ACTIONS", "ORIGINAL_NEGATIVES_OR_REOPEN_FAILED")
    schedule = receipt.get("schedule", [])
    ids = {x["id"] for x in schedule}
    require(len(schedule) == len(ids) == 10 and
            all(1 <= x["start"] < x["finish"] <= 170 for x in schedule), "SCHEDULE_INVALID")
    require(set(receipt["source_parts"]) == {
        "frame_rod", "socket_hub_0", "socket_hub_1", "socket_hub_2", "socket_hub_3"}, "PART_INVENTORY_INVALID")
    for name in ("glb", "blend"):
        record = receipt[name]
        path = out / record["file"]
        raw = path.read_bytes()
        require(len(raw) == record["bytes"] and digest(raw) == record["sha256"], "ARTIFACT_SHA_INVALID_" + name)
    glb_raw = (out / receipt["glb"]["file"]).read_bytes()
    glb = check_animation(glb_raw, ids)
    images = receipt["stills"]
    require({x["frame"] for x in images} == {1, 44, 93, 170}, "REVIEW_FRAME_SET_CHANGED")
    for image in images:
        raw = (out / image["file"]).read_bytes()
        require(len(raw) == image["bytes"] and digest(raw) == image["sha256"], "REVIEW_PNG_HASH_INVALID")
        check_raw_png(raw)
    # Independently prove negatives fail, without altering immutable evidence:
    checks = []
    for label, raw in (
        ("truncated_glb", glb_raw[:50]),
        ("wrong_magic", b"WRNG" + glb_raw[4:]),
        ("wrong_length", glb_raw[:8] + b"\0\0\0\0" + glb_raw[12:]),
    ):
        try:
            check_animation(raw, ids)
        except ValueError:
            checks.append(label)
        else:
            raise AssertionError("GLB negative escaped: " + label)
    try:
        check_raw_png((out / images[0]["file"]).read_bytes()[:-1].replace(b"\x89PNG", b"FAIL", 1))
    except ValueError:
        checks.append("invalid_png")
    else:
        raise AssertionError("PNG negative escaped")
    require(len(checks) == 4, "EXPECTED_NEGATIVE_COUNT")
    readback = {
        "schema": "oneirifact.r280.independent-readback/v1",
        "status": "PASS",
        "source_head": source_sha,
        "producer_receipt_sha256": digest(receipt_raw),
        "checks": glb,
        "exact_source_stage": "PASS",
        "actual_four_png_review_frames": "PASS",
        "exact_original_blend_and_glb_sha": "PASS",
        "negative_controls": checks,
        "scope_limits": "Public synthetic source-first animation only, not physical collision, continuous assembly clearance, human anatomy or private engine source."
    }
    (out / "r280-independent-verify.json").write_text(
        json.dumps(readback, indent=2, sort_keys=True) + "\n")
    print("R280_INDEPENDENT_ANIMATED_GLB_AND_PNG_PASS", json.dumps(glb, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--source-sha", required=True)
    a = parser.parse_args()
    execute(a.output, a.scene, a.reference, a.source_sha)
