"""Intake exact R260 native artifacts without changing any provider payload.

This is an evidence/custody gate, not a physics or technique acceptance gate.
The original catalog is retained as producer-catalog.json. Only the added
display catalog is normalized; every other provider entry is byte-identical.
"""
import argparse
import copy
import io
import json
import math
import re
import stat
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

import motion_pack as p
from build_motion_pack import accessor, glb, model_inventory

HERE = Path(__file__).resolve().parent
SOURCE_LOCK = HERE.parent / "experiments/r255/source_input/input-lock.json"
REPOSITORY = "SemperSupra/oneirifact"
ENCODER_SHA = "e7e7fb30477f717e6f55f9180a70386c62677ef8a4d4d1a5d948f4098aa3eb99"
GROUPS = {
    "technique-exercise": {
        "title": "Push-up technique studies",
        "activities": {"push_up": 4., "push_up_fists": 4., "push_up_fingertips": 4.},
    },
    "swimming-strokes": {
        "title": "Swimming stroke studies",
        "activities": {"swimming_front_crawl": 4.8, "swimming_backstroke": 4.8,
                       "swimming_breaststroke": 5.6, "swimming_butterfly": 4.8},
    },
    "partner-contact-studies": {
        "title": "Partner approach studies",
        "activities": {"partner_handshake": 6., "partner_high_five": 4.,
                       "partner_object_handoff": 6., "partner_shared_carry": 6.,
                       "partner_side_step_dance": 6.},
    },
}
APPROACH_TITLES = {
    "partner_handshake": "Handshake approach study",
    "partner_high_five": "High-five approach study",
    "partner_object_handoff": "Box handoff approach study",
    "partner_shared_carry": "Shared-carry approach study",
    "partner_side_step_dance": "Partner side-step approach study",
}
PHASES = ("independent_full_weight_cpu_lbs", "saved_native_reopened",
          "glb_reimported_all_source_vertices")
AUDIT_CONTROLS = {
    "proper_crossing_segment_1m", "separated_triangles_rejected",
    "point_touch_not_penetration", "coplanar_overlap_separate",
    "degenerate_triangle_held", "vertex_adjacent_interior_crossing_retained",
    "ordinary_shared_edge_not_penetration",
}
EVIDENCE_TITLES = {
    "surface-crossing.json": "Actual source triangle crossings and held limits",
    "independent-contact-replay.json": "Independent complete-weight GLB replay",
    "observations.json": "Evaluated source joints and body surfaces",
    "source-support-calibration.json": "Measured source support envelopes",
    "technique-checks.json": "Technique observations; technique not accepted",
    "contact-episodes.json": "Declared contact intent and measured distances",
    "media-verification.json": "Native render and complete video decode evidence",
    "producer-catalog.json": "Byte-identical original producer catalog",
    "producer-manifest.json": "Exact original producer inventory",
}


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def ref(name, raw, title=None):
    result = {"path": name, "bytes": len(raw), "sha256": p.sha(raw)}
    if title:
        result["title"] = title
    return result


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def close(a, b, tolerance=1e-7):
    return finite(a) and finite(b) and abs(a - b) <= tolerance


def same_times(actual, expected, tolerance=1e-8):
    return len(actual) == len(expected) and all(
        close(a, b, tolerance) for a, b in zip(sorted(actual), sorted(expected)))


def source_safe(name):
    # Original source notices contain uppercase names; provider display paths do not.
    return isinstance(name, str) and len(name) < 240 and all(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", part) for part in name.split("/"))


def read_archive(path, expected_bytes, expected_sha, source=False):
    p.require(path.is_file() and path.stat().st_size == expected_bytes
              and p.digest(path) == expected_sha, "provider/source archive bytes/digest")
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        names = [item.filename for item in infos]
        path_check = source_safe if source else p.safe
        p.require(len(names) == len(set(names)) and len(names) <= p.MAX_FILES
                  and all(path_check(name) for name in names), "unsafe/duplicate provider paths")
        p.require(all(not item.is_dir() and not (item.flag_bits & 1)
                      and stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG)
                      and 0 < item.file_size <= p.MAX_FILE for item in infos)
                  and sum(item.file_size for item in infos) <= p.MAX_TOTAL,
                  "provider entry type/size bounds")
        p.require(archive.testzip() is None, "provider ZIP CRC")
        return {name: archive.read(name) for name in names}


def exact_inventory(raw, records, excluded):
    entries = {row["path"]: row for row in records}
    p.require(len(entries) == len(records) and set(entries) == set(raw) - set(excluded),
              "producer/source complete file inventory")
    for name, row in entries.items():
        p.require(row["bytes"] == len(raw[name]) and row["sha256"] == p.sha(raw[name]),
                  "producer/source inner digest " + name)


