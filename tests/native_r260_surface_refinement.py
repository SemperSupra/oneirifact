"""Actual source triangle counterexamples before/after two bounded pose repairs.

Blender invocation: --background --python this.py -- INPUTS OUTPUT [--case=...]
This witnesses mesh crossings and source support patches. It never grants
contact, soft-tissue, exercise safety or hydrodynamic acceptance.
"""
import copy
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/r260"))
import technique_runtime
from technique_runtime import Actor
from motion_technique import sample, curve, PERIOD
from contact_audit import GLB, triangle_regions, audit_pair, EPSILON_M


def prior_frame(meta, activity, time_s):
    """Exact superseded pose formulas; no source mesh or skin edits."""
    frame = sample(meta, activity, time_s)
    if activity == "push_up_fists":
        for side in ("L", "R"):
            flat = np.asarray(meta["finger_flat_angles_rad"][side])
            angles = flat + np.radians([90., 80., 35.])
            angles[0] = flat[0] + np.radians([25., 40., 25.])
            frame["finger_angles_rad"][side] = angles
            frame["finger_spread_rad"][side] = np.array([
                .85 * meta["hand_frames"][side]["thumb_adduction_rad"], 0., 0., 0., 0.])
    elif activity == "swimming_breaststroke":
        hip = np.asarray(meta["hip_center_m"])
        for side, sign in (("L", 1), ("R", -1)):
            length = meta["arm_lengths_m"][side]
            inward = -(abs(np.asarray(meta["shoulders_m"][side])[0] - hip[0]) / length - .035)
            reach = math.sqrt(.994**2 - inward**2 - .015**2)
            points = [(0., [inward, reach, .015]), (.16, [.40, .72, .09]),
                      (.31, [.40, .22, .28]), (.43, [inward, .12, .22]),
                      (.57, [inward, .72, .04]), (.68, [inward, reach, .015]),
                      (1., [inward, reach, .015])]
            offset = curve(frame["cycle_phase"], points)
            offset[0] *= sign
            if np.linalg.norm(offset) > .995:
                offset *= .995 / np.linalg.norm(offset)
            frame["wrist_offsets_body_m"][side] = offset * length
    return frame


def targeted(activity, regions):
    if activity == "push_up_fists":
        return sum(v for key, v in regions.items() if key in ("hand.L / hand.L", "hand.R / hand.R"))
    return sum(v for key, v in regions.items()
               if "hand.L" in key and "hand.R" in key
               or "arm.L" in key and "arm.R" in key
               or "head/" in key and ("hand." in key or "arm." in key))


