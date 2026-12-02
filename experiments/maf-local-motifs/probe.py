#!/usr/bin/env python3
"""Explore recurring local surface patches and global reflection planes.
No anatomical part labels or original-generator authorship claims.
"""
import argparse,json,math,sys
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"maf-motif-discovery"))
from discover import static_module,describe,sample,SIGNS,RATIO_GATE,MEAN_GATE,P95_GATE,sym_distance,canonical,digest

def graph(v,faces):
    points,inv=np.unique(v,axis=0,return_inverse=True)
    t=inv[np.asarray(faces)].reshape(-1,3)
    e=np.vstack((t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]))
    e=np.unique(np.sort(e,axis=1),axis=0)
    e=e[e[:,0]!=e[:,1]]
    w=np.linalg.norm(points[e[:,0]]-points[e[:,1]],axis=1)
    if np.any(w<=0):raise ValueError("unexpected zero-length welded edge")
    g=coo_matrix((np.r_[w,w],(np.r_[e[:,0],e[:,1]],np.r_[e[:,1],e[:,0]])),shape=(len(points),len(points))).tocsr()
    return points,g

def seed_ids(v,n=48):
    center=v.mean(axis=0)
    d=np.sum((v-center)**2,axis=1)
    first=int(np.argmax(d));selected=[first]
    dist=np.sum((v-v[first])**2,axis=1)
    for _ in range(min(n,len(v))-1):
        i=int(np.argmax(dist))
        if dist[i]<=1e-18:break
        selected.append(i)
        dist=np.minimum(dist,np.sum((v-v[i])**2,axis=1))
    return selected

def extract_patches(v,g,seeds,radius):
    out=[]
    for seed in seeds:
        d=dijkstra(g,directed=False,indices=seed,limit=radius)
        ids=np.flatnonzero(np.isfinite(d))
        if len(ids)<80 or len(ids)>20000:continue
        obs=describe(v[ids])
        if obs is not None:out.append({"seed":int(seed),"ids":ids,"d":obs})
    return out

def compare(a,b):
    # Disjoint-ish supports, not overlapping samples of the same patch.
    intersection=np.intersect1d(a["ids"],b["ids"],assume_unique=True).size
    if intersection/min(len(a["ids"]),len(b["ids"]))>.05:return None
    x,y=a["d"],b["d"]
    if not .5<=x["scale"]/y["scale"]<=2:return None
    if np.linalg.norm(x["descriptor"]-y["descriptor"])>RATIO_GATE:return None
    scores=[]
    for s in SIGNS:
        mean,p95=sym_distance(x["train"],y["train"]*s)
        scores.append((mean,p95,s))
    mean,p95,sign=min(scores)
    if mean>MEAN_GATE or p95>P95_GATE:return None
    hx=sample((x["held"]-x["center"])@x["frame"]/x["scale"])
    hy=sample((y["held"]-y["center"])@y["frame"]/y["scale"])
    hm,hp=sym_distance(hx,hy*np.array(sign))
    # Held samples are thinner than training; report looser, prespecified acceptance.
    if hm>.16 or hp>.32:return None
    return {"a":a["seed"],"b":b["seed"],"train_mean":mean,"train_p95":p95,
            "held_mean":hm,"held_p95":hp,"parity":int(np.prod(sign)),
            "shape_scope":"local patch candidate; clipped surface or planar coincidence possible",
            "support_overlap_fraction":intersection/min(len(a["ids"]),len(b["ids"]))}

def global_reflection(v,extent):
    train=v[np.arange(len(v))%5!=0];held=v[np.arange(len(v))%5==0]
    center=train.mean(axis=0)
    q=train-center
    eig,frame=np.linalg.eigh(q.T@q/len(q))
    train_probe=sample(train,12000);held_probe=sample(held,12000)
    tree=cKDTree(train)
    def score(p):
        a=tree.query(p)[0]/extent
        return {"mean":float(a.mean()),"p95":float(np.quantile(a,.95))}
    candidates=[]
    for axis in range(3):
        n=frame[:,axis]
        def reflect(p):return p-2*((p-center)@n)[:,None]*n
        candidates.append({"axis":axis,"normal":n.tolist(),"center":center.tolist(),
                           "train":score(reflect(train_probe)),"held":score(reflect(held_probe))})
    best=min(candidates,key=lambda x:x["train"]["mean"])
    return {"planes":candidates,"selected_on_train":best["axis"],
            "unreflected_held_sampling_floor":score(held_probe),
            "claim":"PCA planes only, no anatomical frame or exact symmetry; held vertices share source topology"}

