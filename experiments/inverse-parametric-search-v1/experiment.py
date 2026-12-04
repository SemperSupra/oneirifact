#!/usr/bin/env python3
"""Original analytic inverse experiment; no external inputs or dependencies."""
import collections, hashlib, itertools, json, os, pathlib, random, resource, subprocess, sys, tempfile, time
N=20
BUDGET=96
FAMILIES=("solid","through","blind","sealed")
ARMS=("primitive","discrete","refined")
DIRS=("xm","xp","ym","yp","zp","zm")
NEIGHBORS=((-1,0,0),(1,0,0),(0,-1,0),(0,1,0),(0,0,-1),(0,0,1))
ALL=set(itertools.product(range(N),repeat=3))
SEEDS=(62637,90173)

def enc(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(obj):
    return hashlib.sha256(enc(obj)).hexdigest()
def save(path,obj):
    pathlib.Path(path).write_bytes(enc(obj)+b"\n")
def clamp(x,a,b):
    return max(a,min(b,x))
def boxfix(b):
    ans=[]
    for lo,hi in zip(b[::2],b[1::2]):
        lo=clamp(int(lo),1,N-9)
        hi=clamp(int(hi),lo+7,N-2)
        ans.extend((lo,hi))
    return tuple(ans)
def make(f,b,cx=0,cy=0,r=0,a=0,d=0):
    b=boxfix(b)
    if f=="solid": return (f,*b,0,0,0,0,0)
    x0,x1,y0,y1,z0,z1=b
    r=clamp(int(r),1,min(4,(x1-x0-2)//2,(y1-y0-2)//2))
    cx=clamp(int(cx),x0+r+1,x1-r-1)
    cy=clamp(int(cy),y0+r+1,y1-r-1)
    if f=="through": a,d=z0,z1
    elif f=="blind": a,d=clamp(int(a),z0+1,z1-1),z1
    elif f=="sealed":
        a=clamp(int(a),z0+1,z1-2)
        d=clamp(int(d),a,z1-1)
    else: raise ValueError(f)
    return (f,*b,cx,cy,r,a,d)
def voxels(p):
    f,x0,x1,y0,y1,z0,z1,cx,cy,r,a,d=p
    v=set()
    for x in range(x0,x1+1):
        for y in range(y0,y1+1):
            cut=f!="solid" and (x-cx)**2+(y-cy)**2<=r*r
            for z in range(z0,z1+1):
                if not (cut and a<=z<=d): v.add((x,y,z))
    return v
def depths(v):
    xm,xp,ym,yp,zp,zm=([N]*(N*N) for _ in range(6))
    for x,y,z in v:
        i=y*N+z
        if x<xm[i]: xm[i]=x
        if N-1-x<xp[i]: xp[i]=N-1-x
        i=x*N+z
        if y<ym[i]: ym[i]=y
        if N-1-y<yp[i]: yp[i]=N-1-y
        i=x*N+y
        if N-1-z<zp[i]: zp[i]=N-1-z
        if z<zm[i]: zm[i]=z
    return dict(zip(DIRS,(xm,xp,ym,yp,zp,zm)))
def point(d,i,t):
    u,v=divmod(i,N)
    if d=="xm":return t,u,v
    if d=="xp":return N-1-t,u,v
    if d=="ym":return u,t,v
    if d=="yp":return u,N-1-t,v
    if d=="zp":return u,v,N-1-t
    if d=="zm":return u,v,t
    raise ValueError(d)
def partition(ds,regime):
    train=[]; val=[]; held=[]; unknown=[]
    for d in DIRS:
        for i,t in enumerate(ds[d]):
            u,v=divmod(i,N)
            phase=(u+2*v)%3
            if d=="zm" or (d=="zp" and regime=="side"):
                held.append([d,i,t])
            elif d=="zp" and regime=="masked" and 7<=u<=12:
                unknown.append([d,i])
                held.append([d,i,t])
            else:
                (train if phase==0 else val if phase==1 else held).append([d,i,t])
    def keys(rows):return {(a,b) for a,b,*_ in rows}
    assert not(keys(train)&keys(val) or keys(train)&keys(held) or keys(val)&keys(held))
    assert len(keys(train)|keys(val)|keys(held))==6*N*N
    assert not(keys(unknown)&(keys(train)|keys(val)))
    return train,val,held,unknown
def loss(ds,rows):return sum(abs(ds[d][i]-t) for d,i,t in rows)
def infer_box(train):
    ps=[point(d,i,t) for d,i,t in train if d in DIRS[:4] and t<N]
    if not ps: raise ValueError("no observed side hits")
    return boxfix(tuple(k for ax in range(3) for k in (min(p[ax] for p in ps),max(p[ax] for p in ps))))
def aperture_hint(train,b):
    x0,x1,y0,y1,z0,z1=b
    ps=[]
    for d,i,t in train:
        if d!="zp":continue
        x,y=divmod(i,N)
        if x0<x<x1 and y0<y<y1 and t>N-1-z1: ps.append((x,y,t))
    if not ps:return None
    cx=round(sum(x for x,y,t in ps)/len(ps))
    cy=round(sum(y for x,y,t in ps)/len(ps))
    r=max(1,round(max(max(x for x,y,t in ps)-min(x for x,y,t in ps),max(y for x,y,t in ps)-min(y for x,y,t in ps))/2))
    z= N-1-min(t for x,y,t in ps)
    return cx,cy,r,z+1
def jitter(b,rng):
    return boxfix(tuple(x+rng.choice((-2,-1,0,0,1,2)) for x in b))
def sample(f,b,rng,hint=None):
    if f=="solid":return make(f,b)
    x0,x1,y0,y1,z0,z1=b
    if hint is None:
        cx=rng.randint(x0+2,x1-2);cy=rng.randint(y0+2,y1-2)
        r=rng.randint(1,4);a=rng.randint(z0+1,z1-1);d=rng.randint(a,z1)
    else:
        cx,cy,r,a=hint
        cx+=rng.choice((-1,0,0,1));cy+=rng.choice((-1,0,0,1))
        r+=rng.choice((-1,0,0,1));a+=rng.choice((-2,-1,0,1,2))
        d=rng.randint(z0+1,z1-1)
    return make(f,b,cx,cy,r,a,d)
def mutate(p,b,rng):
    if rng.random()<0.20:
        return sample(rng.choice(FAMILIES),b,rng)
    f=p[0]; q=list(p[1:]); j=rng.randrange(11 if f!="solid" else 6)
    q[j]+=rng.choice((-2,-1,1,2))
    return make(f,q[:6],*q[6:])
def complexity(p):return 1 if p[0]=="solid" else 3
def solve(inp):
    train=inp["train"];val=inp["validation"]
    assert inp["schema"]=="original-observed-rays/v1"
    assert not ({(d,i) for d,i,t in train}&{(d,i) for d,i,t in val})
    assert all(d in DIRS and 0<=i<N*N and 0<=t<=N for d,i,t in train+val)
    b=infer_box(train);hint=aperture_hint(train,b);out={}
    for arm in ARMS:
        rng=random.Random(inp["search_seed"])
        records=[];seen=set(); attempts=0
        while len(records)<BUDGET:
            attempts+=1
            if attempts>20000:raise RuntimeError("unique budget exhausted")
            n=len(records)
            if n==0:p=make("solid",b)
            elif arm=="primitive":p=make("solid",jitter(b,rng))
            elif arm=="discrete" or n<24:
                f=FAMILIES[(attempts-1)%4]
                p=sample(f,b if rng.random()<0.75 else jitter(b,rng),rng)
            elif n<40 and hint is not None:
                p=sample(FAMILIES[(attempts-1)%4],b,rng,hint)
            else:
                # Reserve family-specific seeds among the elite pool.
                ordered=sorted(records,key=lambda e:(e["fit"],complexity(e["recipe"]),tuple(e["recipe"])))
                elite=ordered[:5]
                for f in FAMILIES:
                    elite+=next(([x] for x in ordered if x["recipe"][0]==f),[])
                p=mutate(tuple(rng.choice(elite)["recipe"]),b,rng)
            if p in seen:continue
            seen.add(p)
            ds=depths(voxels(p))
            records.append({"recipe":list(p),"fit":loss(ds,train)})
        # Validation scores evaluated only after search pool frozen.
        pool_sha=digest(records)
        for e in records:e["validation"]=loss(depths(voxels(e["recipe"])),val)
        best=min((e["fit"],e["validation"]) for e in records)
        ties=[e["recipe"] for e in records if (e["fit"],e["validation"])==best]
        chosen=min(ties,key=lambda p:(complexity(p),tuple(p)))
        out[arm]={"pool_sha":pool_sha,"records":records,"best":best,"ties":ties,"selected":chosen,
                  "train_evaluations":BUDGET,"validation_evaluations":BUDGET,"proposal_attempts":attempts}
    frozen={"observations_sha":digest(inp),"bbox":b,"hint":hint,"arms":out}
    return {"frozen":frozen,"frozen_sha":digest(frozen)}

def adjacent(p):
    x,y,z=p
    for a,b,c in NEIGHBORS:yield x+a,y+b,z+c
def components(points):
    left=set(points);n=0
    while left:
        n+=1;todo=[left.pop()]
        while todo:
            for q in adjacent(todo.pop()):
                if q in left:left.remove(q);todo.append(q)
    return n
def faces(v):
    for x,y,z in sorted(v):
        candidates=(
          ((x-1,y,z),((x,y,z),(x,y,z+1),(x,y+1,z+1),(x,y+1,z))),
          ((x+1,y,z),((x+1,y,z),(x+1,y+1,z),(x+1,y+1,z+1),(x+1,y,z+1))),
          ((x,y-1,z),((x,y,z),(x+1,y,z),(x+1,y,z+1),(x,y,z+1))),
          ((x,y+1,z),((x,y+1,z),(x,y+1,z+1),(x+1,y+1,z+1),(x+1,y+1,z))),
          ((x,y,z-1),((x,y,z),(x,y+1,z),(x+1,y+1,z),(x+1,y,z))),
          ((x,y,z+1),((x,y,z+1),(x+1,y,z+1),(x+1,y+1,z+1),(x,y+1,z+1))))
        for q,f in candidates:
            if q not in v:yield f
def meshstats(fs):
    edges=collections.defaultdict(list);vertices=set()
    for f in fs:
        assert len(set(f))==4
        vertices.update(f)
        for a,b in zip(f,f[1:]+f[:1]):
            edges[tuple(sorted((a,b)))].append(1 if a<b else -1)
    bad=sum(len(a)!=2 or sum(a)!=0 for a in edges.values())
    return {"vertices":len(vertices),"quads":len(fs),"edges":len(edges),"bad_oriented_edges":bad,
            "boundary_euler":len(vertices)-len(edges)+len(fs)}
def topo(v):
    m=meshstats(list(faces(v)))
    return [components(v),components(ALL-v)-1,m["boundary_euler"],m["bad_oriented_edges"]]
def write_obj(path,v):
    fs=list(faces(v));vs=sorted({p for f in fs for p in f});index={p:i+1 for i,p in enumerate(vs)}
    with path.open("w") as w:
        w.write("# Original analytic unit-grid boundary; voxel cell geometry\n")
        for p in vs:w.write("v %d %d %d\n"%p)
        for f in fs:w.write("f "+" ".join(str(index[p]) for p in f)+"\n")
    # Independent OBJ parser and edge-incidence check.
    nv=0;parsed=[]
    for line in path.read_text().splitlines():
        if line.startswith("v "):nv+=1
        if line.startswith("f "):
            a=tuple(map(int,line.split()[1:]));assert len(a)==4 and min(a)>=1 and max(a)<=nv
            parsed.append(a)
    m=meshstats(parsed);assert m==meshstats(fs)
    return m
def surface(v):return {p for p in v if any(q not in v for q in adjacent(p))}
def distance_field(s):
    d=dict.fromkeys(s,0);q=collections.deque(s)
    while q:
        p=q.popleft()
        for t in adjacent(p):
            if t in ALL and t not in d:d[t]=d[p]+1;q.append(t)
    return d
def geometry(ref,v):
    a=surface(ref);b=surface(v);da=distance_field(a);db=distance_field(b)
    x=[db[p] for p in a];y=[da[p] for p in b]
    return {"iou":len(ref&v)/len(ref|v),"missing_voxels":len(ref-v),"excess_voxels":len(v-ref),
            "surface_recall_l1_le_1":sum(t<=1 for t in x)/len(x),
            "surface_precision_l1_le_1":sum(t<=1 for t in y)/len(y),
            "bidirectional_mean_l1_voxel":(sum(x)/len(x)+sum(y)/len(y))/2,
            "bidirectional_max_l1_voxel":max(max(x),max(y))}
def review(path,items):
    # Direct SVG first-hit depth and middle-section occupancy from actual selected voxel arrays.
    scale=5;w=4*128;h=3*137+34
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="100%" height="100%" fill="#f3f5f7"/>']
    for col,(label,v) in enumerate(items):
        ds=depths(v);x0=col*128+12
        s.append(f'<text x="{x0}" y="18" font-family="sans-serif" font-size="12">{label}</text>')
        for row,d in enumerate(("zp","zm","slice")):
            y0=row*137+42
            s.append(f'<text x="{x0}" y="{y0-5}" font-family="sans-serif" font-size="10">{d}</text><rect x="{x0}" y="{y0}" width="{N*scale}" height="{N*scale}" fill="#ffffff" stroke="#9ca3af"/>')
            for x in range(N):
                for y in range(N):
                    t=0 if d=="slice" and (x,y,N//2) in v else N if d=="slice" else ds[d][x*N+y]
                    if t==N:continue
                    a=int(48+155*t/N);color=f'#{a:02x}{min(255,a+38):02x}{min(255,a+61):02x}'
                    s.append(f'<rect x="{x0+x*scale}" y="{y0+y*scale}" width="{scale}" height="{scale}" fill="{color}"/>')
    s.append("</svg>");path.write_text("".join(s))
def ref_recipe(seed,f):
    rng=random.Random(seed)
    b=tuple(k for _ in range(3) for k in (rng.randint(2,4),rng.randint(15,17)))
    x0,x1,y0,y1,z0,z1=b
    cx=(x0+x1)//2+rng.choice((-1,0,1));cy=(y0+y1)//2+rng.choice((-1,0,1))
    r=rng.randint(2,4)
    a=z1-rng.randint(3,6) if f=="blind" else z0+rng.randint(2,3)
    d=z1-rng.randint(2,3)
    return make(f,b,cx,cy,r,a,d)
def controls():
    b=(2,16,2,16,2,16)
    ps=[make(f,b,9,9,3,7,12) for f in FAMILIES]
    vs=[voxels(p) for p in ps];ds=[depths(v) for v in vs]
    sig=[topo(v) for v in vs]
    assert sig==[[1,0,2,0],[1,0,0,0],[1,0,2,0],[1,1,4,0]],sig
    assert ds[0]==ds[3]
    assert all(ds[0][d]==ds[1][d] for d in DIRS[:4])
    assert ds[1]["zp"]!=ds[0]["zp"]
    for v in vs:
        for d in DIRS:
            arr=depths(v)[d]
            for i,t in enumerate(arr):
                oracle=next((k for k in range(N) if point(d,i,k) in v),N)
                assert t==oracle
    return {"topology":sig,"independent_ray_checks":4*6*N*N,"sealed_observational_equivalence":True}
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic();save(root/"controls.json",controls())
    rows=[];case=0
    for block,seed in enumerate(SEEDS):
        for family in FAMILIES:
            p=ref_recipe(seed+1009*FAMILIES.index(family),family);v=voxels(p);ds=depths(v);rt=topo(v)
            for regime in ("side","visible","masked"):
                dest=root/f"cell-{case:02d}";dest.mkdir()
                train,val,held,unknown=partition(ds,regime)
                inp={"schema":"original-observed-rays/v1","search_seed":300000+case,"train":train,"validation":val}
                # Child receives only observed rays. This is interface separation, not a hostile-code sandbox.
                with tempfile.TemporaryDirectory() as td:
                    a=pathlib.Path(td)/"observed.json";b=pathlib.Path(td)/"frozen.json"
                    save(a,inp)
                    subprocess.run([sys.executable,__file__,"--solve",str(a),str(b)],check=True,timeout=60)
                    frozen=json.loads(b.read_text())
                assert frozen["frozen_sha"]==digest(frozen["frozen"])
                assert frozen["frozen"]["observations_sha"]==digest(inp)
                save(dest/"observed.json",inp);save(dest/"selection.json",frozen)
                # Record reference and held truth only after solver exit and frozen digest.
                save(dest/"reference.json",{"recipe":p,"topology":rt,"seed":seed+1009*FAMILIES.index(family),"held":held,"unknown":unknown})
                refmesh=write_obj(dest/"reference.obj",v)
                models=[("Reference",v)]
                topology_cache={}
                for arm in ARMS:
                    ar=frozen["frozen"]["arms"][arm]
                    rr=ar["records"]
                    assert len(rr)==len({tuple(e["recipe"]) for e in rr})==BUDGET
                    assert digest([{"recipe":e["recipe"],"fit":e["fit"]} for e in rr])==ar["pool_sha"]
                    assert tuple(ar["best"])==min((e["fit"],e["validation"]) for e in rr)
                    assert ar["ties"]==[e["recipe"] for e in rr if (e["fit"],e["validation"])==tuple(ar["best"])]
                    q=ar["selected"];w=voxels(q);wd=depths(w);wt=topo(w)
                    assert loss(wd,train)==ar["best"][0] and loss(wd,val)==ar["best"][1]
                    for tie in ar["ties"]:
                        key=tuple(tie)
                        if key not in topology_cache:topology_cache[key]=tuple(topo(voxels(tie)))
                    ts=sorted(set(topology_cache[tuple(tie)] for tie in ar["ties"]))
                    ms=write_obj(dest/(arm+".obj"),w)
                    row={"cell":case,"block":block,"reference_family":family,"regime":regime,"arm":arm,
                         "reference_recipe":p,"selected_recipe":q,"reference_topology":rt,"selected_topology":wt,
                         "topology_correct":wt==rt,"family_correct":q[0]==p[0],
                         "topology_set":[list(t) for t in ts],"topology_unique_in_pool":len(ts)==1,
                         "topology_set_contains_reference":tuple(rt) in ts,"ties":len(ar["ties"]),
                         "fit_loss":ar["best"][0],"validation_loss":ar["best"][1],"held_loss":loss(wd,held),
                         "held_rays":len(held),"train_rays":len(train),"validation_rays":len(val),
                         "unknown_rays":len(unknown),"train_evaluations":BUDGET,"validation_evaluations":BUDGET,
                         "proposal_attempts":ar["proposal_attempts"],"mesh":ms,"reference_mesh":refmesh,
                         "choice_sha":frozen["frozen_sha"],**geometry(v,w)}
                    rows.append(row);models.append((arm,w))
                review(dest/"comparison.svg",models);save(dest/"results.json",rows[-3:]);case+=1
    assert len(rows)==72 and all(r["train_evaluations"]==r["validation_evaluations"]==BUDGET for r in rows)
    # Descriptive paired summaries; no tuning or production threshold from these held views.
    summary={}
    for arm in ARMS:
        summary[arm]={}
        for regime in ("all","side","visible","masked"):
            a=[r for r in rows if r["arm"]==arm and (regime=="all" or r["regime"]==regime)]
            summary[arm][regime]={"n":len(a),"mean_iou":sum(r["iou"] for r in a)/len(a),
              "topology_correct":sum(r["topology_correct"] for r in a),"family_correct":sum(r["family_correct"] for r in a),
              "unique_topology":sum(r["topology_unique_in_pool"] for r in a),
              "false_unique_topology":sum(r["topology_unique_in_pool"] and not r["topology_correct"] for r in a),
              "set_contains_reference":sum(r["topology_set_contains_reference"] for r in a),
              "mean_held_l1":sum(r["held_loss"]/r["held_rays"] for r in a)/len(a),
              "mean_boundary_l1":sum(r["bidirectional_mean_l1_voxel"] for r in a)/len(a),
              "bad_oriented_edges":sum(r["mesh"]["bad_oriented_edges"] for r in a)}
    report={"scope":"original synthetic finite voxel CSG unknown integer parameters; no real or native qualification",
            "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
            "python":sys.version,"grid":N,"seeds":SEEDS,"cells":case,"rows":len(rows),
            "train_evaluations":len(rows)*BUDGET,"validation_evaluations":len(rows)*BUDGET,
            "wall_seconds":time.monotonic()-start,"parent_peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "summary":summary,"results":rows}
    save(root/"report.json",report)
    save(root/"manifest.json",{str(f.relative_to(root)):{"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()} for f in sorted(root.rglob("*")) if f.is_file()})
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--solve":
        save(sys.argv[3],solve(json.loads(pathlib.Path(sys.argv[2]).read_text())))
    else:main(pathlib.Path(sys.argv[1]))
