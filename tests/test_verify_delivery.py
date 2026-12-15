import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import verify_delivery as delivery


class EdgeInjectionTests(unittest.TestCase):
    def test_strips_cloudflare_challenge_script_from_html(self):
        asset = b"<html><body>hi</body></html>"
        served = (b"<html><body>hi<script>(function(){var u="
                  b"'/cdn-cgi/challenge-platform/scripts/jsd/main.js';})();"
                  b"</script></body></html>")
        self.assertEqual(delivery.strip_edge_injection(served, "a/b.html"),
                         asset)

    def test_strips_cloudflare_analytics_beacon_from_html(self):
        asset = b"<html><body>hi</body></html>"
        served = (b'<html><body>hi\n<script type="module" '
                  b'src="https://static.cloudflareinsights.com/beacon.min.js" '
                  b'data-cf-beacon="{\"token\": \"x\"}"></script>'
                  b"</body></html>")
        self.assertEqual(delivery.strip_edge_injection(served, "a.html"),
                         asset)

    def test_beacon_trailing_newline_before_body_collapsed(self):
        asset = b"<html><body>hi</body></html>"
        served = (b'<html><body>hi<script type="module" '
                  b'src="https://static.cloudflareinsights.com/beacon.min.js">'
                  b"</script>\n</body></html>")
        self.assertEqual(delivery.strip_edge_injection(served, "a.html"),
                         asset)
        staged = b"<html><body>hi\n</body></html>"
        self.assertEqual(delivery.strip_edge_injection(staged, "a.html"),
                         asset)

    def test_leaves_other_scripts_and_non_html_untouched(self):
        page = b"<script>var x='/cdn-cgi/other';</script>"
        self.assertEqual(delivery.strip_edge_injection(page, "a.html"), page)
        blob = b"<script>'/cdn-cgi/challenge-platform/x'</script>"
        self.assertEqual(delivery.strip_edge_injection(blob, "a.bin"), blob)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "site"
        self.root.mkdir()
        (self.root / "index.html").write_text("<!doctype html><title>Sample</title>")
        (self.root / "assets").mkdir()
        (self.root / "assets/demo.wasm").write_bytes(b"\x00asm\x01\x00\x00\x00")
        self.dest = self.root.parent / "stage"

    def test_exact_multi_asset_delivery(self):
        digest = delivery.stage(self.root, self.dest)
        document = json.loads((self.dest / delivery.MANIFEST).read_bytes())
        self.assertEqual([row["path"] for row in document["files"]],
                         ["assets/demo.wasm", "index.html"])
        self.assertEqual(len(digest), 64)
        self.assertFalse((self.root / delivery.MANIFEST).exists())

    def test_stage_omits_retired_studies_and_keeps_workbench_dependencies(self):
        retired = {
            "gallery/pavilion-day.png", "gallery/scene.blend", "inspect/pavilion-night.html",
            "inspect/pavilion.py.html", "review/catalog.json", "review/diagnostics.html",
            "review/review.js", "review/review.css", "review/data/female75.png",
        }
        retained = {
            "archive.html", "inspect/index.html", "inspect/dependencies.json.html",
            "inspect/model-viewer.min.js", "inspect/model-viewer-license-0.txt",
            "review/index.html", "review/qualified/fixture.glb", "review/craniofacial/atlas-bones.png",
            "anatomy/index.html", "construction/index.html", "motion/index.html",
        }
        for name in retired | retained:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
        delivery.stage(self.root, self.dest, include=delivery.published_asset)
        document = json.loads((self.dest / delivery.MANIFEST).read_bytes())
        self.assertEqual({row["path"] for row in document["files"]},
                         retained | {"index.html", "assets/demo.wasm"})
        for name in retired:
            self.assertTrue((self.root / name).is_file())
            self.assertFalse((self.dest / name).exists())

    def test_unsafe_manifest_paths_and_duplicates(self):
        doc = delivery.inventory(self.root)
        for name in ("../secret", "/index.html", "assets/%2e%2e", "assets\\x", ".hidden", "index.html?x", delivery.MANIFEST, "INDEX.HTML"):
            with self.subTest(name=name):
                bad = json.loads(json.dumps(doc))
                bad["files"][0]["path"] = name
                bad["files"].sort(key=lambda e: e["path"])
                with self.assertRaises(ValueError):
                    delivery.validate(bad)

    def test_symlink_and_reserved_manifest_rejected(self):
        link = self.root / "link.html"
        link.symlink_to(self.root / "index.html")
        with self.assertRaisesRegex(ValueError, "unsafe site entry"):
            delivery.stage(self.root, self.dest)
        link.unlink()
        (self.root / delivery.MANIFEST).write_text("{}")
        with self.assertRaisesRegex(ValueError, "unsafe site entry"):
            delivery.stage(self.root, self.dest)

    def test_size_limits_and_destination(self):
        with patch.object(delivery, "MAX_FILE", 4):
            with self.assertRaisesRegex(ValueError, "site exceeds limits"):
                delivery.stage(self.root, self.dest)
        with self.assertRaisesRegex(ValueError, "stage inside source"):
            delivery.stage(self.root, self.root / "inside")
        delivery.stage(self.root, self.dest)
        with self.assertRaisesRegex(ValueError, "stage must not exist"):
            delivery.stage(self.root, self.dest)

    def test_schema_rejects_invalid_metadata(self):
        doc = delivery.inventory(self.root)
        for field, value in (("bytes", True), ("bytes", -1), ("sha256", "abc"), ("bytes", delivery.MAX_FILE + 1)):
            with self.subTest(field=field, value=value):
                bad = json.loads(json.dumps(doc))
                bad["files"][0][field] = value
                with self.assertRaises(ValueError):
                    delivery.validate(bad)


if __name__ == "__main__":
    unittest.main()
