"""Finite, source-pinned R255 replay pilot. No queue service or shell jobs."""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

BASE = "e4692bc44eefa5e165c3526f4a73702bc6ee49d5"
INPUT_SHA = "e369da7f5e2f10de8b0117ea8e8cbc4b700a00dfad0a784f713afba5df496e4f"
GROUPS = {
    "support-events": ("slip_fall", "trip_fall", "backward_fall", "stiletto_heel_break"),
    "acrobatics-combat": ("somersault", "cartwheel", "karate_sequence", "judo_partner_throw", "wrestling_partner_takedown"),
    "exercise-dance": ("push_up", "sit_up", "dance_steps", "diagnostic_poses"),
}
SCHEMA = "oneirifact.blender-finite-batch/v1"
MAX_BYTES = 2 * 1024**3


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    os.replace(tmp, path)


def manifest(value):
    require(isinstance(value, dict) and set(value) == {"schema", "source_base", "max_seconds", "trials"}, "manifest fields")
    require(value["schema"] == SCHEMA and value["source_base"] == BASE, "manifest identity")
    require(type(value["max_seconds"]) is int and 1 <= value["max_seconds"] <= 1500, "batch budget")
    trials = value["trials"]
    require(isinstance(trials, list) and 1 <= len(trials) <= 6, "finite trial count")
    ids = set()
    for t in trials:
        require(isinstance(t, dict) and set(t) == {"id", "group", "mode", "max_seconds"}, "trial fields")
        require(isinstance(t["id"], str) and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", t["id"]) and t["id"] not in ids, "trial id")
        require(isinstance(t["group"], str) and t["group"] in GROUPS and t["mode"] in ("warm", "cold"), "unsupported group or mode")
        require(type(t["max_seconds"]) is int and 1 <= t["max_seconds"] <= value["max_seconds"], "trial budget")
        ids.add(t["id"])
    require(sum(t["max_seconds"] for t in trials) <= value["max_seconds"], "aggregate budget")
    return value


def source_check(source, head):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(source), *args], text=True).strip()
    require(re.fullmatch(r"[0-9a-f]{40}", head) and git("rev-parse", "HEAD") == head, "source head")
    require(not git("status", "--porcelain", "--untracked-files=all", "--", "experiments/r255"), "dirty producer")
    require(not git("diff", "--name-only", BASE, head, "--", "experiments/r255"), "producer drift")


def verify_inputs(root, restore, pins=None):
    root = Path(root)
    r = read(restore)
    require(r["status"] == "PASS_EXACT_ORIGINAL_ENTRIES" and r["source_release"]["sha256"] == INPUT_SHA, "input restore pin")
    current = (digest(root / "source-input-manifest.json"), digest(restore))
    require(pins is None or current == pins, "input manifest or restore changed")
    m = read(root / "source-input-manifest.json")
    expected = {"source-input-manifest.json"}
    for item in m["files"]:
        p = root / item["path"]
        require(not Path(item["path"]).is_absolute() and ".." not in Path(item["path"]).parts, "input path")
        require(p.is_file() and not p.is_symlink() and p.stat().st_size == item["bytes"] and digest(p) == item["sha256"], "input changed")
        require(item["path"] not in expected, "duplicate input path")
        expected.add(item["path"])
    require({p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} == expected, "input inventory changed")
    require(not any(p.is_symlink() for p in root.rglob("*")), "input symlink")
    return current


def space_ok(root):
    return shutil.disk_usage(root).free >= 512 * 1024**2 and sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) <= MAX_BYTES


