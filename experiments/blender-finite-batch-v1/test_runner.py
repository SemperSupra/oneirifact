import copy
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
import runner as r

HERE = Path(__file__).parent
FAKE = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[sys.argv.index("--")+1:]
root=Path(args[1]); group=args[2]
clips=["slip_fall","trip_fall","backward_fall","stiletto_heel_break"]
if len(args)>3: clips=[args[3].split("=")[1]]
root.mkdir()
for clip in clips:
    if clip==os.environ.get("FAKE_FAIL"): sys.exit(3)
    p=root/clip; p.mkdir()
    row={"id":clip,"group":group,"source_head_commit":os.environ["SOURCE_HEAD_SHA"],"run_id":os.environ.get("GITHUB_RUN_ID"),"transport":"PASS"}
    (p/"receipt.json").write_text(json.dumps(row))
    (p/"motion.glb").write_bytes(b"mock glb")
    (p/"motion.blend").write_bytes(b"mock blend")
(root/"batch-receipt.json").write_text(json.dumps({"group":group,"head":os.environ["SOURCE_HEAD_SHA"],"run_id":os.environ.get("GITHUB_RUN_ID"),"clips":[{"id":c} for c in clips]}))
'''

class TestBatch(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.m = r.read(HERE / "manifest.json")
        self.env = dict(os.environ, SOURCE_HEAD_SHA=r.BASE, LC_ALL="C", GITHUB_RUN_ID="fixture", GITHUB_RUN_ATTEMPT="1")
        self.env.pop("FAKE_FAIL", None)

    def test_manifest(self):
        self.assertEqual(len(r.manifest(self.m)["trials"]), 3)

    def test_bad_manifest(self):
        for k, v in [("schema", "bad"), ("source_base", "bad"), ("max_seconds", True), ("max_seconds", 2000), ("max_seconds", 500), ("trials", [])]:
            with self.subTest(k=k, v=v), self.assertRaises(ValueError):
                r.manifest(dict(self.m, **{k: v}))
        for k, v in [("id", "../bad"), ("group", "arbitrary"), ("group", []), ("mode", "shell"), ("max_seconds", True), ("max_seconds", 0), ("command", "anything")]:
            with self.subTest(k=k, v=v), self.assertRaises(ValueError):
                m = copy.deepcopy(self.m); m["trials"][0][k] = v; r.manifest(m)
        m = copy.deepcopy(self.m); m["trials"][1]["id"] = m["trials"][0]["id"]
        with self.assertRaises(ValueError): r.manifest(m)

    def test_process_pass_failure_deadline_timeout(self):
        for label, script, budget, state in [("pass", "print('ok')", 2, "PASS"), ("fail", "raise SystemExit(3)", 2, "FAIL"), ("timeout", "import time;time.sleep(30)", .15, "TIMEOUT"), ("deadline", "raise SystemExit(99)", -1, "DEADLINE")]:
            with self.subTest(label=label):
                log = self.root / (label + ".log")
                result = r.run([sys.executable, "-c", script], log, time.monotonic() + budget, self.env)
                self.assertEqual(result["status"], state)
                if state == "DEADLINE": self.assertFalse(log.exists())
                else: self.assertTrue(log.exists())

    def test_input_pin_and_inventory(self):
        inp = self.root / "input"; inp.mkdir(); f = inp / "data"; f.write_bytes(b"abc")
        r.write(inp / "source-input-manifest.json", {"files":[{"path":"data","bytes":3,"sha256":r.digest(f)}]})
        receipt = self.root / "restore.json"
        r.write(receipt, {"status":"PASS_EXACT_ORIGINAL_ENTRIES","source_release":{"sha256":r.INPUT_SHA}})
        pins = r.verify_inputs(inp, receipt)
        self.assertEqual(r.verify_inputs(inp, receipt, pins), pins)
        f.write_bytes(b"xyz")
        with self.assertRaises(ValueError): r.verify_inputs(inp, receipt, pins)
        r.write(inp / "source-input-manifest.json", {"files":[{"path":"data","bytes":3,"sha256":r.digest(f)}]})
        with self.assertRaises(ValueError): r.verify_inputs(inp, receipt, pins)

    def fixtures(self):
        src = self.root / "repo"; ext = src / "experiments/r255/extensions"; ext.mkdir(parents=True)
        fake = self.root / "blender"; fake.write_text(FAKE); fake.chmod(0o700)
        (ext / "produce.py").write_text("# mock producer\n")
        (ext / "compare_replay.py").write_text("import sys\nfrom pathlib import Path\nassert len(list(Path(sys.argv[1]).glob('*/receipt.json')))==4\n")
        (ext / "package.py").write_text("import sys\nfrom pathlib import Path\n(Path(sys.argv[1])/'producer-manifest.json').write_text('{}')\n")
        restore = self.root / "restore.json"; restore.write_text("{}")
        return src, fake, restore

    def test_warm_and_cold_and_partial_failure(self):
        src, fake, restore = self.fixtures()
        for i, t in enumerate(r.manifest(self.m)["trials"]):
            row = r.treatment(t, src, fake, self.root, restore, self.root, sys.executable, r.BASE, time.monotonic()+10, self.env)
            self.assertEqual(row["status"], "PASS_REPLAY_ONLY")
            self.assertEqual(len(row["attempts"]), 4 if t["mode"] == "cold" else 1)
            self.assertTrue((self.root/t["id"]/"products/producer-manifest.json").exists())
        t = dict(self.m["trials"][1], id="partial")
        row = r.treatment(t, src, fake, self.root, restore, self.root, sys.executable, r.BASE, time.monotonic()+10, dict(self.env, FAKE_FAIL="trip_fall"))
        self.assertEqual(row["status"], "INCOMPLETE")
        self.assertEqual([x["status"] for x in row["attempts"]], ["PASS", "FAIL", "PASS", "PASS"])
        self.assertIsNone(row["comparison"])
        self.assertTrue((self.root/"partial/trial.json").exists())
        with self.assertRaises(FileExistsError): r.treatment(t, src, fake, self.root, restore, self.root, sys.executable, r.BASE, time.monotonic()+10, self.env)

    def test_stage_rejects_stale_or_incomplete(self):
        src, fake, restore = self.fixtures(); out = self.root / "stage"
        result = r.run([fake, "--", self.root, out, "support-events", "--only=slip_fall"], self.root / "stage.log", time.monotonic()+5, self.env)
        self.assertEqual(result["status"], "PASS")
        r.check_stage(out, "support-events", ("slip_fall",), r.BASE, "fixture")
        for group, clips, head, run_id in [("exercise-dance", ("slip_fall",), r.BASE, "fixture"), ("support-events", ("trip_fall",), r.BASE, "fixture"), ("support-events", ("slip_fall",), "0"*40, "fixture"), ("support-events", ("slip_fall",), r.BASE, "old")]:
            with self.assertRaises(ValueError): r.check_stage(out, group, clips, head, run_id)
        (out/"slip_fall/motion.glb").unlink()
        with self.assertRaises(ValueError): r.check_stage(out, "support-events", ("slip_fall",), r.BASE, "fixture")

if __name__ == "__main__": unittest.main(verbosity=2)
