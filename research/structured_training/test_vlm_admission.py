#!/usr/bin/env python3
"""Admission regressions for original synthetic dataset and pinned model identity."""
import copy, json, tempfile, unittest
from pathlib import Path
from train import canonical, export_dataset, sha, split_data
from vlm_sft import rows, verify_model

class Admission(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"data"
        export_dataset(self.root,*split_data(37,(3,2,2)))
        self.manifest=self.root/"manifest.json"
        self.original=json.loads(self.manifest.read_bytes())
    def pin(self):
        return sha(self.manifest.read_bytes())
    def replace(self, obj):
        self.manifest.write_text(json.dumps(obj))
    def test_valid(self):
        d=rows(self.root,self.pin())
        self.assertEqual([len(d[s]) for s in ("train","valid","test")],[3,2,2])
    def test_manifest_pin(self):
        pin=self.pin(); self.replace(self.original)
        with self.assertRaisesRegex(ValueError,"manifest pin"): rows(self.root,pin)
    def test_count_type(self):
        for val in (True,3.0,2):
            with self.subTest(val=val):
                m=copy.deepcopy(self.original);m["splits"]["train"]["count"]=val;self.replace(m)
                with self.assertRaises(ValueError):rows(self.root,self.pin())
    def test_reordered_programs(self):
        p=self.root/"train.jsonl";p.write_bytes(b"\n".join(reversed(p.read_bytes().splitlines()))+b"\n")
        m=copy.deepcopy(self.original);m["files"][p.name]=sha(p.read_bytes());self.replace(m)
        with self.assertRaisesRegex(ValueError,"split identity"):rows(self.root,self.pin())
    def test_missing_extra_split(self):
        for extra in (False,True):
            with self.subTest(extra=extra):
                m=copy.deepcopy(self.original)
                if extra:m["splits"]["extra"]=m["splits"]["test"]
                else:del m["splits"]["test"]
                self.replace(m)
                with self.assertRaisesRegex(ValueError,"dataset contract"):rows(self.root,self.pin())
    def test_image_snapshot(self):
        r=rows(self.root,self.pin())["train"][0];before=r["_image_bytes"]
        (self.root/r["image"]).write_bytes(b"changed")
        self.assertEqual(sha(before),r["image_sha256"])
        with self.assertRaisesRegex(ValueError,"image integrity"):rows(self.root,self.pin())
    def test_forged_png_and_receipt(self):
        p=self.root/"train.jsonl"; rr=[json.loads(l) for l in p.read_bytes().splitlines()]
        im=self.root/rr[0]["image"];im.write_bytes((self.root/rr[1]["image"]).read_bytes())
        rr[0]["image_sha256"]=sha(im.read_bytes())
        p.write_text("".join(canonical(r)+"\n" for r in rr))
        m=copy.deepcopy(self.original);m["files"][p.name]=sha(p.read_bytes());self.replace(m)
        with self.assertRaisesRegex(ValueError,"image/program mismatch"):rows(self.root,self.pin())
    def test_self_consistent_wrong_model_manifest(self):
        root=Path(self.tmp.name)/"candidate";root.mkdir()
        m={"schema":"maf-vlm-candidate/v1","state":"candidate-unapproved","repository":"wrong"}
        m["content_manifest_sha256"]=sha(canonical(m).encode())
        (root/"manifest.json").write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,"model manifest pin"):verify_model(root)

if __name__=="__main__":unittest.main()