def main():
    args = sys.argv[sys.argv.index("--")+1:]
    inputs, out = Path(args[0]), Path(args[1])
    out.mkdir(parents=True, exist_ok=True)
    cases = [v.split("=", 1)[1] for v in args if v.startswith("--case=")]
    cases = cases or ["female185flat", "female155flat", "male155flat"]
    # Include independent phases between the original nine public samples,
    # plus both in-sweep/recovery curve knots. No joint-target proxy is used.
    phases = sorted(set([i/16 for i in range(17)] + [.43, .57, .68]))
    report = {
        "schema": "oneirifact.r260.actual-surface-refinement/v1",
        "blender_version": bpy.app.version_string,
        "qualification": "CANONICAL_NATIVE" if bpy.app.version[:3] == (5, 2, 4) else "LOCAL_PREFLIGHT_ONLY",
        "source_code_sha256": hashlib.sha256((ROOT / "experiments/r260/motion_technique.py").read_bytes()).hexdigest(),
        "test_code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "scope": "Original complete source surface, actual evaluated native geometry and strict triangle crossings. Source influence regions are not tissue identity. Physics, contact, complete fist closure and tissue realism remain unaccepted.",
        "activities": [], "failures": [],
    }
    for case in cases:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        actor = Actor(inputs / case, "actor-a", (.24, .5, .6))
        revised_meta = copy.deepcopy(actor.meta)
        # Recompute the old support patch with the exact old digit pose using
        # the unchanged source-surface calibration, not today's new wrist Y.
        saved_sampler = technique_runtime.sample
        technique_runtime.sample = prior_frame
        try:
            actor._calibrate_supports()
            original_meta = copy.deepcopy(actor.meta)
        finally:
            technique_runtime.sample = saved_sampler
            actor.meta = revised_meta
        model = GLB(inputs / case / "bound-source.glb")
        mesh = model.meshes[0]
        mesh["regions"] = triangle_regions(mesh)
        for activity in ("push_up_fists", "swimming_breaststroke"):
            result = {"case": case, "activity": activity, "source_bind_sha256": actor.meta["source_bind_sha256"],
                      "phases": phases, "variants": {}, "status": "HOLD_REMAINING_SOURCE_SURFACE_FAILURES"}
            for label, sampler, metadata in (("before", prior_frame, original_meta), ("after", sample, revised_meta)):
                actor.meta = metadata
                rows = []
                for phase in phases:
                    frame = sampler(metadata, activity, phase * PERIOD[activity])
                    actor.stage(frame)
                    observed = actor.arms(record=False)
                    positions = actor.geometry()[:, [0, 2, 1]] * [1, 1, -1]
                    assert len(positions) == 13380 and np.isfinite(positions).all()
                    tree = BVHTree.FromPolygons(positions.tolist(), mesh["triangles"].tolist(),
                                               all_triangles=True, epsilon=EPSILON_M)
                    measured = audit_pair(mesh, mesh, positions, positions, tree, tree, True, EPSILON_M, 8)
                    count = targeted(activity, measured["source_region_crossing_counts"])
                    rows.append({"phase": phase, "time_s": phase * PERIOD[activity],
                                 "targeted_crossing_pairs": count, "surface": measured,
                                 "actual_hand_regions": {s: observed["hands"][s]["regions"] for s in ("L", "R")},
                                 "whole_skin_min_y_m": observed["whole_skin_min_y_m"],
                                 "maximum_joint_target_error_m": max(observed["target_errors_m"].values())})
                result["variants"][label] = {
                    "targeted_crossing_pairs": sum(r["targeted_crossing_pairs"] for r in rows),
                    "all_source_self_crossing_pairs": sum(len(r["surface"]["proper_crossing_triangle_pairs"]) for r in rows),
                    "samples": rows,
                }
                print("R260_SURFACE_VARIANT", json.dumps({"case": case, "activity": activity, "variant": label,
                      "targeted_crossings": result["variants"][label]["targeted_crossing_pairs"]}), flush=True)
            before, after = result["variants"]["before"], result["variants"]["after"]
            if before["targeted_crossing_pairs"] == 0:
                report["failures"].append([case, activity, "superseded counterexample was not reproduced"])
            if activity == "swimming_breaststroke" and after["targeted_crossing_pairs"]:
                report["failures"].append([case, activity, "targeted opposing-hand/head crossings remain"])
            if activity == "push_up_fists":
                if after["targeted_crossing_pairs"] >= .3 * before["targeted_crossing_pairs"]:
                    report["failures"].append([case, activity, "large same-hand crossing reduction not reproduced"])
                for row in after["samples"]:
                    for side, regions in row["actual_hand_regions"].items():
                        if regions["knuckles"]["min_y_m"] > .008:
                            report["failures"].append([case, activity, row["phase"], side, "actual knuckle support region lost"])
                    if row["whole_skin_min_y_m"] < -.003:
                        report["failures"].append([case, activity, row["phase"], "source surface crosses support plane"])
            report["activities"].append(result)
    report["status"] = "PASS_BOUNDED_REDUCTION_WITH_REMAINING_FAILURES_HELD" if not report["failures"] else "FAIL_BOUNDED_REFINEMENT"
    (out / "surface-refinement.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print("R260_SURFACE_FINAL", json.dumps({"status": report["status"], "failures": report["failures"]}), flush=True)
    assert not report["failures"], "Actual source surface refinement failed; original and candidate evidence retained"


if __name__ == "__main__":
    main()
