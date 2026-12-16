"""Verify the research status page against the published evidence and media."""
import hashlib
import json
import unittest
from html.parser import HTMLParser
from pathlib import Path


SITE = Path(__file__).resolve().parents[1] / "site"
REVIEW = SITE / "review"
MEDIA = REVIEW / "craniofacial"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.tags, self.rows = [], []
        self.cells = self.text = None
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag == "tr" and "data-reference" in attrs:
            self.cells = []
            self.rows.append((attrs["data-reference"], self.cells))
        if self.cells is not None and tag in ("td", "th"):
            self.text = []

    def handle_data(self, data):
        if self.text is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.text is not None:
            self.cells.append((tag, "".join(self.text).strip()))
            self.text = None
        if tag == "tr":
            self.cells = None

    def values(self, tag, attr):
        return [attrs.get(attr) for name, attrs in self.tags if name == tag]


class HumanStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((REVIEW / "human-status.json").read_bytes())
        cls.page = Page(REVIEW / "human-status.html")

    def test_navigation_and_date(self):
        self.assertEqual(self.data["schema"], "oneirifact.human-demo-status/v1")
        self.assertEqual(self.data["scope"], "RESEARCH_DIAGNOSTICS")
        self.assertIn(self.data["as_of"], self.page.values("time", "datetime"))
        self.assertIn("review/human-status.html", Page(SITE / "index.html").values("a", "href"))
        for name in ("index.html", "craniofacial.html"):
            self.assertIn("human-status.html", Page(REVIEW / name).values("a", "href"))
        links = self.page.values("a", "href")
        for href in ["human-status.json", *self.data["links"].values()]:
            self.assertIn(href, links)

    def test_qualification_and_inventory(self):
        quality = REVIEW / "quality.json"
        q = json.loads(quality.read_bytes())
        status = self.data["qualification"]
        self.assertEqual(status["sha256"], digest(quality))
        self.assertEqual(status["revision"], q["revision"])
        self.assertEqual(status["candidates"], len(q["candidates"]))
        self.assertEqual(status["required_gates"], len(q["required_gates"]))
        self.assertEqual((status["candidates"], status["required_gates"], status["admitted"]), (4, 8, 0))
        for candidate in q["candidates"]:
            self.assertTrue(any(candidate["gates"][g]["status"] == "HOLD" for g in q["required_gates"]))
        taxonomy = SITE / "human" / "anatomy-taxonomy.json"
        doc = json.loads(taxonomy.read_bytes())
        inv = self.data["inventory"]
        self.assertEqual(inv["taxonomy_sha256"], digest(taxonomy))
        self.assertEqual((len(doc["systems"]), len(set(doc["systems"])), inv["systems"]), (15, 15, 15))
        self.assertEqual(inv["verified_complete"], 0)
        for sex in ("male", "female"):
            dataset = doc["datasets"][sex]
            self.assertEqual(inv[sex + "_source_rows"], dataset["source_nodes"])
            self.assertEqual(dataset["coverage_status"], "PARTIAL_SOURCE_REFERENCE")

    def test_blink_measurements(self):
        blink = self.data["blink"]
        self.assertEqual(blink["blink_commands"], [0, 0.5, 1])
        self.assertEqual(blink["comparison_band_nm"], 1)
        self.assertEqual(blink["observations"], sum(3 * r["vertices"] for r in blink["rows"]))
        self.assertEqual((blink["observations"], blink["minimizing_sets_matched"]), (2076, 2076))
        self.assertEqual((blink["exact_evaluations"], blink["exhaustive_evaluations"]), (107308, 2976984))
        self.assertEqual((blink["tied_observations"], blink["ties_at_one_point"]), (1969, 1969))
        expected = {
            "female-L": ([2.403, 2.437, 2.458], 2, 171),
            "female-R": ([2.714, 2.747, 2.767], 2, 171),
            "male-L": ([28.842, 28.860, 28.881], 171, 2),
            "male-R": ([28.838, 28.856, 28.877], 171, 2),
        }
        names = [r["reference"] + "-" + r["side"] for r in blink["rows"]]
        self.assertCountEqual(names, expected.keys())
        self.assertCountEqual([name for name, _ in self.page.rows], expected.keys())
        for name, row in zip(names, blink["rows"]):
            self.assertEqual((row["vertices"], row["unresolved"]), (173, 0))
            self.assertEqual((row["minimum_mm"], row["closer"], row["farther"]), expected[name])
            cells = dict(self.page.rows)[name]
            self.assertEqual([tag for tag, _ in cells], ["th"] + ["td"] * 5)
            self.assertTrue(cells[0][1])
            values = [f"{v:.3f}" for v in row["minimum_mm"]] + [str(row["closer"]), str(row["farther"])]
            self.assertEqual([value for _, value in cells[1:]], values, name)

    def test_gallery(self):
        media = self.data["media"]
        stills = Page(REVIEW / "craniofacial.html").values("img", "src")
        self.assertEqual((media["still_images"], len(set(stills))), (12, 12))
        self.assertCountEqual(self.page.values("img", "src"), stills)
        movie = "craniofacial/jaw-motion.mp4"
        self.assertEqual(self.page.values("source", "src"), [movie])
        self.assertEqual((media["jaw_frames"], media["jaw_max_degrees"]), (49, 25))
        receipt = MEDIA / "receipt.json"
        if receipt.is_file():
            record = json.loads(receipt.read_bytes())
            self.assertEqual(media["source_models"], {s["id"]: s["source_sha256"] for s in record["surfaces"]})
            render = record["render"]
            self.assertEqual(len(render["jaw_frame_angles_deg"]), media["jaw_frames"])
            self.assertEqual(max(render["jaw_frame_angles_deg"]), media["jaw_max_degrees"])
            products = render["products"]
            self.assertCountEqual(["craniofacial/" + p["file"] for p in products], stills + [movie])
            for item in products:
                self.assertEqual(digest(MEDIA / item["file"]), item["sha256"], item["file"])


if __name__ == "__main__":
    unittest.main()