def fixture():
    # Two exactly repeated curved grid surfaces, translated; separate negative sheet.
    v=[];faces=[]
    for part in range(3):
        off=len(v)
        for i in range(11):
            for j in range(11):
                x=(i-5)/5;y=(j-5)/5
                z=.2*x*x+.1*y*y+.15*x*y if part!=2 else .8*x*x-.3*y*y
                v.append([x+part*4,y,z])
        for i in range(10):
            for j in range(10):
                a=off+11*i+j;faces.extend([a,a+1,a+11,a+1,a+12,a+11])
    return np.asarray(v),faces

def plot(v,edges,out):
    lo=v.min(axis=0);hi=v.max(axis=0);scale=540/max(float(max(hi-lo)),1e-9)
    def xy(p):return 30+(p[0]-lo[0])*scale,570-(p[2]-lo[2])*scale
    lines=['<svg xmlns="http://www.w3.org/2000/svg" width="600" height="600">','<rect width="600" height="600" fill="#15212b"/>']
    for p in sample(v,12000):
        x,y=xy(p);lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r=".8" fill="#b3c3cf" opacity=".45"/>')
    for e in edges[:80]:
        a=xy(v[e["a"]]);b=xy(v[e["b"]])
        color="#d5aa75" if e["parity"]<0 else "#75b5c5"
        lines.append(f'<path d="M {a[0]:.1f} {a[1]:.1f} L {b[0]:.1f} {b[1]:.1f}" stroke="{color}" opacity=".65"/>')
        for x,y in (a,b):lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"/>')
    lines.append('</svg>');out.write_text("".join(lines))

def run(case,source,source_sha,out):
    if case=="synthetic":
        v,faces=fixture();identity="original curved grid control"
    else:
        m=static_module();receipt,_,blob=m.read_bundle(Path(source),source_sha)
        doc,b=m.parse_glb(blob);v,faces=m.mesh_arrays(doc,b);v=np.asarray(v)
        identity=receipt["logical_id"]
    v,g=graph(v,faces)
    extent=float(np.linalg.norm(v.max(axis=0)-v.min(axis=0)))
    if not extent>0:raise ValueError("degenerate source")
    if case=="synthetic":
        seeds=[int(np.argmin(np.sum((v-[4*i,0,0])**2,axis=1))) for i in range(3)]
        radii=[2.5]
    else:
        seeds=seed_ids(v)
        radii=[.035*extent,.075*extent]
    all_edges=[];scales=[]
    for radius in radii:
        patches=extract_patches(v,g,seeds,radius)
        edges=[]
        for i,a in enumerate(patches):
            for b in patches[i+1:]:
                found=compare(a,b)
                if found is not None:edges.append(found)
        edges.sort(key=lambda e:(e["held_mean"],e["a"],e["b"]))
        if case=="synthetic":
            assert any({e["a"],e["b"]}==set(seeds[:2]) for e in edges),edges
            assert compare(patches[0],patches[0]) is None
        scales.append({"radius_source_units":radius,"patch_count":len(patches),
                       "candidate_edges":len(edges),"reflection_parity_edges":sum(e["parity"]<0 for e in edges),
                       "patch_support_sizes":[len(p["ids"]) for p in patches],"edges":edges})
        all_edges.extend(edges)
    planes=global_reflection(v,extent)
    result={"schema":"oneirifact.public-research.local-motifs/v1","case":case,"source":identity,
            "source_sha256":source_sha,"welded_vertices":len(v),"undirected_edges":g.nnz//2,
            "seed_count":len(seeds),"scales":scales,"global_reflection":planes,
            "anatomy":"NOT_RUN","native_oneirifact":"NOT_RUN","source_generator":"UNKNOWN",
            "limitations":"local nonoverlapping geodesic neighborhoods; may match generic curved surfaces; vertex holdout not spatial/whole instance; no semantic bone inference"}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/"local-motif-graph.json").write_bytes(canonical(result)+b"\n")
    plot(v,all_edges,out/"local-motif-overlay.svg")
    summary={"case":case,"source":identity,"welded_vertices":len(v),"seed_count":len(seeds),
             "scales":[{k:s[k] for k in ("radius_source_units","patch_count","candidate_edges","reflection_parity_edges")} for s in scales],
             "selected_reflection_plane":planes["selected_on_train"],
             "reflection_held":planes["planes"][planes["selected_on_train"]]["held"],
             "sampling_floor":planes["unreflected_held_sampling_floor"],
             "graph_sha256":digest(canonical(result)),"source_generator":"UNKNOWN"}
    (out/"receipt.json").write_bytes(canonical(summary)+b"\n");print(json.dumps(summary,sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--case",choices=["synthetic","mammoth","triceratops"],required=True)
    p.add_argument("--source");p.add_argument("--source-sha");p.add_argument("--out",required=True)
    a=p.parse_args();run(a.case,a.source,a.source_sha,a.out)
