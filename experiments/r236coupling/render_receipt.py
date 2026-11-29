#!/usr/bin/env python3
"""Render source-bound, synthetic five-layer coupling diagnostics; no anatomy/physics claim."""
import hashlib
import html
import json
import math
import sys
from pathlib import Path

def required(ok, message):
    if not ok:
        raise ValueError(message)

def vsub(a,b):
    return [a[i]-b[i] for i in range(3)]

def cross(a,b):
    return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]

def dot(a,b):
    return sum(a[i]*b[i] for i in range(3))

def signed_volume(mesh):
    v=mesh["Vertices"]
    return sum(dot(v[a],cross(v[b],v[c]))/6 for a,b,c in mesh["Faces"])

def project(v):
    return (v[0]+0.18*v[2], v[1]+0.28*v[2])

def main():
    directory=Path(sys.argv[1]).resolve()
    names=("rest","posed","resized")
    scenarios=[]
    for name in names:
        path=directory/(name+".json")
        data=path.read_bytes()
        required(len(data)<=2_000_000, "unbounded input JSON")
        record=json.loads(data)
        result=record["Result"]
        required(result["Schema"]=="oneirifact.synthetic-layer-result/v1","unexpected fixture schema")
        layers=result["Layers"]
        required(len(layers)==5,"expected exactly five independently identified layers")
        required([x["ID"] for x in layers]==["bone-proximal","bone-distal","muscle-proxy","cavity-proxy","organ-proxy"],"altered layer IDs")
        for layer in layers:
            mesh=layer["Geometry"]
            required(len(mesh["Vertices"])==8 and len(mesh["Faces"])==12,"unrecognized analytical box")
            required(all(len(v)==3 and all(math.isfinite(float(c)) for c in v) for v in mesh["Vertices"]),"invalid vertices")
            required(all(len(f)==3 and all(isinstance(i,int) and 0<=i<8 for i in f) for f in mesh["Faces"]),"invalid face indices")
        volumes={x["ID"]:signed_volume(x["Geometry"]) for x in layers}
        required(all(math.isfinite(x) and x>0 for x in volumes.values()),"inverted or zero-volume layer")
        scenarios.append({"name":name,"source_sha256":hashlib.sha256(data).hexdigest(),"record":record,"volumes":volumes})
    base=scenarios[0]["volumes"]["muscle-proxy"]
    for s in scenarios:
        required(abs(s["volumes"]["muscle-proxy"]-base)<=1e-12,"prescribed-volume surrogate drift")

    all_vertices=[project(v) for s in scenarios for layer in s["record"]["Result"]["Layers"] for v in layer["Geometry"]["Vertices"]]
    lowx=min(p[0] for p in all_vertices);highx=max(p[0] for p in all_vertices)
    lowy=min(p[1] for p in all_vertices);highy=max(p[1] for p in all_vertices)
    scale=min(460/max(highx-lowx,1e-9),350/max(highy-lowy,1e-9))
    palette={"bone-proximal":"#3f5873","bone-distal":"#527b98","muscle-proxy":"#b05e66","cavity-proxy":"#998e73","organ-proxy":"#6b8a6a"}
    fragments=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1800 640" width="1800" height="640" role="img" aria-labelledby="title desc">',
    '<title id="title">Oneirifact analytic layered geometry: rest, pose and morphology</title>',
    '<desc id="desc">Three source-derived projected views of five synthetic box layers. No biological or tissue physics validity is implied.</desc>',
    '<rect width="1800" height="640" fill="#f6f8f9"/>',
    '<text x="32" y="41" font-family="sans-serif" font-size="26" fill="#273746">Synthetic layered coupling — actual generated geometry</text>',
    '<text x="32" y="72" font-family="sans-serif" font-size="15" fill="#46525d">Source-pinned rigid hinge, attachment and prescribed-volume prism; NOT human anatomy or simulated tissue mechanics.</text>']
    for col,s in enumerate(scenarios):
        x0=600*col
        fragments.append(f'<rect x="{x0+9}" y="96" width="580" height="470" rx="12" fill="#ffffff" stroke="#ccd6dc"/>')
        fragments.append(f'<text x="{x0+30}" y="126" font-family="sans-serif" font-size="21" fill="#253b49">{html.escape(s["name"].upper())}</text>')
        def location(p):
            x,y=project(p)
            return (x0+300+(x-(lowx+highx)/2)*scale, 355-(y-(lowy+highy)/2)*scale)
        layers=s["record"]["Result"]["Layers"]
        for layer in [layers[3],layers[4],layers[2],layers[0],layers[1]]:
            mesh=layer["Geometry"];points=[location(v) for v in mesh["Vertices"]]
            edges=set()
            for f in mesh["Faces"]:
                for i,j in ((f[0],f[1]),(f[1],f[2]),(f[2],f[0])):edges.add(tuple(sorted((i,j))))
            c=palette[layer["ID"]]
            for i,j in sorted(edges):
                a,b=points[i],points[j]
                fragments.append(f'<line x1="{a[0]:.2f}" y1="{a[1]:.2f}" x2="{b[0]:.2f}" y2="{b[1]:.2f}" stroke="{c}" stroke-width="{2.8 if layer["ID"].startswith("bone") else 2.0}" opacity=".83"/>')
        for i,layer in enumerate(layers):
            xx=x0+28+(i%3)*183; yy=495+(i//3)*25
            fragments.append(f'<circle cx="{xx+6}" cy="{yy}" r="6" fill="{palette[layer["ID"]]}"/>')
            fragments.append(f'<text x="{xx+18}" y="{yy+5}" font-family="sans-serif" font-size="13" fill="#273746">{html.escape(layer["ID"])}</text>')
        fragments.append(f'<text x="{x0+30}" y="558" font-family="monospace" font-size="11" fill="#536371">input SHA256: {s["source_sha256"][:24]}…</text>')
    fragments.append(f'<text x="32" y="613" font-family="sans-serif" font-size="14" fill="#46525d">All three states retain the same prescribed muscle-prism volume ({base:.9g} m³) by construction; no elastic law, organs, forces or biological validation.</text>')
    fragments.append('</svg>')
    drawing=("\n".join(fragments)+"\n").encode("utf-8")
    (directory/"synthetic-layer-comparison.svg").write_bytes(drawing)
    report={"schema":"oneirifact.r272-synthetic-layer-visual/v1","source_state":"ORIGINAL_PUBLIC_SURROGATE",
        "status":"PASS_EXECUTED_ORIGINAL_5_LAYER_GEOMETRY", "source_rows":[{"state":s["name"],"json_sha256":s["source_sha256"],"volume_m3":s["volumes"],
        "source_digest":s["record"]["Result"]["SourceDigest"],"rest_digest":s["record"]["Result"]["RestDigest"],"pose_digest":s["record"]["Result"]["PoseDigest"]} for s in scenarios],
        "svg_sha256":hashlib.sha256(drawing).hexdigest(),"svg_bytes":len(drawing),
        "qualifications":["source-dependency revision propagation","rigid segment lengths","exact prescribed prism volume","source/pose/morph replay","invalid source and stale result rejection"],
        "held":["actual human organ geometry/registration","real muscle or soft tissue constitutive physics","FEM or validated force/contact response","clinical/physiological accuracy"]}
    (directory/"synthetic-layer-visual-receipt.json").write_text(json.dumps(report,indent=2)+"\n")
    print("R272_ACTUAL_SOURCE_LAYER_VISUAL_PASS",report["svg_sha256"],"layers",5,"poses",len(scenarios))

if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("usage: render_receipt.py OUTPUT_DIRECTORY")
    main()
