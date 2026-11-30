"""Rebuild the qualified worker input from an immutable public release."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path


GRAPH_SHA = "3d1c7c1cb71fe52558c9d69c2ec7a4265bd17e56cca35656ff939911a6bbffa1"
BUILDER_SHA = "82118d4380c8e24bd4db608820d38b7248fa16d2"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builder", type=Path)
    parser.add_argument("release", type=Path)
    parser.add_argument("graph", type=Path)
    args = parser.parse_args()
    module_spec = importlib.util.spec_from_file_location("construction_lineage", args.builder)
    builder = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(builder)
    raw, files, catalog = builder.read_pack(args.release)
    nodes, edges, _, _ = builder.build_graph(raw, files, catalog)
    graph = builder.encode({"nodes": nodes, "edges": edges})
    if hashlib.sha256(graph).hexdigest() != GRAPH_SHA:
        raise ValueError("reconstructed graph digest mismatch")
    with args.graph.open("xb") as output:
        output.write(graph)
    print(json.dumps({
        "builder_commit": BUILDER_SHA,
        "release_sha256": hashlib.sha256(raw).hexdigest(),
        "graph_sha256": GRAPH_SHA,
        "nodes": len(nodes),
        "edges": len(edges),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
