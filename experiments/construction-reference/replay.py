#!/usr/bin/env python3
"""Replay admitted public programs and measure their actual exported meshes.

No graph evaluator or private compiler is present. The existing public donor
replays its preserved OpenSCAD programs. This verifier measures emitted STL
triangles and deterministic probes of the original rod's capped-cylinder source.
Sampled distances are not an exhaustive surface-error or physical-fit proof.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import subprocess
import sys


DONOR = "87c7efaed752f6d0492e71805df72c7f180b94f5"
BUILDER_BLOB = "6ce085df213c5a5b02b448726663eb46f778a6bb"
LOCK_BLOB = "c6e97a2975276c5fb74110c24930a65c3badbbf7"
PARTS = ("frame_rod", "socket_hub_0", "socket_hub_1", "socket_hub_2", "socket_hub_3")
LIMIT_M = 0.00005


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def add_scaled(a, b, scale):
    return tuple(x+scale*y for x, y in zip(a, b))


def segment_distance2(point, a, b):
    edge = sub(b, a)
    length2 = dot(edge, edge)
    scale = max(0, min(1, dot(sub(point, a), edge)/length2)) if length2 else 0
    delta = sub(point, add_scaled(a, edge, scale))
    return dot(delta, delta)


def triangle_distance2(point, triangle):
    """Closest point on a triangle from its planar projection or three edges."""
    a, b, c = triangle
    ab, ac, ap = sub(b, a), sub(c, a), sub(point, a)
    aa, bb, cc = dot(ab, ab), dot(ab, ac), dot(ac, ac)
    denominator = aa*cc - bb*bb
    if denominator > 0:
        u = (dot(ap, ab)*cc - dot(ap, ac)*bb)/denominator
        v = (dot(ap, ac)*aa - dot(ap, ab)*bb)/denominator
        if u >= 0 and v >= 0 and u+v <= 1:
            delta = sub(point, add_scaled(add_scaled(a, ab, u), ac, v))
            return max(0, dot(delta, delta))
    return min(segment_distance2(point, a, b), segment_distance2(point, b, c), segment_distance2(point, c, a))


def cylinder_distance(point, radius, half_length):
    radial = math.hypot(point[0], point[1])-radius
    axial = abs(point[2])-half_length
    return math.hypot(max(radial, 0), max(axial, 0)) + min(max(radial, axial), 0)


def mesh_source_samples(triangles):
    samples = set(p for triangle in triangles for p in triangle)
    samples.update(tuple(sum(p[i] for p in triangle)/3 for i in range(3)) for triangle in triangles)
    return sorted(samples)


def source_probes(radius, half_length):
    samples = set()
    for i in range(128):
        angle = 2*math.pi*i/128
        x, y = radius*math.cos(angle), radius*math.sin(angle)
        for fraction in (-1, -.5, 0, .5, 1):
            samples.add((x, y, half_length*fraction))
        for fraction in (.25, .5, .75):
            for z in (-half_length, half_length):
                samples.add((x*fraction, y*fraction, z))
    samples.update(((0, 0, -half_length), (0, 0, half_length)))
    return sorted(samples)


def measure_rod(triangles, radius, half_length):
    emitted = mesh_source_samples(triangles)
    probes = source_probes(radius, half_length)
    from_mesh = [(abs(cylinder_distance(p, radius, half_length)), p) for p in emitted]
    from_source = [(math.sqrt(min(triangle_distance2(p, t) for t in triangles)), p) for p in probes]
    a, b = max(from_mesh), max(from_source)
    return {"sampled_bound_m": LIMIT_M,
            "mesh_to_source_samples": len(from_mesh), "source_to_mesh_samples": len(from_source),
            "max_mesh_to_source_residual_m": a[0], "mesh_to_source_worst_point_m": a[1],
            "max_source_to_mesh_distance_m": b[0], "source_to_mesh_worst_point_m": b[1],
            "status": "PASS" if max(a[0], b[0]) <= LIMIT_M else "FAIL",
            "scope": "deterministic samples only; not a continuous Hausdorff bound"}


def controls(triangles, radius, half_length):
    triangle = ((0., 0., 0.), (1., 0., 0.), (0., 1., 0.))
    distances = [((.2, .3, 2.), 4.), ((1., 1., 0.), .5), ((-1., 0., 0.), 1.)]
    for point, expected in distances:
        require(abs(triangle_distance2(point, triangle)-expected) < 1e-12, "distance oracle control failed")
    require(abs(cylinder_distance((0, 0, 0), radius, half_length)+radius) < 1e-12, "inside-cylinder oracle failed")
    require(abs(cylinder_distance((radius, 0, 0), radius, half_length)) < 1e-12, "cylinder surface oracle failed")
    rejected = []
    for label, radial_scale, axial_offset in (("oversized_10pct", 1.1, 0), ("undersized_10pct", .9, 0), ("axial_shift_1mm", 1, .001)):
        changed = [tuple((p[0]*radial_scale, p[1]*radial_scale, p[2]+axial_offset) for p in t) for t in triangles]
        residual = max(abs(cylinder_distance(p, radius, half_length)) for p in mesh_source_samples(changed))
        require(residual > LIMIT_M, "known dimensional defect escaped the gate: " + label)
        rejected.append({"case": label, "max_mesh_to_source_residual_m": residual, "status": "EXPECTED_REJECTION"})
    return {"analytic_distance_controls": "PASS", "known_dimensional_defects": rejected}


def execute(args):
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    report = {"schema": "oneirifact.public-construction-reference/v1", "status": "RUNNING",
              "public_source_commit": args.public_source_commit, "public_donor_commit": DONOR,
              "length_unit": "m", "backend": "preserved-public-SCAD/OpenSCAD",
              "verification_script_sha256": sha(Path(__file__).read_bytes()),
              "claim_limits": "source bindings, exact decoded STL edge topology, and sampled rod source distances; no native-backend parity, whole-hub source bound, assembly collision, continuous insertion, physical fit, manufacturing or structural qualification"}
    dump(out / "reference-report.json", report)
    try:
        require(re.fullmatch(r"[0-9a-f]{40}", args.public_source_commit), "full public source SHA required")
        root = args.donor_root.resolve()
        builder = root / "build_compiled.py"
        lock_path = root / "compiled-lock.json"
        require(git_blob(builder.read_bytes()) == BUILDER_BLOB, "public donor builder bytes changed")
        require(git_blob(lock_path.read_bytes()) == LOCK_BLOB, "public donor lock bytes changed")
        module_spec = importlib.util.spec_from_file_location("admitted_public_construction_replay", builder)
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
        lock = module.verify_lock()
        bindings = {}
        for relative in ("spec.json", "assembly-plan.json", *("components/" + name + ".json" for name in PARTS)):
            current = (args.current_fixtures / relative).read_bytes()
            expected = lock["files"]["fixtures/rod_hub_frame/" + relative]
            require(sha(current) == expected, "current public source differs from admitted donor: " + relative)
            bindings[relative] = sha(current)
        report["current_fixture_bindings"] = bindings
        report["donor_lock_sha256"] = sha(lock_path.read_bytes())
        report["donor_builder_sha256"] = sha(builder.read_bytes())
        command = [sys.executable, str(builder), "--case", "rod_hub_frame", "--no-render",
                   "--openscad", args.openscad, "--output", str(out / "replay")]
        process = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=240)
        (out / "replay.stdout").write_bytes(process.stdout)
        (out / "replay.stderr").write_bytes(process.stderr)
        report["replay_exit_code"] = process.returncode
        require(process.returncode == 0, "public donor replay failed; see retained logs")
        replay = json.loads((out / "replay" / "replay-receipt.json").read_bytes())
        require(replay["source_lock"] == replay["regenerated_source"] == "PASS", "donor source verification did not pass")
        report["parts"] = replay["parts"]
        require({p["definition_id"] for p in report["parts"]} == set(PARTS) and len(report["parts"]) == len(PARTS), "part inventory mismatch")
        rod = module.read_binary_stl(out / "replay" / "rod_hub_frame" / "parts" / "frame_rod.stl")
        component = json.loads((args.current_fixtures / "components" / "frame_rod.json").read_bytes())
        features = component["graph"]["features"]
        require(len(features) == 2 and features[0]["op"] == "cylinder" and features[1]["op"] == "scale", "source-cylinder form changed")
        scale = features[1]["params"]["factor"]
        radius = features[0]["params"]["radius"]*scale
        half_length = features[0]["params"]["height"]*scale/2
        report["declared_rod_source_m"] = {"radius": radius, "length": 2*half_length}
        report["controls"] = controls(rod, radius, half_length)
        report["rod_sampled_fidelity"] = measure_rod(rod, radius, half_length)
        require(report["rod_sampled_fidelity"]["status"] == "PASS", "sampled rod source fidelity failed")
        report["replay_receipt_sha256"] = sha((out / "replay" / "replay-receipt.json").read_bytes())
        report["status"] = "PASS"
    except Exception as error:
        report["status"] = "FAIL"
        report["error"] = f"{type(error).__name__}: {error}"
        dump(out / "reference-report.json", report)
        raise
    dump(out / "reference-report.json", report)
    print(json.dumps({"status": report["status"], "part_count": len(report["parts"]),
                      "rod_sampled_fidelity": report["rod_sampled_fidelity"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--donor-root", type=Path, required=True)
    parser.add_argument("--current-fixtures", type=Path, required=True)
    parser.add_argument("--public-source-commit", required=True)
    parser.add_argument("--openscad", default="openscad")
    parser.add_argument("--output", type=Path, required=True)
    execute(parser.parse_args())
