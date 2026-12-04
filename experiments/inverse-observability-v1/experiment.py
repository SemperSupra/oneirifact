#!/usr/bin/env python3
"""Original finite-library visibility experiment. No external data or dependencies."""
import collections, hashlib, itertools, json, os, pathlib, resource, sys, time, html
N=24
DIRS=((0,1),(0,-1),(1,1),(1,-1),(2,1),(2,-1))
NAMES=("x+","x-","y+","y-","z+","z-")
KINDS=("solid","through","blind","sealed","separated","bridged")
COST={"solid":1,"through":2,"blind":2,"sealed":2,"separated":3,"bridged":4}
REP={"solid":"primitive","through":"difference_sequence","blind":"difference_sequence","sealed":"difference_sequence","separated":"union_sequence","bridged":"hybrid_discrete_bridge"}
OUT=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else "out")
OUT.mkdir(parents=True,exist_ok=True)
def write(name,obj):
    (OUT/name).write_text(json.dumps(obj,sort_keys=True,indent=2)+"\n")
def shape(k,params):
    lo,hi,cx,cy,r,gap=params
    box=set(itertools.product(range(lo,hi),repeat=3))
    cylinder=lambda x,y:(x-cx)**2+(y-cy)**2<=r*r
    if k=="solid": return box
    if k=="through":return {p for p in box if not cylinder(*p[:2])}
    if k=="blind":return {p for p in box if not (cylinder(*p[:2]) and p[2]>=gap+1)}
    if k=="sealed":return {p for p in box if not (cylinder(*p[:2]) and lo+2<=p[2]<hi-2)}
    s={p for p in box if not gap<=p[0]<gap+2}
    if k=="bridged":s|={p for p in box if gap<=p[0]<gap+2 and abs(p[1]-cy)<=1 and abs(p[2]-gap)<=1}
    return s
def neighbors(p):
    for a,d in DIRS:
        q=list(p);q[a]+=d;yield tuple(q)
def comps(s):
    left=set(s);sizes=[]
    while left:
        q=collections.deque([left.pop()]);n=0
        while q:
            p=q.popleft();n+=1
            for t in neighbors(p):
                if t in left:left.remove(t);q.append(t)
        sizes.append(n)
    return sorted(sizes,reverse=True)
def topology(s):
    verts=set();edges=set();faces=set()
    for p in s:
        for v in itertools.product((0,1),repeat=3):
            verts.add(tuple(a+b for a,b in zip(p,v)))
        for a in range(3):
            others=[i for i in range(3) if i!=a]
            for u,v in itertools.product((0,1),repeat=2):
                q=list(p);q[others[0]]+=u;q[others[1]]+=v;edges.add((a,*q))
            for d in (0,1):
                q=list(p);q[a]+=d;faces.add((a,*q))
    outside=set(itertools.product(range(N),repeat=3))-s
    fg=comps(s);bg=comps(outside)
    return {"components":len(fg),"component_sizes":fg,"cavities":len(bg)-1,
            "euler_solid":len(verts)-len(edges)+len(faces)-len(s),"voxels":len(s)}
def signature(t):return (t["components"],t["cavities"],t["euler_solid"])
def views(s):
    result=[]
    for a,d in DIRS:
        other=[i for i in range(3) if i!=a]
        depth=[N]*(N*N)
        for p in s:
            i=p[other[0]]+N*p[other[1]]
            v=N-1-p[a] if d==1 else p[a]
            if v<depth[i]:depth[i]=v
        result.append(depth)
    return result
def independent_ray(s,a,d,u,v):
    other=[i for i in range(3) if i!=a]
    q=[0,0,0];q[other[0]]=u;q[other[1]]=v
    for z in range(N):
        q[a]=N-1-z if d==1 else z
        if tuple(q) in s:return z
    return N