def accessor_signature(doc, binary, index):
    """Compare logical accessor bytes exactly, ignoring unrelated buffer padding."""
    a = doc["accessors"][index]
    p.require("sparse" not in a and a["componentType"] in (5120, 5121, 5122, 5123, 5125, 5126),
              "unsupported source accessor")
    view = doc["bufferViews"][a["bufferView"]]
    size = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}[a["componentType"]]
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]] * size
    count, offset = a["count"], a.get("byteOffset", 0)
    stride, start = view.get("byteStride", width), view.get("byteOffset", 0)
    p.require(type(count) is int and count > 0 and view.get("buffer", 0) == 0
              and offset >= 0 and start >= 0 and stride >= width
              and offset + (count - 1) * stride + width <= view["byteLength"]
              and start + view["byteLength"] <= len(binary), "source accessor bounds")
    payload = b"".join(binary[start + offset + i * stride:start + offset + i * stride + width]
                       for i in range(count))
    return {"componentType": a["componentType"], "type": a["type"], "count": count,
            "normalized": a.get("normalized", False), "logical_bytes": len(payload),
            "sha256": p.sha(payload)}


def load_sources(path):
    lock = p.parse(SOURCE_LOCK.read_bytes())
    p.require(lock["id"] == "r255-source-bind-inputs-v1" and lock["repository"] == REPOSITORY,
              "source lock identity")
    raw = read_archive(path, lock["bytes"], lock["sha256"], source=True)
    manifest = p.parse(raw["source-input-manifest.json"])
    p.require(manifest["schema"] == "oneirifact.exact-motion-source-input/v1"
              and manifest["id"] == lock["id"] and manifest["cases"] == lock["cases"]
              and manifest["upstream"]["archive_sha256"] == lock["upstream_archive_sha256"],
              "source manifest identity")
    exact_inventory(raw, manifest["files"], {"source-input-manifest.json"})
    cases = {}
    for name in lock["cases"]:
        model = raw[name + "/bound-source.glb"]
        case = p.parse(raw[name + "/case.json"])
        p.require(case["id"] == name and case["morphology"]["source_bind_sha256"] == p.sha(model),
                  "original source bind/case identity")
        d, b = glb(model)
        cases[name] = {"case": case, "doc": d, "bin": b, "bind_sha256": p.sha(model),
                       "notices": [raw[name + "/" + leaf].decode().replace("\r\n", "\n")
                                   for leaf in ("LICENSE.md", "LICENSE.ASSETS.md")]}
    return {"lock": lock, "cases": cases, "verified_files": len(manifest["files"])}


def source_identity(doc, binary, actors, sources):
    bodies = [(i, n) for i, n in enumerate(doc["nodes"]) if "skin" in n]
    p.require(len(bodies) == len(actors) == len(doc["skins"]), "exact exported actor skin count")
    proofs = []
    for actor in actors:
        original = sources["cases"][actor["case_id"]]
        case, sd, sb = original["case"], original["doc"], original["bin"]
        p.require(actor["source_bind_sha256"] == original["bind_sha256"]
                  and actor["sex_variant"] == case["sex_variant"]
                  and close(actor["stature_m"], case["morphology"]["stature_m"])
                  and actor["source_shape"] == case["source"]["source_spec"]
                  and actor["footwear"] == "barefoot", "actor original morphology identity")
        matches = [(i, n) for i, n in bodies if n.get("extras", {}).get("source_actor") == actor["id"]]
        source_bodies = [n for n in sd["nodes"] if "skin" in n]
        p.require(len(matches) == len(source_bodies) == 1, "one exact source body per actor")
        node_index, node = matches[0]
        source_node = source_bodies[0]
        skin, original_skin = doc["skins"][node["skin"]], sd["skins"][source_node["skin"]]
        prefix = actor["id"] + "__"
        p.require(node["name"] == prefix + source_node["name"], "source body name")
        p.require(len(skin["joints"]) == len(original_skin["joints"]) == 163,
                  "all 163 original source bones")
        mapping = dict(zip(original_skin["joints"], skin["joints"]))
        for src, dst in mapping.items():
            old, new = sd["nodes"][src], doc["nodes"][dst]
            p.require(new["name"] == prefix + old["name"]
                      and new.get("children", []) == [mapping[x] for x in old.get("children", [])]
                      and all(new.get(key) == old.get(key) for key in ("matrix", "translation", "rotation", "scale")),
                      "original bone order, hierarchy and rest transform")
        primitives = doc["meshes"][node["mesh"]]["primitives"]
        source_primitives = sd["meshes"][source_node["mesh"]]["primitives"]
        p.require(len(primitives) == len(source_primitives) == 1, "one original indexed skin primitive")
        primitive, old = primitives[0], source_primitives[0]
        p.require(primitive.get("mode", 4) == old.get("mode", 4) == 4
                  and not primitive.get("targets")
                  and set(primitive["attributes"]) == set(old["attributes"]),
                  "original attribute set and triangle mode")
        pairs = [(key, old["attributes"][key], primitive["attributes"][key]) for key in sorted(old["attributes"])]
        pairs += [("indices", old["indices"], primitive["indices"]),
                  ("inverseBindMatrices", original_skin["inverseBindMatrices"], skin["inverseBindMatrices"])]
        signatures = {}
        for label, src, dst in pairs:
            before, after = accessor_signature(sd, sb, src), accessor_signature(doc, binary, dst)
            p.require(before == after, "original source accessor changed: " + actor["id"] + "/" + label)
            signatures[label] = after
        p.require(signatures["POSITION"]["count"] == 13380 and signatures["indices"]["count"] == 26756 * 3,
                  "complete source topology")
        proofs.append({"actor": actor["id"], "case_id": actor["case_id"], "node": node_index,
                       "source_bind_sha256": original["bind_sha256"], "accessors": signatures,
                       "bone_order_hierarchy_and_rest_transforms_identical": True,
                       "all_source_attribute_index_and_inverse_bind_bytes_identical": True})
    return proofs


