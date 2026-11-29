"""Corruption controls for the R260 exact-source intake.

Small contract checks always run. Set R260_INTAKE_INPUTS, R260_INTAKE_ARCHIVES
and R260_SOURCE_INPUTS to enable controls against actual canonical artifacts.
No native inputs are downloaded or modified by this test.
"""
import copy
import io
import os
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

import build_r260_motion_packs as intake
import motion_pack as p
from build_motion_pack import glb


class SmallContractTests(unittest.TestCase):
    def test_logical_accessor_bytes_ignore_only_stride_padding(self):
        doc = {"accessors": [{"bufferView": 0, "componentType": 5126, "type": "SCALAR", "count": 2}],
               "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 8}]}
        packed = struct.pack("<2f", 1, 2)
        expected = intake.accessor_signature(doc, packed, 0)
        padded = copy.deepcopy(doc)
        padded["bufferViews"][0].update(byteStride=8, byteLength=16)
        self.assertEqual(expected, intake.accessor_signature(padded, struct.pack("<4f", 1, 99, 2, 98), 0))
        self.assertNotEqual(expected, intake.accessor_signature(doc, struct.pack("<2f", 1, 3), 0))

    def test_accessor_bounds_reject_truncation(self):
        doc = {"accessors": [{"bufferView": 0, "componentType": 5126, "type": "VEC3", "count": 2}],
               "bufferViews": [{"buffer": 0, "byteLength": 12}]}
        with self.assertRaisesRegex(ValueError, "bounds"):
            intake.accessor_signature(doc, bytes(12), 0)

    def test_paths_preserve_uppercase_notices_but_reject_traversal(self):
        self.assertTrue(intake.source_safe("female185flat/LICENSE.ASSETS.md"))
        for path in ("../outside", "/absolute", "a/../../b", "a\\b", "a//b", "a/./b"):
            self.assertFalse(intake.source_safe(path))

    def test_unknown_group_and_old_v2_pack_rejected(self):
        for pack in ("r260-technique-exercise-v2", "r255-exercise-dance-v2", "r260-other-v1"):
            with self.assertRaisesRegex(ValueError, "explicit R260"):
                intake.validate_entry({"pack_id": pack})

    def test_duplicate_zip_path_rejected_even_with_exact_transport_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "duplicate.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("same.json", b"first")
                archive.writestr("same.json", b"second")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                intake.read_archive(path, path.stat().st_size, p.digest(path))

    def test_missing_inner_entry_rejected(self):
        with self.assertRaisesRegex(ValueError, "complete file inventory"):
            intake.exact_inventory({"file.json": b"{}"}, [], set())


ENVIRONMENT = ("R260_INTAKE_INPUTS", "R260_INTAKE_ARCHIVES", "R260_SOURCE_INPUTS")


@unittest.skipUnless(all(os.environ.get(key) for key in ENVIRONMENT), "actual canonical intake paths not configured")
class CanonicalArtifactCorruptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = p.parse(Path(os.environ["R260_INTAKE_INPUTS"]).read_bytes())
        cls.sources = intake.load_sources(Path(os.environ["R260_SOURCE_INPUTS"]))
        cls.entry = next(row for row in cls.spec["inputs"] if row["pack_id"] == "r260-technique-exercise-v1")
        cls.path = Path(os.environ["R260_INTAKE_ARCHIVES"]) / cls.entry["archive"]
        cls.raw = intake.read_archive(cls.path, cls.entry["archive_bytes"], cls.entry["archive_sha256"])
        cls.catalog, cls.batch, cls.group = intake.validate_provider(cls.entry, cls.raw, cls.sources)
        cls.package = next(row for row in cls.catalog["packages"] if row["clips"][0]["id"] == "push_up")
        cls.receipt = p.parse(cls.raw["push_up/receipt.json"])
        cls.observations = p.parse(cls.raw["push_up/observations.json"])
        cls.model_raw = cls.raw["push_up/motion.glb"]
        cls.doc, cls.binary = glb(cls.model_raw)
        cls.audit = p.parse(cls.raw["push_up/surface-crossing.json"])
        cls.replay = p.parse(cls.raw["push_up/independent-contact-replay.json"])
        cls.times = intake.validate_dense_animation(cls.doc, cls.binary, "push_up", 4.)

    def test_actual_source_accessors_and_dense_evidence_pass(self):
        proof = intake.source_identity(self.doc, self.binary, self.receipt["actors"], self.sources)
        self.assertEqual(len(proof), 1)
        self.assertTrue(proof[0]["all_source_attribute_index_and_inverse_bind_bytes_identical"])
        report = intake.validate_native_evidence(self.receipt, self.observations, self.receipt["actors"], self.times)
        self.assertEqual(report["native_key_samples_per_actor"], 97)
        self.assertEqual(report["all_vertex_midpoint_probes_per_actor"], 99)
        result = intake.validate_audit(self.audit, self.replay, self.model_raw, self.doc, self.binary, self.receipt)
        self.assertGreater(result["summary"]["proper_crossing_pairs"], 0)

    def test_wrong_provider_run_rejected(self):
        entry = {**self.entry, "producer_run_id": self.entry["producer_run_id"] + 1}
        with self.assertRaisesRegex(ValueError, "run/head"):
            intake.validate_provider(entry, self.raw, self.sources)

    def test_wrong_provider_digest_rejected(self):
        with self.assertRaisesRegex(ValueError, "bytes/digest"):
            intake.read_archive(self.path, self.entry["archive_bytes"], "0" * 64)

    def test_ninth_weight_bit_mutation_rejected(self):
        primitive = self.doc["meshes"][0]["primitives"][0]
        index = primitive["attributes"]["WEIGHTS_2"]
        a = self.doc["accessors"][index]
        view = self.doc["bufferViews"][a["bufferView"]]
        start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = view.get("byteStride", 16)
        vertex = next(i for i in range(a["count"]) if struct.unpack_from("<f", self.binary, start + i*stride)[0] > 0)
        corrupted = bytearray(self.binary)
        corrupted[start + vertex*stride] ^= 1
        with self.assertRaisesRegex(ValueError, "WEIGHTS_2"):
            intake.source_identity(self.doc, corrupted, self.receipt["actors"], self.sources)

    def test_original_index_and_inverse_bind_mutations_rejected(self):
        primitive = self.doc["meshes"][0]["primitives"][0]
        for index in (primitive["indices"], self.doc["skins"][0]["inverseBindMatrices"]):
            a = self.doc["accessors"][index]
            view = self.doc["bufferViews"][a["bufferView"]]
            corrupted = bytearray(self.binary)
            corrupted[view.get("byteOffset", 0) + a.get("byteOffset", 0)] ^= 1
            with self.assertRaisesRegex(ValueError, "source accessor changed"):
                intake.source_identity(self.doc, corrupted, self.receipt["actors"], self.sources)

    def test_missing_third_weight_set_rejected(self):
        doc = copy.deepcopy(self.doc)
        del doc["meshes"][0]["primitives"][0]["attributes"]["WEIGHTS_2"]
        with self.assertRaisesRegex(ValueError, "attribute set"):
            intake.source_identity(doc, self.binary, self.receipt["actors"], self.sources)

    def test_changed_original_bone_parent_rejected(self):
        doc = copy.deepcopy(self.doc)
        root = next(n for n in doc["nodes"] if n.get("children"))
        root["children"] = root["children"][1:]
        with self.assertRaisesRegex(ValueError, "hierarchy"):
            intake.source_identity(doc, self.binary, self.receipt["actors"], self.sources)

    def test_sparse_glb_keys_rejected_despite_correct_duration(self):
        doc = copy.deepcopy(self.doc)
        index = doc["animations"][0]["samplers"][0]["input"]
        doc["accessors"][index]["count"] = 13
        with self.assertRaisesRegex(ValueError, "sparse QUICK"):
            intake.validate_dense_animation(doc, self.binary, "push_up", 4.)

    def test_quick_receipt_rejected_despite_transport_pass(self):
        receipt = copy.deepcopy(self.receipt)
        receipt["probe_scope"] = "Sparse first/middle/last; local preflight only"
        with self.assertRaisesRegex(ValueError, "QUICK"):
            intake.validate_native_evidence(receipt, self.observations, receipt["actors"], self.times)

    def test_missing_between_key_native_probe_rejected(self):
        receipt = copy.deepcopy(self.receipt)
        row = next(c for c in receipt["checks"] if c["phase"] == "saved_native_reopened" and 0 < c["time_s"] < 2)
        receipt["checks"].remove(row)
        with self.assertRaisesRegex(ValueError, "all-vertex probe"):
            intake.validate_native_evidence(receipt, self.observations, receipt["actors"], self.times)

    def test_false_contact_realism_and_technique_acceptance_rejected(self):
        for field in ("contact", "realism", "technique"):
            package, receipt = copy.deepcopy(self.package), copy.deepcopy(self.receipt)
            receipt[field] = "PASS"
            if field in package["qualification"]:
                package["qualification"][field] = "PASS"
            with self.assertRaisesRegex(ValueError, "dispositions"):
                intake.validate_dispositions(package, receipt)

    def test_wrong_named_duration_rejected(self):
        with self.assertRaisesRegex(ValueError, "sparse QUICK"):
            intake.validate_dense_animation(self.doc, self.binary, "push_up", 6.)

    def test_audit_model_digest_and_count_mutations_rejected(self):
        for field, value in (("model_sha256", "0"*64), ("summary", {**self.audit["summary"], "proper_crossing_pairs": 0})):
            audit = {**self.audit, field: value}
            with self.assertRaises(ValueError):
                intake.validate_audit(audit, self.replay, self.model_raw, self.doc, self.binary, self.receipt)

    def test_dropped_body_object_pair_rejected(self):
        audit = copy.deepcopy(self.audit)
        audit["samples"][0]["pairs"] = [r for r in audit["samples"][0]["pairs"] if r["kind"] != "BODY_OBJECT"]
        with self.assertRaisesRegex(ValueError, "every source"):
            intake.validate_audit(audit, self.replay, self.model_raw, self.doc, self.binary, self.receipt)

    def test_preview_frame_metadata_mutation_rejected_before_decode(self):
        package = copy.deepcopy(self.package)
        package["clips"][0]["preview"]["frames"] += 1
        with self.assertRaisesRegex(ValueError, "cadence"):
            intake.validate_media(self.raw, package, self.receipt, "ffmpeg", "ffprobe")

    def test_wrong_contact_sheet_crop_rejected_by_actual_decoded_video(self):
        name = self.package["assets"]["contact_sheet"]["path"]
        with intake.Image.open(io.BytesIO(self.raw[name])) as original:
            sheet = original.convert("RGB")
        sheet.paste((0, 0, 0), (0, 72, sheet.width//5, sheet.height-22))
        content = io.BytesIO()
        sheet.save(content, format="PNG")
        raw = {**self.raw, name: content.getvalue()}
        with self.assertRaisesRegex(ValueError, "contact-sheet crop"):
            intake.validate_media(raw, self.package, self.receipt, "ffmpeg", "ffprobe")

    def test_failed_source_qualification_cannot_change_during_normalization(self):
        normalized = copy.deepcopy(self.catalog)
        normalized["packages"][0]["qualification"]["contact"] = "PASS"
        with self.assertRaisesRegex(ValueError, "qualification states"):
            intake.unchanged_qualification(normalized, self.catalog)


if __name__ == "__main__":
    unittest.main()