def mesh(s,path):
    # Outward-oriented exposed voxel quads; shared vertices.
    corners={
    (0,-1):[(0,0,0),(0,0,1),(0,1,1),(0,1,0)],
    (0,1):[(1,0,0),(1,1,0),(1,1,1),(1,0,1)],
    (1,-1):[(0,0,0),(1,0,0),(1,0,1),(0,0,1)],
    (1,1):[(0,1,0),(0,1,1),(1,1,1),(1,1,0)],
    (2,-1):[(0,0,0),(0,1,0),(1,1,0),(1,0,0)],
    (2,1):[(0,0,1),(1,0,1),(1,1,1),(0,1,1)]}
    vv={};ff=[]
    for p in sorted(s):
        for a,d in DIRS:
            q=list(p);q[a]+=d
            if tuple(q) in s:continue
            f=[]
            for off in corners[(a,d)]:
                t=tuple(p[i]+off[i] for i in range(3))
                if t not in vv:vv[t]=len(vv)+1
                f.append(vv[t])
            ff.append(f)
    counts=collections.Counter(tuple(sorted((f[i],f[(i+1)%4]))) for f in ff for i in range(4))
    with path.open("w") as w:
        w.write("# Original voxel boundary, units voxel cells\n")
        for v in vv:w.write("v %d %d %d\n"%v)
        for f in ff:w.write("f %d %d %d %d\n"%tuple(f))
    return {"vertices":len(vv),"quads":len(ff),"non_two_incidence_edges":sum(v!=2 for v in counts.values())}
