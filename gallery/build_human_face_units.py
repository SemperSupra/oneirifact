"""Compile pinned, CC0 MakeHuman facial BVH data into a bounded browser table.

The input remains original source. No MakeHuman program code is redistributed.
BVH units are discrete expression primitives, not a temporal animation clip.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REVISION = "a8bc2d54ff0ac92e78ff71431b1023eda42bf482"
PINS = {
    "face-poseunits.json": "e7224f76e9610049b79e5f9e8ac2985d1e9a367333395c07537919258cb42cc3",
    "face-poseunits.bvh": "42a8e69692e30010371ee6993a6e5d3b468d35065559ec0953c936e31b8d903f",
}
THRESHOLD_DEG = 0.001


def build(source: Path, output: Path):
    raw = {name: (source / name).read_bytes() for name in PINS}
    for name, digest in PINS.items():
        assert hashlib.sha256(raw[name]).hexdigest() == digest, name
    metadata = json.loads(raw["face-poseunits.json"])
    assert metadata["license"] == "CC0" and len(metadata["framemapping"]) == 60
    hierarchy, motion = raw["face-poseunits.bvh"].decode().split("MOTION")
    bones, current = [], None
    for line in hierarchy.splitlines():
        words = line.split()
        if words and words[0] in ("ROOT", "JOINT"):
            current = words[1]
        if words and words[0] == "CHANNELS":
            channels = words[2:]
            assert channels == (["Xposition", "Yposition", "Zposition"] if not bones else []) + ["Xrotation", "Yrotation", "Zrotation"]
            bones.append((current, channels))
    lines = motion.strip().splitlines()
    assert lines[0] == "Frames: 60" and len(bones) == 163 and len(set(name for name, _ in bones)) == 163
    frames = [list(map(float, line.split())) for line in lines[2:]]
    assert len(frames) == 60 and all(len(row) == 492 and all(math.isfinite(x) for x in row) for row in frames)
    units, maximum_omitted_delta = {}, 0
    for frame_name, frame in zip(metadata["framemapping"], frames):
        rows, offset = {}, 0
        for name, channels in bones:
            n = len(channels)
            if name == "root":
                assert max(abs(x - y) for x, y in zip(frame[offset:offset+3], frames[0][offset:offset+3])) < 1e-6
            base, target = frames[0][offset+n-3:offset+n], frame[offset+n-3:offset+n]
            delta = max(abs(x - y) for x, y in zip(base, target))
            if delta >= THRESHOLD_DEG:
                rows[name] = {"rest": base, "pose": target}
            else:
                maximum_omitted_delta = max(maximum_omitted_delta, delta)
            offset += n
        units[frame_name] = rows
    assert not units["Rest"]
    receipt = {
        "schema": "oneirifact.source-facial-units/v1",
        "source_repository": "makehumancommunity/makehuman",
        "revision": REVISION,
        "source_files": {name: {"sha256": digest, "bytes": len(raw[name]), "url": f"https://raw.githubusercontent.com/makehumancommunity/makehuman/{REVISION}/makehuman/data/poseunits/{name}"} for name, digest in PINS.items()},
        "license": metadata["license"], "copyright": metadata["copyright"],
        "source_bones": len(bones), "source_channels": 492, "source_frames": len(frames),
        "source_coordinates": "Z_UP; BVH intrinsic XYZ rotations, converted to display Y_UP by (x,y,z)->(x,z,-y)",
        "rest_policy": "Source unit rotation times inverse source Rest rotation; source Rest is neutralized before local-axis conversion.",
        "noise_selection_max_euler_delta_deg": THRESHOLD_DEG,
        "maximum_omitted_euler_delta_deg": maximum_omitted_delta,
        "local_axis_conversion": "inverse(target actual inverse-bind rest rotation) * global unit rotation * target rest rotation",
        "composition": "Source frame order; each weighted quaternion multiplies on the left, then convert the result to target local rest axes.",
        "source_filename_note": "Metadata names poseunits.bvh; the actual matching upstream file is face-poseunits.bvh.",
    }
    output.write_text("/* Derived from pinned CC0 source data. Regenerate with gallery/build_human_face_units.py. */\nexport const FACE_UNIT_SOURCE=" + json.dumps(receipt, separators=(",", ":")) + ";\nexport const FACE_UNIT_ORDER=" + json.dumps(metadata["framemapping"], separators=(",", ":")) + ";\nexport const FACE_UNIT_DATA=" + json.dumps(units, separators=(",", ":")) + ";\n")
    print(json.dumps({"status": "PASS", "output": str(output), "sha256": hashlib.sha256(output.read_bytes()).hexdigest(), "bytes": output.stat().st_size, "active_bones": len(set(b for unit in units.values() for b in unit)), **receipt}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "human-face-source")
    parser.add_argument("--output", type=Path, default=ROOT.parent / "site" / "human" / "face-poseunits.js")
    args = parser.parse_args()
    build(args.source, args.output)
