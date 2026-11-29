#!/usr/bin/env python3
"""Independent stdlib verification of Blender R280 production, including negatives."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib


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



def png_independent_color_metrics(raw):
    """Decode original 8-bit RGB(A) PNG IDAT and all PNG row filter types.

    Stdlib-only, no image mocking, Blender session, or vendor decoder.
    """
    require(len(raw) < 20_000_000 and raw[:8] == b"\x89PNG\r\n\x1a\n",
            "PNG_INPUT_BOUND_OR_SIGNATURE")
    pos, idat, width, height, depth, color = 8, [], None, None, None, None
    while pos < len(raw):
        require(pos+12 <= len(raw), "PNG_TRUNCATED_CHUNK")
        size = struct.unpack_from(">I", raw, pos)[0]
        kind = raw[pos+4:pos+8]
        require(size <= 20_000_000 and pos+12+size <= len(raw), "PNG_OVERSIZE_CHUNK")
        data = raw[pos+8:pos+8+size]
        crc = struct.unpack_from(">I", raw, pos+8+size)[0]
        require((zlib.crc32(kind+data) & 0xffffffff) == crc, "PNG_CRC_INVALID")
        pos += size+12
        if kind == b"IHDR":
            width, height, depth, color, _, _, _ = struct.unpack(">IIBBBBB", data)
        elif kind == b"IDAT":
            idat.append(data)
        elif kind == b"IEND":
            break
    require(pos == len(raw) and (width, height) == (1000, 750) and depth == 8
            and color in (2, 6) and bool(idat), "PNG_UNSUPPORTED_SOURCE_FORMAT")
    bpp = 3 if color == 2 else 4
    stride = width * bpp
    decoded = zlib.decompress(b"".join(idat))
    require(len(decoded) == height * (stride+1), "PNG_DECOMPRESSED_SIZE")
    white = colored = count = cursor = 0
    previous = bytearray(stride)
    for y in range(height):
        filter_type = decoded[cursor]
        row = bytearray(decoded[cursor+1:cursor+1+stride])
        cursor += 1+stride
        require(filter_type in (0, 1, 2, 3, 4), "PNG_UNKNOWN_FILTER")
        if filter_type:
            for i in range(stride):
                left = row[i-bpp] if i >= bpp else 0
                up = previous[i]
                above_left = previous[i-bpp] if i >= bpp else 0
                if filter_type == 1:
                    predictor = left
                elif filter_type == 2:
                    predictor = up
                elif filter_type == 3:
                    predictor = (left + up)//2
                else:
                    p = left+up-above_left
                    a, b, c = abs(p-left), abs(p-up), abs(p-above_left)
                    predictor = left if a <= b and a <= c else (up if b <= c else above_left)
                row[i] = (row[i] + predictor) & 255
        if y % 8 == 0:
            for x in range(0, width, 16):
                i = x * bpp
                rgb = row[i:i+3]
                count += 1
                if min(rgb) >= 245:
                    white += 1
                if max(rgb) >= 70 and max(rgb)-min(rgb) >= 35:
                    colored += 1
        previous = row
    return {"sample_count": count,
            "near_white_fraction": round(white/count, 5),
            "colored_fraction": round(colored/count, 5)}


def require_visual_readability(stats):
    require(stats["near_white_fraction"] < .12 and stats["colored_fraction"] > .002,
            "INDEPENDENT_REAL_PNG_WASHOUT_OR_LOW_CONTRAST")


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
    verified_pngs = []
    for image in images:
        raw = (out / image["file"]).read_bytes()
        require(len(raw) == image["bytes"] and digest(raw) == image["sha256"], "REVIEW_PNG_HASH_INVALID")
        check_raw_png(raw)
        observed = png_independent_color_metrics(raw)
        require_visual_readability(observed)
        claimed = image.get("visual_qa", {})
        require(claimed.get("sample_count", 0) >= 1000 and
                claimed.get("near_white_fraction", 1) < .12 and
                claimed.get("colored_fraction", 0) > .002,
                "PRODUCER_VISUAL_QA_RECEIPT_MISSING")
        verified_pngs.append({"frame": image["frame"], "observed": observed, "producer": claimed})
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
    try:
        require_visual_readability({"near_white_fraction": .95, "colored_fraction": .0001})
    except ValueError:
        checks.append("saturated_image_rejected")
    else:
        raise AssertionError("Synthetic known-white visual negative escaped")
    require(len(checks) == 5, "EXPECTED_NEGATIVE_COUNT")
    readback = {
        "schema": "oneirifact.r280.independent-readback/v1",
        "status": "PASS",
        "source_head": source_sha,
        "producer_receipt_sha256": digest(receipt_raw),
        "checks": glb,
        "exact_source_stage": "PASS",
        "actual_four_png_review_frames": "PASS",
        "independent_pixel_color_readback": verified_pngs,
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