def ray_indices(phase):
    # Disjoint 3x3 image-space blocks; held blocks never used on observed views.
    return [i for i in range(N*N) if ((i%N)//3+2*((i//N)//3))%3==phase]
TRAIN=ray_indices(0);VAL=ray_indices(1);HOLD=ray_indices(2)
assert not set(TRAIN)&set(VAL) and not set(TRAIN)&set(HOLD) and not set(VAL)&set(HOLD)
def loss(v,w,obs):
    return sum(abs(v[a][i]-w[a][i]) for a,i in obs)
def iou(a,b):
    return len(a&b)/len(a|b)
def panel(svg,arr,x,y):
    # Actual orthographic first-hit render, not hand-drawn shape.
    for i,d in enumerate(arr):
        if d==N:color="#eef2f5"
        else:
            c=round(220-6*d);color=f"#{c:02x}{min(255,c+18):02x}{min(255,c+35):02x}"
        svg.append(f'<rect x="{x+(i%N)*4}" y="{y+(i//N)*4}" width="4" height="4" fill="{color}"/>')
def review(block,k,reg,rows,vv,ss,selected,alternatives):
    labels=[k,selected]+[a for a in alternatives if a!=selected][:1]
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="600" height="430" viewBox="0 0 600 430"><rect width="600" height="430" fill="white"/>',
        f'<text x="12" y="20" font-size="13">Block {block} | {k} | {reg} | exact voxel first-hit</text>']
    for col,name in enumerate(labels):
        x=105+col*155
        svg.append(f'<text x="{x}" y="42" font-size="12">{["reference","selected","equal-fit alternative"][col]}: {name}</text>')
        for row,a in enumerate((3,4,5)):
            # held -y, +z (diagnostic), -z. +z can be used in acquisition treatment.
            if row==0:svg.append(f'<text x="8" y="{64+row*105+12}" font-size="12">{NAMES[a]}</text>')
            else:svg.append(f'<text x="8" y="{64+row*105+12}" font-size="12">{NAMES[a]}</text>')
            panel(svg,vv[name][a],x,64+row*105)
    svg.append('</svg>')
    (OUT/f"review-{block}-{k}-{reg}.svg").write_text("".join(svg))
def main():
    start=time.monotonic(); allrows=[];models=[]
    blocks=[(2,22,10,12,3,11),(3,21,13,10,2,12)]
    for block,params in enumerate(blocks):
        ss={k:shape(k,params) for k in KINDS}
        vv={k:views(ss[k]) for k in KINDS}
        tt={k:topology(ss[k]) for k in KINDS}
        assert vv["solid"]==vv["sealed"] and ss["solid"]!=ss["sealed"]
        assert signature(tt["solid"])!=signature(tt["sealed"])
        assert vv["through"][4]!=vv["blind"][4]
        assert tt["separated"]["components"]==2 and tt["bridged"]["components"]==1
        for k in KINDS:
            # independent ray algorithm across every camera and pixel
            assert all(vv[k][a][i]==independent_ray(ss[k],*DIRS[a],i%N,i//N)
                for a in range(6) for i in range(N*N))
            name=f"model-{block}-{k}.obj"
            m=mesh(ss[k],OUT/name);models.append({"block":block,"kind":k,"path":name,"params":params,"representation":REP[k],"cost":COST[k],"topology":tt[k],"mesh":m})
        train=[(a,i) for a in (0,1) for i in TRAIN]
        baseval=[(2,i) for i in VAL]
        test=[(a,i) for a in (3,5) for i in range(N*N)]+[(a,i) for a in (0,1,2,4) for i in HOLD]
        for k in KINDS:
            for reg in ("side-only","aperture-masked","aperture-visible"):
                v=list(baseval)
                if reg!="side-only":
                    for i in VAL:
                        u,w=i%N,i//N
                        in_aperture=(u-params[2])**2+(w-params[3])**2<=params[4]**2
                        if reg=="aperture-visible" or not in_aperture:v.append((4,i))
                assert not (set(train)|set(v))&set(test)
                scores={h:(loss(vv[k],vv[h],train),loss(vv[k],vv[h],v)) for h in KINDS}
                best=min(scores.values());ties=[h for h in KINDS if scores[h]==best]
                selected=min(ties,key=lambda h:(COST[h],h))
                # Observation-consistent finite hypothesis topology certificate.
                sigs=sorted(set(signature(tt[h]) for h in ties))
                decision="UNIQUE_IN_LIBRARY" if len(sigs)==1 else "UNKNOWN"
                # Freeze choice and topology equivalence class before scoring held views.
                frozen={"block":block,"reference":k,"regime":reg,"train_rays":len(train),"validation_rays":len(v),
                    "held_rays":len(test),"hypotheses":len(KINDS),"scores":scores,"ties":ties,"selected":selected,
                    "topology_decision":decision,"possible_topologies":sigs,
                    "selected_representation":REP[selected],"selected_program_cost":COST[selected]}
                frozen_sha=hashlib.sha256(json.dumps(frozen,sort_keys=True,separators=(",",":")).encode()).hexdigest()
                row=dict(frozen,frozen_sha256=frozen_sha,held_ray_abs_error=loss(vv[k],vv[selected],test),
                    voxel_iou=iou(ss[k],ss[selected]),baseline_topology_correct=signature(tt[k])==signature(tt[selected]),
                    finite_library_topology_correct=(signature(tt[k])==sigs[0]) if len(sigs)==1 else None,
                    alternative_held_errors={h:loss(vv[k],vv[h],test) for h in ties})
                assert k in ties and best==(0,0)
                assert row["finite_library_topology_correct"] is not False
                allrows.append(row)
                review(block,k,reg,allrows,vv,ss,selected,ties)
    # Exact immutable candidate library; unknown classification is not uniqueness of source construction.
    summary={}
    for reg in ("side-only","aperture-masked","aperture-visible"):
        cells=[r for r in allrows if r["regime"]==reg]
        summary[reg]={"n":len(cells),"baseline_topology_wrong":sum(not r["baseline_topology_correct"] for r in cells),
          "unknown":sum(r["topology_decision"]=="UNKNOWN" for r in cells),
          "unique_in_library":sum(r["topology_decision"]=="UNIQUE_IN_LIBRARY" for r in cells),
          "mean_selected_voxel_iou":sum(r["voxel_iou"] for r in cells)/len(cells),
          "mean_held_ray_abs_error":sum(r["held_ray_abs_error"] for r in cells)/len(cells)}
    write("models.json",models)
    write("cells.json",allrows)
    receipt={"source_sha":os.environ.get("GITHUB_SHA","UNSET"),"run_id":os.environ.get("GITHUB_RUN_ID","UNSET"),
        "design":"2 parameter blocks x 6 reference shapes x 3 observation regimes, six fixed exact hypotheses per cell; no learned parameters or optimizer; known analytic candidate library, not a population test",
        "summary":summary,"independent_ray_controls":2*6*6*N*N,"cells":len(allrows),"model_count":len(models),
        "seconds":time.monotonic()-start,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "limits":["exact discrete axis-aligned first-hit rays; no noise or perspective","truth family included in fixed library by construction","geometry-identical exterior can hide internal topology","known reference labels used only for simulation/scoring, candidate geometry parameter grid supplied equally","no native, captured, anatomical or continuous solid proof","voxel meshes shared between reference and candidate roles; recipe and source pins identify exact bytes"]}
    write("receipt.json",receipt)
    write("manifest.json",{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.iterdir()) if p.is_file()})
    print(json.dumps(receipt,sort_keys=True))
if __name__=="__main__":main()