def validate_dense_animation(doc, binary, activity, duration):
    animations = doc.get("animations", [])
    p.require(len(animations) == 1 and animations[0]["name"] == activity, "exact named native animation")
    animation = animations[0]
    expected = [i * duration / round(duration * 24) for i in range(round(duration * 24) + 1)]
    required = {(j, path) for skin in doc["skins"] for j in skin["joints"]
                for path in ("translation", "rotation")}
    seen, input_ids = set(), set()
    for channel in animation["channels"]:
        node, path = channel["target"]["node"], channel["target"]["path"]
        pair = (node, path)
        p.require(pair not in seen and path in ("translation", "rotation", "scale"), "duplicate/unsupported channel")
        seen.add(pair)
        sampler = animation["samplers"][channel["sampler"]]
        p.require(sampler.get("interpolation", "LINEAR") == "LINEAR", "native LINEAR animation required")
        accessor_signature(doc, binary, sampler["input"])
        accessor_signature(doc, binary, sampler["output"])
        times = [v[0] for v in accessor(doc, binary, sampler["input"])]
        p.require(same_times(times, expected, 1e-6) and all(a < b for a, b in zip(times, times[1:])),
                  "dense canonical animation keys; sparse QUICK is inadmissible")
        input_ids.add(sampler["input"])
        output = accessor(doc, binary, sampler["output"])
        p.require(len(output) == len(expected) and all(math.isfinite(x) for row in output for x in row),
                  "finite dense animation output")
        if path == "rotation":
            p.require(all(len(row) == 4 and abs(sum(x*x for x in row) - 1) < 2e-5 for row in output),
                      "unit animation quaternion")
        else:
            p.require(all(len(row) == 3 for row in output), "three-component transform")
    p.require(required <= seen and all(pair in required or "skin" not in doc["nodes"][pair[0]]
                                    and pair[0] not in {j for s in doc["skins"] for j in s["joints"]}
                                    for pair in seen), "all original joint translation/rotation channels")
    return expected