def run(command, log, deadline, env):
    """One process group, no shell or retry; Linux time(1) receipt."""
    remain = deadline - time.monotonic()
    if remain <= 0:
        return {"status": "DEADLINE", "elapsed_s": 0}
    start = time.monotonic()
    metrics = log.with_suffix(".time.txt")
    with log.open("xb") as output:
        p = subprocess.Popen(["/usr/bin/time", "-v", "-o", str(metrics), *map(str, command)], stdout=output, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        try:
            code = p.wait(timeout=remain)
            status = "PASS" if code == 0 else "FAIL"
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            code = p.wait()
            status = "TIMEOUT"
    rss = None
    if metrics.exists():
        match = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", metrics.read_text())
        if match:
            rss = int(match[1])
    return {"status": status, "exit_code": code, "elapsed_s": time.monotonic() - start, "peak_rss_kib": rss}


def check_stage(stage, group, clips, head, run_id):
    batch = read(stage / "batch-receipt.json")
    require(batch["group"] == group and batch["head"] == head and batch["run_id"] == run_id, "batch identity")
    require([c["id"] for c in batch["clips"]] == list(clips), "batch clip order")
    require({p.parent.name for p in stage.glob("*/receipt.json")} == set(clips), "stage inventory")
    require(not any(p.is_symlink() for p in stage.rglob("*")), "stage symlink")
    for clip in clips:
        r = read(stage / clip / "receipt.json")
        require(r["id"] == clip and r["group"] == group and r["source_head_commit"] == head and r["run_id"] == run_id and r["transport"] == "PASS", "clip identity or transport")
        require(all((stage / clip / n).is_file() and (stage / clip / n).stat().st_size > 0 for n in ("motion.glb", "motion.blend")), "missing native outputs")


def treatment(t, source, blender, inputs, restore, root, py, head, deadline, env):
    ext = source / "experiments/r255/extensions"
    dest = root / t["id"]
    dest.mkdir()
    products = dest / "products"
    products.mkdir()
    attempts = dest / "attempts"
    attempts.mkdir()
    clips = GROUPS[t["group"]]
    units = [("group", clips)] if t["mode"] == "warm" else [(c, (c,)) for c in clips]
    limit = min(deadline, time.monotonic() + t["max_seconds"])
    rows = []
    receipt = {"id": t["id"], "group": t["group"], "mode": t["mode"], "status": "INCOMPLETE", "attempts": rows, "comparison": None, "packaging": None}
    write(dest / "trial.json", receipt)
    for label, expected in units:
        attempt = attempts / label
        attempt.mkdir()
        stage = attempt / "output"
        row = {"id": label, "expected": list(expected)}
        rows.append(row)
        if not space_ok(root):
            row["status"] = "SCRATCH_LIMIT"
        else:
            command = [blender, "-b", "--factory-startup", "--threads", "2", "--python-exit-code", "1", "--python", ext / "produce.py", "--", inputs, stage, t["group"]]
            if t["mode"] == "cold":
                command.append("--only=" + label)
            row.update(run(command, attempt / "producer.log", limit, env))
            if row["status"] == "PASS":
                try:
                    check_stage(stage, t["group"], expected, head, env.get("GITHUB_RUN_ID"))
                    require(space_ok(root), "scratch limit after producer")
                    for c in expected:
                        (stage / c).rename(products / c)
                except (ValueError, KeyError, OSError, TypeError) as e:
                    row.update(status="INVALID_OUTPUT", error=str(e))
        write(dest / "trial.json", receipt)
    if all(r["status"] == "PASS" for r in rows) and {p.name for p in products.iterdir()} == set(clips):
        shutil.copyfile(restore, products / "source-input-restore-receipt.json")
        receipt["comparison"] = run([sys.executable, ext / "compare_replay.py", products, t["group"]], dest / "compare.log", limit, env)
        if receipt["comparison"]["status"] == "PASS" and space_ok(root):
            env = dict(env, R255_PACK_REVISION="pilot-" + t["id"] + "-" + env.get("GITHUB_RUN_ID", "local") + "-" + env.get("GITHUB_RUN_ATTEMPT", "1"))
            receipt["packaging"] = run([py, ext / "package.py", products, inputs, t["group"]], dest / "package.log", limit, env)
            if receipt["packaging"]["status"] == "PASS" and space_ok(root):
                receipt["status"] = "PASS_REPLAY_ONLY"
    write(dest / "trial.json", receipt)
    return receipt


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "source", "blender", "inputs", "restore", "out", "package-python"):
        ap.add_argument("--" + name, type=Path, required=True)
    a = ap.parse_args()
    require(sys.platform.startswith("linux"), "Linux pilot only")
    a.source, a.blender, a.inputs, a.restore, a.out = (p.resolve() for p in (a.source, a.blender, a.inputs, a.restore, a.out))
    a.package_python = a.package_python.absolute()  # preserve venv launcher, not resolved system Python
    head = os.environ.get("SOURCE_HEAD_SHA", "")
    m = manifest(read(a.manifest))
    source_check(a.source, head)
    require(a.blender.is_file() and a.package_python.is_file(), "missing executable")
    pins = verify_inputs(a.inputs, a.restore)
    a.out.mkdir()
    deadline = time.monotonic() + m["max_seconds"]
    env = dict(os.environ, LC_ALL="C", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1")
    result = {"schema": SCHEMA, "head": head, "manifest_sha256": digest(a.manifest), "input_sha256": INPUT_SHA, "blender_sha256": digest(a.blender), "status": "INCOMPLETE", "trials": []}
    write(a.out / "batch.json", result)
    for t in m["trials"]:
        source_check(a.source, head)
        verify_inputs(a.inputs, a.restore, pins)
        result["trials"].append(treatment(t, a.source, a.blender, a.inputs, a.restore, a.out, a.package_python, head, deadline, env))
        write(a.out / "batch.json", result)
    source_check(a.source, head)
    verify_inputs(a.inputs, a.restore, pins)
    result["status"] = "PASS_REPLAY_ONLY" if all(t["status"] == "PASS_REPLAY_ONLY" for t in result["trials"]) else "FAIL_OR_INCOMPLETE"
    write(a.out / "batch.json", result)
    return 0 if result["status"] == "PASS_REPLAY_ONLY" else 1


if __name__ == "__main__":
    sys.exit(main())
