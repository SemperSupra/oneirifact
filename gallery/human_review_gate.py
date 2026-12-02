"""Fail-closed current human review admission. Receipt integrity, not scientific truth.
Independent scientific critics must produce separately qualified, artifact-bound receipts.
The historical R295 catalog is never an admission input.
"""
from pathlib import Path
from html.parser import HTMLParser
import hashlib
import json
import re
import struct

GATES = ("source_integrity", "external_morphology", "internal_anatomy",
         "dynamic_deformation", "motion_reference", "contact_and_rom",
         "independent_reasoning", "delivery_rights")
SCHEMA = "oneirifact.human-review-qualification/v1"
RECEIPT_SCHEMA = "oneirifact.human-review-gate-receipt/v1"
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")
ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def parse_json(text):
    def pairs(xs):
        d = {}
        for k, v in xs:
            require(k not in d, "duplicate JSON key")
            d[k] = v
        return d
    def invalid(x):
        raise ValueError("nonfinite JSON value")
    return json.loads(text, object_pairs_hook=pairs, parse_constant=invalid)

def strict_json(path):
    return parse_json(path.read_text(encoding="utf-8"))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def hexmatch(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None

def exact_file(root, relative):
    p = root / relative
    require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()),
            "missing or unsafe admission file: " + relative)
    return p

def evaluate(review, manifest):
    require(isinstance(manifest, dict) and manifest.get("schema") == SCHEMA, "schema")
    require(isinstance(manifest.get("revision"), str) and re.fullmatch(r"R[0-9]+", manifest["revision"]), "revision")
    require(hexmatch(HEX40, manifest.get("observed_public_source")), "observed source")
    require(manifest.get("required_gates") == list(GATES), "hard gates changed or missing")
    rows = manifest.get("candidates")
    require(isinstance(rows, list) and len(rows) <= 128, "candidate inventory")
    admitted, seen = {}, set()
    for c in rows:
        require(isinstance(c, dict) and hexmatch(ID, c.get("id")), "candidate id")
        ident = c["id"]
        require(ident not in seen, "duplicate candidate")
        seen.add(ident)
        require(isinstance(c.get("title"), str) and bool(c["title"].strip()), "title")
        require(isinstance(c.get("revision"), str) and bool(c["revision"].strip()), "candidate revision")
        require(hexmatch(HEX64, c.get("artifact_sha256")), "artifact digest")
        require(type(c.get("bytes")) is int and 12 <= c["bytes"] <= 64*1024**2, "asset byte budget")
        expected = "qualified/" + ident + ".glb"
        require(c.get("asset") == expected, "noncanonical asset")
        gates = c.get("gates")
        require(isinstance(gates, dict) and set(gates) == set(GATES), "missing or unknown gate")
        for key in GATES:
            item = gates[key]
            require(isinstance(item, dict) and item.get("status") in ("PASS", "FAIL", "HOLD"), "gate status")
            require(isinstance(item.get("reason"), str) and bool(item["reason"].strip()), "gate reason")
        if not all(gates[key]["status"] == "PASS" for key in GATES):
            continue
        require(hexmatch(HEX40, c.get("source_commit")), "candidate source not pinned")
        evidence_paths = set()
        for key in GATES:
            proof = gates[key]
            rel = "qualification-evidence/" + ident + "/" + key + ".json"
            require(proof.get("receipt") == rel and hexmatch(HEX64, proof.get("receipt_sha256")), "receipt pin")
            require(rel not in evidence_paths, "reused gate receipt")
            evidence_paths.add(rel)
            rp = exact_file(review, rel)
            require(sha(rp) == proof["receipt_sha256"], "receipt digest")
            r = strict_json(rp)
            require(isinstance(r, dict) and r.get("schema") == RECEIPT_SCHEMA and
                    r.get("gate") == key and r.get("verdict") == "PASS" and
                    r.get("candidate_id") == ident and r.get("artifact_sha256") == c["artifact_sha256"] and
                    r.get("source_commit") == c["source_commit"], "stale or foreign gate receipt")
            require(all(isinstance(r.get(k), str) and r[k].strip() for k in ("critic", "producer", "criteria_revision", "execution_receipt")), "critic identity or execution missing")
            require(r["critic"] != r["producer"], "critic not independent")
        f = exact_file(review, expected)
        require(f.stat().st_size == c["bytes"] and sha(f) == c["artifact_sha256"], "qualified GLB digest/size")
        with f.open("rb") as stream:
            magic, version, length = struct.unpack("<4sII", stream.read(12))
            require(magic == b"glTF" and version == 2 and length == c["bytes"], "qualified GLB header")
            require(length >= 20, "missing GLB JSON chunk")
            n, kind = struct.unpack("<I4s", stream.read(8))
            require(kind == b"JSON" and n % 4 == 0 and 0 < n <= length - 20, "GLB JSON chunk")
            doc = parse_json(stream.read(n).decode("utf-8"))
            require(isinstance(doc, dict) and doc.get("asset", {}).get("version") == "2.0", "glTF version")
            require(all(isinstance(doc.get(k), list) and doc[k] for k in ("nodes", "meshes", "skins", "animations", "scenes")), "missing human rig/animation inventory")
            require(length - stream.tell() >= 8, "missing GLB binary chunk")
            size, kind = struct.unpack("<I4s", stream.read(8))
            require(kind == b"BIN\x00" and size > 0 and size % 4 == 0 and stream.tell() + size == length, "GLB binary chunk")
            # This envelope check is not independent glTF geometry/skin validation.
            require(not any("uri" in x for x in doc.get("buffers", [])), "external buffer prohibited")
        admitted[ident] = expected
    return admitted

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.counts = []
        self.revisions = []
        self.unsafe = []
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if "data-qualified-id" in d:
            require(tag == "a", "candidate must be a link")
            self.links.append((d["data-qualified-id"], d.get("href")))
        if "data-qualified-count" in d:
            self.counts.append(d["data-qualified-count"])
        if "data-review-revision" in d:
            self.revisions.append(d["data-review-revision"])
        if tag in {"img", "canvas", "video", "script", "iframe", "embed", "object", "form"}:
            self.unsafe.append(tag)
        href = d.get("href", "")
        if href.startswith(("data/", "diagnostics.html", "catalog.json")) or "?model=" in href:
            self.unsafe.append("historical candidate link")
        if href.lower().endswith(".glb") and "data-qualified-id" not in d:
            self.unsafe.append("unqualified GLB link")
        if any(k.startswith("on") for k in d):
            self.unsafe.append("event handler")
def verify_review(site):
    review = site / "review"
    manifest = strict_json(review / "quality.json")
    admitted = evaluate(review, manifest)
    p = Page()
    p.feed((review / "index.html").read_text(encoding="utf-8"))
    require(not p.unsafe, "active review contains historical or unqualified media")
    require(p.counts == [str(len(admitted))] and p.revisions == [manifest["revision"]], "stale review counts/revision")
    require(len(p.links) == len(admitted) and dict(p.links) == admitted, "active review differs from admitted set")
    q = review / "qualified"
    if q.exists():
        require(q.is_dir() and not q.is_symlink(), "unsafe qualified directory")
        require({f.name for f in q.iterdir()} == {Path(v).name for v in admitted.values()}, "stale qualified asset")
    else:
        require(not admitted, "qualified assets absent")
    return admitted

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("site", type=Path)
    args = parser.parse_args()
    print(json.dumps({"admitted": verify_review(args.site), "scope": "receipt integrity only"}, sort_keys=True))