def validate_native_evidence(receipt, observations, actors, times):
    p.require(receipt["schema"] == "oneirifact.motion-extension-receipt/v1"
              and receipt["blender_version"] in ("5.2.4", "5.2.4 LTS")
              and receipt["native_fps"] == 24 and receipt["transport"] == "PASS"
              and receipt["probe_scope"].startswith("All between-key midpoints plus first/middle/last keys"),
              "canonical pinned Blender native evidence; QUICK rejected")
    p.require(observations["schema"] == "oneirifact.motion-technique-observations/v1"
              and observations["activity"] == receipt["id"] and observations["source_kind"] == "authored"
              and observations["native_sample_hz"] == 24, "dense native observation scope")
    duration = receipt["duration_s"]
    probes = sorted(set([0., duration/2, duration] + [(a+b)/2 for a, b in zip(times, times[1:])]))
    expected_phases = {PHASES[0]: [times[0], times[len(times)//2], times[-1]],
                       PHASES[1]: probes, PHASES[2]: probes}
    ids = {a["id"] for a in actors}
    rows = {row["id"]: row for row in observations["actors"]}
    p.require(set(rows) == ids and len(rows) == len(observations["actors"])
              and set(receipt["interpolation"]) == ids, "native evidence actor coverage")
    for actor in actors:
        row = rows[actor["id"]]
        p.require(row["case"]["id"] == actor["case_id"]
                  and same_times([f["time_s"] for f in row["frames"]], times)
                  and receipt["interpolation"][actor["id"]]["native_interpolation"] == "LINEAR, hemisphere aligned",
                  "complete observation keys and native interpolation")
        for phase, expected in expected_phases.items():
            checks = [c for c in receipt["checks"] if c["actor"] == actor["id"] and c["phase"] == phase]
            p.require(same_times([c["time_s"] for c in checks], expected),
                      "missing or duplicate native all-vertex probe: " + phase)
    p.require(all(c["actor"] in ids and c["phase"] in PHASES for c in receipt["checks"]),
              "unexpected native probe identity")
    errors = [c["max_error_m"] for c in receipt["checks"]]
    tolerance = receipt["transport_tolerance_m"]
    p.require(finite(tolerance) and 0 < tolerance <= 5e-5
              and all(finite(e) and 0 <= e <= tolerance for e in errors)
              and close(max(errors), receipt["worst_transport_error_m"], 1e-14),
              "actual native/reimport error envelope")
    return {"native_key_samples_per_actor": len(times), "all_vertex_midpoint_probes_per_actor": len(probes),
            "independent_full_weight_cpu_key_probes_per_actor": 3,
            "worst_native_transport_error_m": max(errors), "transport_tolerance_m": tolerance}


def validate_dispositions(package, receipt):
    expected = {"transport": "PASS", "realism": "HOLD_AUTHORED_KINEMATICS",
                "physics": "NOT_SIMULATED", "retarget": "NOT_APPLICABLE_ORIGINAL_AUTHORED_TARGETS"}
    p.require(all(package["qualification"].get(k) == receipt.get(k) == value for k, value in expected.items())
              and package["qualification"]["contact"] == receipt["contact"]
              and receipt["contact"] in ("FAIL_DIAGNOSTIC", "HOLD_GEOMETRIC_PROXIMITY_ONLY")
              and receipt["technique"] == "NOT_ACCEPTED", "producer held/failed dispositions")
    p.require(set(package["qualification"]) == set(expected) | {"contact"}, "unexpected qualification fields")
    if receipt["id"] in APPROACH_TITLES:
        title = APPROACH_TITLES[receipt["id"]]
        p.require(package["title"] == receipt["title"] == package["clips"][0]["title"] == title,
                  "visible partner approach label must be retained")


def validate_audit(audit, replay, model_raw, doc, binary, receipt):
    p.require(audit["schema"] == "oneirifact.actual-surface-crossing-audit/v1"
              and audit["model_sha256"] == p.sha(model_raw) and audit["model_bytes"] == len(model_raw)
              and audit["rigid_props_included"] is True and audit["numerical_tolerance_m"] == 1e-6
              and AUDIT_CONTROLS <= set(audit["method_controls"])
              and all(audit["method_controls"][name] is True for name in AUDIT_CONTROLS),
              "actual surface audit identity and method controls")
    meshes = {m["node"]: m for m in audit["meshes"]}
    actual_nodes = {i for i, n in enumerate(doc["nodes"]) if "mesh" in n}
    p.require(set(meshes) == actual_nodes and len(meshes) == len(audit["meshes"]), "audit complete body and prop coverage")
    for index, mesh in meshes.items():
        node = doc["nodes"][index]
        primitives = doc["meshes"][node["mesh"]]["primitives"]
        p.require(len(primitives) == 1, "audited original one-primitive geometry")
        primitive = primitives[0]
        positions = accessor(doc, binary, primitive["attributes"]["POSITION"])
        indices = [v[0] for v in accessor(doc, binary, primitive["indices"])]
        p.require(mesh["vertices"] == len(positions) and mesh["triangles"] * 3 == len(indices)
                  and mesh["skin"] == node.get("skin") and mesh["name"] == node["name"]
                  and mesh["kind"] == ("SKINNED_EXTERIOR" if "skin" in node else "RIGID_PROP")
                  and mesh["source_weight_sets"] == (3 if "skin" in node else 0)
                  and mesh["maximum_positive_influences"] == (9 if "skin" in node else 0)
                  and mesh["source_positions_sha256"] == p.sha(b"".join(struct.pack("<3d", *v) for v in positions))
                  and mesh["source_triangles_sha256"] == p.sha(b"".join(struct.pack("<i", v) for v in indices)),
                  "audit source vertex/triangle identity")
    body = sorted(i for i, m in meshes.items() if m["kind"] == "SKINNED_EXTERIOR")
    props = sorted(i for i, m in meshes.items() if m["kind"] == "RIGID_PROP")
    p.require(len(body) == len(receipt["actors"]) and len(body) + len(props) == len(meshes), "audit mesh categories")
    expected_pairs = {("SELF", i, i) for i in body}
    expected_pairs |= {("INTER_PARTICIPANT", a, b) for pos, a in enumerate(body) for b in body[pos+1:]}
    expected_pairs |= {("BODY_OBJECT", a, b) for a in body for b in props}
    samples = audit["samples"]
    p.require(same_times([s["time_s"] for s in samples], [receipt["duration_s"] * i/8 for i in range(9)], 1e-6),
              "nine declared source surface samples")
    totals = {"SELF": 0, "INTER_PARTICIPANT": 0, "BODY_OBJECT": 0}
    for sample in samples:
        p.require(sample["clip"] == receipt["id"] and close(sample["duration_s"], receipt["duration_s"], 1e-6)
                  and close(sample["native_frame_at_24fps"], 1 + 24 * sample["time_s"], 1e-6), "audit named time/frame")
        keys = [(pair["kind"], *pair["mesh_nodes"]) for pair in sample["pairs"]]
        p.require(len(keys) == len(set(keys)) and set(keys) == expected_pairs, "every source self/inter/prop pair audited")
        for pair in sample["pairs"]:
            crossing = pair["proper_crossing_triangle_pairs"]
            a, b = pair["mesh_nodes"]
            p.require(pair["counts"].get("TRANSVERSE_INTERIOR_CROSSING", 0) == len(crossing)
                      and len({(r[0], r[1]) for r in crossing}) == len(crossing)
                      and all(type(r[0]) is int and type(r[1]) is int
                              and 0 <= r[0] < meshes[a]["triangles"] and 0 <= r[1] < meshes[b]["triangles"]
                              and finite(r[2]) and r[2] > 0 for r in crossing), "actual crossing triangle count/witness IDs")
            totals[pair["kind"]] += len(crossing)
    summary = audit["summary"]
    p.require(summary["samples"] == len(samples) == 9
              and summary["proper_crossing_pairs"] == sum(totals.values())
              and summary["self_crossing_pairs"] == totals["SELF"]
              and summary["inter_participant_crossing_pairs"] == totals["INTER_PARTICIPANT"]
              and summary["body_object_crossing_pairs"] == totals["BODY_OBJECT"]
              and receipt["metrics"]["surface_crossing_summary"] == summary, "crossing summary preserves original failures")
    if sum(totals.values()):
        p.require(receipt["contact"] == "FAIL_DIAGNOSTIC" and audit["status"] == "TRANSVERSE_CROSSINGS_DETECTED",
                  "actual crossings cannot become contact PASS/HOLD")
    p.require(replay["status"] == "PASS_INDEPENDENT_NUMPY_GLB_REPLAY"
              and finite(replay["maxErrorM"]) and 0 <= replay["maxErrorM"] < 1e-9
              and replay["modelSha256"] == p.sha(model_raw) and replay["clip"] == receipt["id"]
              and replay["timeS"] == 0 and replay["vertices"] == sum(m["vertices"] for m in meshes.values())
              and replay["skinnedVertices"] == 13380 * len(body)
              and replay["rigidPropVertices"] == sum(meshes[i]["vertices"] for i in props)
              and replay["rigidPropMeshes"] == len(props), "independent complete source/prop replay evidence")
    return {"summary": summary, "independent_replay_maximum_error_m": replay["maxErrorM"],
            "scope": "Sampled strict source triangle crossings, not penetration depth, continuous collision, contact acceptance or physical validity."}


def validate_media(raw, package, receipt, ffmpeg, ffprobe):
    clip = package["clips"][0]
    preview, video = clip["preview"], receipt["video"]
    folder = Path(package["assets"]["receipt"]["path"]).parent.as_posix() + "/"
    record = p.parse(raw[folder + "media-verification.json"])
    expected = math.ceil(receipt["duration_s"] * 6 - 1e-9)
    p.require(preview["fps"] == video["fps"] == record["preview_fps"] == 6
              and preview["frames"] == video["frames"] == record["full_decode_frames"] == record["source_frames"] == expected
              and close(preview["duration_s"], expected/6) and close(video["duration_s"], expected/6)
              and record["native_fps"] == 24 and record["frames_are_actual_native_cpu_renders"] is True
              and record["encoder_binary_sha256"] == ENCODER_SHA,
              "native render cadence/encoder evidence")
    errors = record["sampled_pixel_errors"]
    p.require([row["frame"] for row in errors] == [0, expected//2, expected-1]
              and all(finite(row["mean_channel_error_255"]) and 0 <= row["mean_channel_error_255"] < 8 for row in errors),
              "producer actual frame comparisons")
    images = []
    for key in ("poster", "contact_sheet"):
        data = raw[package["assets"][key]["path"]]
        with Image.open(io.BytesIO(data)) as image:
            p.require(image.format == "PNG" and 0 < image.width <= 4096 and 0 < image.height <= 4096, "actual bounded PNG")
            image.load()
            images.append(image.convert("RGB"))
    poster, sheet = images
    width, height = poster.size
    p.require(sheet.size == (width * 5, height + 94), "actual native five-frame contact sheet")
    with tempfile.TemporaryDirectory(prefix="r260-media-") as temp:
        path = Path(temp) / "preview.mp4"
        path.write_bytes(raw[preview["path"]])
        info = p.parse(subprocess.check_output([ffprobe, "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(path)], timeout=60))
        p.require(len(info["streams"]) == 1, "single actual video stream")
        stream = info["streams"][0]
        p.require(stream["codec_type"] == "video" and stream["codec_name"] == "h264"
                  and stream["pix_fmt"] == "yuv420p" and stream["width"] == width and stream["height"] == height
                  and stream["avg_frame_rate"] == "6/1" and int(stream["nb_read_frames"]) == expected
                  and close(float(stream["duration"]), expected/6, 2e-6), "actual decoded preview metadata")
        decoded = subprocess.check_output([ffmpeg, "-v", "error", "-threads", "1", "-i", str(path),
                                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "-"], timeout=60)
    framebytes = width * height * 3
    p.require(len(decoded) == expected * framebytes, "complete independent video decode")
    start = (expected//2) * framebytes
    error = sum(abs(a-b) for a, b in zip(decoded[start:start+framebytes], poster.tobytes())) / framebytes
    p.require(error < 8, "actual decoded midpoint differs from native poster")
    sheet_errors = []
    for column in range(5):
        frame = round(column * (expected - 1) / 4)
        crop = sheet.crop((column * width, 72, (column + 1) * width, 72 + height)).tobytes()
        rendered = decoded[frame * framebytes:(frame + 1) * framebytes]
        crop_error = sum(abs(a-b) for a, b in zip(rendered, crop)) / framebytes
        p.require(crop_error < 8, "actual decoded frame differs from native contact-sheet crop")
        sheet_errors.append({"column": column, "frame": frame, "mean_channel_error_255": crop_error})
    return {"decoded_frames": expected, "fps": 6, "duration_s": expected/6,
            "native_duration_s": receipt["duration_s"], "width": width, "height": height,
            "midpoint_poster_mean_channel_error_255": error,
            "contact_sheet_frame_comparisons": sheet_errors,
            "scope": "Complete local decode, native midpoint poster and five exact contact-sheet frame comparisons; original render evidence retained."}


def validate_entry(entry):
    known = {"r260-" + group + "-v1": group for group in GROUPS}
    p.require(entry["pack_id"] in known, "explicit R260 v1 group required")
    group = known[entry["pack_id"]]
    p.require(entry["packages"] == len(GROUPS[group]["activities"])
              and p.safe(entry["archive"]) and "/" not in entry["archive"]
              and entry["archive"].endswith(".zip")
              and re.fullmatch(r"[0-9a-f]{40}", entry["producer_head"])
              and p.HEX.fullmatch(entry["archive_sha256"])
              and all(type(entry[key]) is int and entry[key] > 0
                      for key in ("archive_bytes", "artifact_id", "producer_run_id")), "exact R260 input metadata")
    return group


def validate_provider(entry, raw, sources):
    group = validate_entry(entry)
    p.require("producer-catalog.json" not in raw and p.MANIFEST not in raw, "reserved normalization filename collision")
    manifest, original = p.parse(raw["producer-manifest.json"]), p.parse(raw["catalog.json"])
    p.require(manifest["schema"] == "oneirifact.motion-extension-producer-manifest/v1"
              and manifest["pack_id"] == entry["pack_id"] == original["pack_id"]
              and manifest["head"] == entry["producer_head"]
              and str(manifest["run_id"]) == str(entry["producer_run_id"]), "exact provider run/head identity")
    exact_inventory(raw, manifest["files"], {"producer-manifest.json"})
    activities = GROUPS[group]["activities"]
    p.require(original["schema"] == "oneirifact.motion-browser/v1" and len(original["packages"]) == len(activities)
              and {x["id"] for x in original["packages"]} == {"r260-" + a.replace("_", "-") + "-v1" for a in activities},
              "exact R260 package scope")
    batch = p.parse(raw["batch-receipt.json"])
    p.require(batch["schema"] == "oneirifact.motion-extension-batch/v1" and batch["group"] == group
              and batch["head"] == entry["producer_head"] and str(batch["run_id"]) == str(entry["producer_run_id"])
              and {x["id"] for x in batch["clips"]} == set(activities) and len(batch["clips"]) == len(activities),
              "batch exact producer and activity scope")
    restore = p.parse(raw["source-input-restore-receipt.json"])
    p.require(restore["schema"] == "oneirifact.exact-source-restore/v1" and restore["status"] == "PASS_EXACT_ORIGINAL_ENTRIES"
              and restore["source_release"] == sources["lock"] and restore["cases"] == sources["lock"]["cases"]
              and restore["verified_files"] == sources["verified_files"], "original source release restore custody")
    return original, batch, group


def validate_package(package, raw, entry, group, sources, ffmpeg, ffprobe):
    p.require(package["group"] == group and package["source_kind"] == "authored" and len(package["clips"]) == 1,
              "one original authored activity per R260 package")
    clip = package["clips"][0]
    activity = clip["id"]
    p.require(activity in GROUPS[group]["activities"] and clip["animation_name"] == activity
              and package["id"] == "r260-" + activity.replace("_", "-") + "-v1", "R260 activity/package identity")
    used = set()
    def check(asset):
        name = asset["path"]
        p.require(p.safe(name) and name in raw and len(raw[name]) == asset["bytes"] and p.sha(raw[name]) == asset["sha256"],
                  "producer catalog exact asset " + name)
        used.add(name)
    p.require(set(package["assets"]) == {"model", "native_scene", "poster", "contact_sheet", "receipt", "rights"},
              "expected original provider asset fields")
    for asset in package["assets"].values():
        check(asset)
    check(clip["preview"])
    receipt = p.parse(raw[package["assets"]["receipt"]["path"]])
    p.require(receipt["id"] == activity and receipt["group"] == group
              and close(receipt["duration_s"], clip["duration_s"]) and close(clip["duration_s"], GROUPS[group]["activities"][activity])
              and receipt["source_head_commit"] == entry["producer_head"]
              and str(receipt["run_id"]) == str(entry["producer_run_id"]), "native named duration/producer identity")
    validate_dispositions(package, receipt)
    actors = receipt["actors"]
    expected_cases = ["male155flat", "female185flat"] if group == "partner-contact-studies" else ["female185flat"]
    p.require([a["case_id"] for a in actors] == expected_cases
              and [a["id"] for a in actors] == ["actor-a", "actor-b"][:len(expected_cases)]
              and package["actors"] == [{**{k: v for k, v in a.items() if k != "case_id"}, "morphology_label": a["case_id"]} for a in actors],
              "source actor and morphology catalog scope")
    model_raw = raw[package["assets"]["model"]["path"]]
    doc, binary = glb(model_raw)
    proofs = source_identity(doc, binary, actors, sources)
    inventory = model_inventory(doc, binary)
    p.require(inventory["total_skin_vertices"] == 13380 * len(actors)
              and inventory["maximum_positive_influences"] == 9
              and all(s["joints"] == 163 and len(s["primitives"]) == 1
                      and s["primitives"][0] == {"vertices": 13380, "weight_sets": 3, "slots": 12} for s in inventory["skins"]),
              "full 163-bone / 13380-vertex / nine-influence source models")
    producer_inventory = receipt["model_inventory"]
    p.require(package["model_inventory"] == producer_inventory and producer_inventory["sha256"] == p.sha(model_raw)
              and producer_inventory["bytes"] == len(model_raw)
              and producer_inventory["source_attributes_and_inverse_binds_bit_identical"] is True,
              "producer model inventory bound to actual source proof")
    times = validate_dense_animation(doc, binary, activity, receipt["duration_s"])
    folder = Path(package["assets"]["receipt"]["path"]).parent.as_posix() + "/"
    p.require(folder == activity + "/", "exact activity directory")
    observations = p.parse(raw[folder + "observations.json"])
    for row in observations["actors"]:
        p.require(row["case"] == sources["cases"][row["case"]["id"]]["case"], "original observation source case bytes/content")
    native = validate_native_evidence(receipt, observations, actors, times)
    audit = p.parse(raw[folder + "surface-crossing.json"])
    replay = p.parse(raw[folder + "independent-contact-replay.json"])
    surface = validate_audit(audit, replay, model_raw, doc, binary, receipt)
    media = validate_media(raw, package, receipt, ffmpeg, ffprobe)
    rights = raw[package["assets"]["rights"]["path"]].decode()
    p.require(all(notice in rights for actor in actors for notice in sources["cases"][actor["case_id"]]["notices"]),
              "complete original source notices retained")
    prov = package["provenance"]
    p.require(prov["repository"] == REPOSITORY and prov["producer_head"] == entry["producer_head"]
              and str(prov["producer_run_id"]) == str(entry["producer_run_id"])
              and prov["source_revision"] == receipt["source_parent"]
              and prov["source_input_archive_sha256"] == sources["lock"]["sha256"]
              and prov["source_input_release"] == sources["lock"]
              and prov["source_notices"] == package["assets"]["rights"], "catalog exact source provenance")
    return {"id": package["id"], "original_qualification": copy.deepcopy(package["qualification"]),
            "technique": receipt["technique"], "model_inventory": inventory,
            "source_identity": proofs, "native_transport": native, "surface_crossing": surface,
            "media_decode": media}, receipt, used


def unchanged_qualification(normalized, original):
    p.require({a["id"]: a["qualification"] for a in normalized["packages"]}
              == {a["id"]: a["qualification"] for a in original["packages"]},
              "producer qualification states were altered")


def normalize(entry, source, out, sources, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    raw = read_archive(source, entry["archive_bytes"], entry["archive_sha256"])
    original, batch, group = validate_provider(entry, raw, sources)
    catalog, used, reports = copy.deepcopy(original), {"catalog.json"}, []
    root_media = p.parse(raw["media-verification.json"])
    p.require(len(root_media) == len(original["packages"])
              and {r["activity"] for r in root_media} == set(GROUPS[group]["activities"]), "complete root media evidence")
    for package in catalog["packages"]:
        report, receipt, referenced = validate_package(package, raw, entry, group, sources, ffmpeg, ffprobe)
        used |= referenced
        activity = receipt["id"]
        batch_row = next(x for x in batch["clips"] if x["id"] == activity)
        p.require(all(batch_row[k] == receipt[k] for k in ("transport", "contact", "worst_transport_error_m")),
                  "original batch dispositions agree")
        p.require(next(x for x in root_media if x["activity"] == activity)
                  == {"activity": activity, **p.parse(raw[activity + "/media-verification.json"])}, "root/package media consistency")
        package["producer_model_inventory"] = package["model_inventory"]
        package["model_inventory"] = report["model_inventory"]
        package["source_identity"] = {"status": "PASS_EXACT_ORIGINAL_ACCESSORS_AND_RIG",
                                       "source_input_archive_sha256": sources["lock"]["sha256"],
                                       "actors": report["source_identity"]}
        package["provenance"].update(artifact_id=entry["artifact_id"], provider_artifact=entry["artifact_id"],
                                      artifact_bytes=entry["archive_bytes"], artifact_sha256=entry["archive_sha256"],
                                      artifact_run_id=entry["producer_run_id"], artifact_producer_head=entry["producer_head"])
        package["group"] = GROUPS[group]["title"]
        package["clips"][0]["poster"] = package["assets"]["poster"]
        package["technique_disposition"] = receipt["technique"]
        package["notes"].append("Technique NOT_ACCEPTED. Surface crossings are triangle-pair counts, not penetration depth. Approach studies do not establish grip or completed physical contact.")
        evidence = []
        for name in sorted(raw):
            if name.startswith(activity + "/") and name not in used:
                evidence.append(ref(name, raw[name], EVIDENCE_TITLES.get(Path(name).name, Path(name).name)))
                used.add(name)
        package["assets"]["evidence"] = evidence
        package["measured_limits"] = {
            "source_receipt": package["assets"]["receipt"],
            "scope": "Recorded kinematic and sampled surface diagnostics; contact, technique, realism and physics are unaccepted. These are not material or physiological tolerances.",
            "metrics": receipt["metrics"], "technique": receipt["technique"],
            "surface_crossing_evidence": ref(activity + "/surface-crossing.json", raw[activity + "/surface-crossing.json"]),
            "surface_crossing_summary": report["surface_crossing"]["summary"],
        }
        reports.append(report)
    aliases = {name: "producer-catalog.json" if name == "catalog.json" else name for name in raw}
    catalog["evidence"] = [ref(aliases[name], raw[name], EVIDENCE_TITLES.get(aliases[name], aliases[name]))
                           for name in sorted(raw) if aliases[name] not in used]
    unchanged_qualification(catalog, original)
    target, data = out / entry["pack_id"], out / entry["pack_id"] / "data"
    data.mkdir(parents=True, exist_ok=False)
    preserved = []
    for name, content in raw.items():
        path = data / aliases[name]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        p.require(path.read_bytes() == content, "original provider payload changed")
        preserved.append({"original_path": name, "pack_path": aliases[name], "bytes": len(content), "sha256": p.sha(content)})
    save(data / "catalog.json", catalog)
    archive = target / (entry["pack_id"] + ".zip")
    digest, files = p.pack(data, archive)
    p.verify(archive, digest)
    lock = {"pack_id": entry["pack_id"], "repository": REPOSITORY, "tag": entry["pack_id"],
            "asset": archive.name, "sha256": digest, "files": len(files),
            "unpacked_bytes": sum(r["bytes"] for r in files.values()), "packages": len(catalog["packages"]),
            "previews": len(catalog["packages"])}
    report = {"schema": "oneirifact.r260-motion-display-intake/v1",
              "status": "PASS_EXACT_SOURCE_AND_FAILED_HELD_DISPOSITIONS_PRESERVED", "release_lock": lock,
              "input": entry, "source_input_release": sources["lock"], "preserved_original_entries": preserved,
              "original_entry_count": len(raw), "renamed_entry": {"catalog.json": "producer-catalog.json"},
              "added_entry": "catalog.json", "packages": reports,
              "budgets": {"provider_files": len(raw), "provider_unpacked_bytes": sum(map(len, raw.values())),
                          "restored_files": len(files), "restored_bytes": lock["unpacked_bytes"],
                          "maximum_restored_file_bytes": max(r["bytes"] for r in files.values()),
                          "release_archive_bytes": archive.stat().st_size},
              "scope": "Original native artifacts and source-case evidence preserved in full. Local intake verifies custody, exact source identity, dense evidence and decoded media. Native replay and surface algorithms are provider evidence, not re-executed Blender/physics acceptance here.",
              "hosting_scope": "Versioned release plus SHA-256 lock; platform-enforced release immutability is not assumed."}
    save(target / "intake-receipt.json", report)
    save(target / "release-lock.json", lock)
    print("R260_MOTION_INTAKE_PASS", json.dumps(lock), flush=True)
    return lock, report["budgets"]


def build(inputs, archives, source_inputs, out, only=None, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    spec = p.parse(inputs.read_bytes())
    p.require(spec["schema"] == "oneirifact.r260-motion-inputs/v1" and spec["repository"] == REPOSITORY,
              "R260 input schema/repository")
    p.require(spec["inputs"] and len({e["pack_id"] for e in spec["inputs"]}) == len(spec["inputs"]), "unique R260 inputs")
    for entry in spec["inputs"]:
        validate_entry(entry)
    selected = [e for e in spec["inputs"] if not only or e["pack_id"] == only]
    p.require(selected, "requested R260 pack absent")
    sources = load_sources(source_inputs)
    out.mkdir(parents=True, exist_ok=False)
    locks, budgets = [], []
    for entry in selected:
        lock, budget = normalize(entry, archives / entry["archive"], out, sources, ffmpeg, ffprobe)
        locks.append(lock)
        budgets.append({"pack_id": entry["pack_id"], **budget})
    save(out / "release-lock.json", {"schema": "oneirifact.motion-browser-releases/v1", "packs": locks})
    receipt = {"schema": "oneirifact.r260-motion-intake-batch/v1",
               "status": "PASS_FULL_PROVIDER_PRESERVATION", "input_manifest_sha256": p.digest(inputs),
               "source_input_archive_sha256": sources["lock"]["sha256"], "packs": budgets,
               "restored_files": sum(b["restored_files"] for b in budgets),
               "restored_bytes": sum(b["restored_bytes"] for b in budgets),
               "packages": sum(l["packages"] for l in locks), "previews": sum(l["previews"] for l in locks),
               "scope": "Exact full-pack addition. Website-wide admission is a separate bounded delivery check; no provider evidence was dropped."}
    save(out / "intake-receipt.json", receipt)
    print("R260_MOTION_INTAKE_COMPLETE", json.dumps(receipt), flush=True)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--archives", type=Path, required=True)
    parser.add_argument("--source-inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    args = parser.parse_args()
    build(args.inputs, args.archives, args.source_inputs, args.out, args.only, args.ffmpeg, args.ffprobe)
