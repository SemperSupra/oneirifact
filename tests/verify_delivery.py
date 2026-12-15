"""Stage every file of a bounded static deployment, without private inputs.

Live verification was retired 2026-12-15: the workspace is behind Cloudflare
Access, so anonymous CI cannot fetch it, and the former public origin
(GitHub Pages) is unpublished. Staging/manifest integrity is checked here;
deployed-state verification is an authenticated/owner check.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil

MANIFEST = "release-manifest.json"
MAX_FILES = 1024
MAX_FILE = 64 << 20
MAX_TOTAL = 768 << 20
MAX_MANIFEST = 1 << 20
SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
RETIRED_REVIEW_FILES = {
    "review/catalog.json",
    "review/diagnostics.html",
    "review/review.css",
    "review/review.js",
}
INSPECTOR_PAGES = {"inspect/dependencies.json.html", "inspect/index.html"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_path(name):
    return (isinstance(name, str) and len(name) <= 512 and name != MANIFEST
            and all(SEGMENT.fullmatch(part) for part in name.split("/")))


def validate(document):
    require(type(document) is dict and set(document) == {"version", "files"}
            and type(document["version"]) is int and document["version"] == 1,
            "invalid manifest schema")
    files = document["files"]
    require(type(files) is list and 0 < len(files) <= MAX_FILES, "invalid file count")
    seen = set()
    total = 0
    for entry in files:
        require(type(entry) is dict and set(entry) == {"path", "bytes", "sha256"}, "invalid entry")
        name, size, digest = entry["path"], entry["bytes"], entry["sha256"]
        require(safe_path(name), "unsafe asset path")
        require(name.casefold() not in seen, "duplicate asset path")
        require(type(size) is int and 0 <= size <= MAX_FILE, "invalid asset length")
        require(isinstance(digest, str) and DIGEST.fullmatch(digest), "invalid digest")
        seen.add(name.casefold())
        total += size
    require(total <= MAX_TOTAL, "total asset limit exceeded")
    require(any(e["path"] == "index.html" for e in files), "index.html required")
    require([e["path"] for e in files] == sorted(e["path"] for e in files), "unsorted manifest")
    return files


def inventory(root, *, include=None):
    require(root.is_dir() and not root.is_symlink(), "invalid site root")
    files = []
    total = 0
    for current, dirs, names in os.walk(root, followlinks=False):
        for name in dirs + names:
            path = Path(current) / name
            relative = path.relative_to(root).as_posix()
            require(safe_path(relative) and not path.is_symlink(), "unsafe site entry: " + relative)
            if name in dirs:
                continue
            require(path.is_file(), "nonregular site entry")
            if include is not None and not include(relative):
                continue
            size = path.stat().st_size
            total += size
            require(len(files) < MAX_FILES and size <= MAX_FILE and total <= MAX_TOTAL, "site exceeds limits")
            data = path.read_bytes()
            require(len(data) == size, "asset changed during inventory")
            files.append({"path": relative, "bytes": size, "sha256": sha(data)})
    document = {"version": 1, "files": sorted(files, key=lambda e: e["path"])}
    validate(document)
    return document


def stage(source, destination, *, include=None):
    require(not destination.exists() and not destination.is_symlink(), "stage must not exist")
    require(not destination.resolve().is_relative_to(source.resolve()), "stage inside source")
    document = inventory(source, include=include)
    destination.mkdir(parents=True)
    for entry in document["files"]:
        target = destination / entry["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / entry["path"], target)
    require(inventory(destination) == document, "staged assets differ")
    raw = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    require(len(raw) <= MAX_MANIFEST, "manifest exceeds limit")
    (destination / MANIFEST).write_bytes(raw)
    return sha(raw)


def published_asset(name):
    """Keep archival build evidence outside the deployed workspace artifact."""
    if name.startswith(("gallery/", "review/data/")) or name in RETIRED_REVIEW_FILES:
        return False
    if name.startswith("inspect/") and name.endswith(".html"):
        return name in INSPECTOR_PAGES
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("stage")
    prepare.add_argument("source", type=Path)
    prepare.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(stage(args.source, args.destination, include=published_asset))


if __name__ == "__main__":
    main()
