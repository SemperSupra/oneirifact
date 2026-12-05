#!/usr/bin/env python3
"""Sound, conservative Boolean-domain propagation, finite homogeneous voxel grid."""
import collections,hashlib,itertools,json,pathlib,random,resource,subprocess,sys,time
import donor as d
N=d.N
PIN="c8ebc5f64e0ed5dca5ae7b42e5b3a54838daa53d56053668eb3d43250b1d6caa"
SEEDS=(19417,63841,90121)
FAMILIES=("solid","through","sealed","compound")
REGIMES=("clear","stripe","stripe_noise")
OPT=("O:xm","O:yp","O:zp","O:xp","O:ym","O:zm")
TRANS=("T:xm","T:ym","T:zp")
ORDERS={"optical":OPT,"mixed":("O:xm","T:ym","O:zp","T:zp","O:yp","T:xm"),"late_transmission":("O:xm","O:yp","O:zp","T:xm","T:ym","T:zp")}
KEYS=OPT+TRANS
GRID=tuple(itertools.product(range(N),repeat=3))
INDEX={p:i for i,p in enumerate(GRID)}
RAYS={(k,i):tuple(INDEX[d.point(k[2:],i,t)] for t in range(N)) for k in KEYS for i in range(N*N)}
def prediction(v):
    ds=d.depths(v)
    out={"O:"+k:ds[k] for k in d.DIRS}
    tx=[0]*(N*N);ty=[0]*(N*N);tz=[0]*(N*N)
    for x,y,z in v:tx[y*N+z]+=1;ty[x*N+z]+=1;tz[x*N+y]+=1
    out.update({"T:xm":tx,"T:ym":ty,"T:zp":tz})
    return out
def truth(seed,f):
    p=d.ref_recipe(seed,"solid" if f=="compound" else f);v=d.voxels(p)
    if f=="compound":
        # Deliberately outside simple single-cut CSG grammar: two hidden
        # separated cavities and an exterior protrusion, no source passed to solver.
        x0,x1,y0,y1,z0,z1=p[1:7]
        cavities=((x0+2,y0+2,z0+2),(x1-2,y1-2,z1-2))
        assert all(q in v and all(w in v for w in d.adjacent(q)) for q in cavities)
        v=v-set(cavities)
        v|={(x1+1,y,z) for y in range(y0+2,y0+5) for z in range(z0+2,z0+5)}
    return v
def sample(v,seed,regime):
    pr=prediction(v);rr=random.Random(seed)
    offsets={k:rr.randint(3,12) for k in d.DIRS}
    noises={(k,i):rr.choice((-1,0,0,0,1)) for k in KEYS for i in range(N*N)}
    obs={}
    for k in KEYS:
        arr=[]
        for i,t in enumerate(pr[k]):
            if regime!="clear" and offsets[k[2:]]<=i//N<offsets[k[2:]]+5:continue
            val=t
            if regime=="stripe_noise":
                if k[0]=="T":val=d.clamp(t+noises[k,i],0,N)
                elif t<N:val=d.clamp(t+noises[k,i],0,N-1)
            arr.append([i,val])
        obs[k]=arr
    assert len(set(map(len,obs.values())))==1
    return obs,offsets
class Conflict(Exception):pass
def constraints(k,i,val,eps):
    ray=RAYS[k,i]
    if k[0]=="T":
        lo=max(0,val-eps);hi=min(N,val+eps)
        return [(ray,lo,hi)]
    if val==N:return [(ray,0,0)]
    lo=max(0,val-eps);hi=min(N-1,val+eps)
    out=[(ray[lo:hi+1],1,hi-lo+1)]
    if lo:out.append((ray[:lo],0,0))
    return out
def propagate(state,cs):
    # All constraints are cardinality intervals. No optimization, no
    # shape priors: only logically forced Boolean domains are assigned.
    queue=collections.deque(range(len(cs)));queued=set(queue);inc=collections.defaultdict(list)
    for j,(ray,lo,hi) in enumerate(cs):
        assert 0<=lo<=hi<=len(ray)
        for q in ray:inc[q].append(j)
    visits=0;assignments=0
    while queue:
        j=queue.popleft();queued.remove(j);ray,lo,hi=cs[j];visits+=1
        ones=sum(state[q]==1 for q in ray);unknown=[q for q in ray if state[q]==-1]
        if ones>hi or ones+len(unknown)<lo:raise Conflict((j,lo,hi,ones,len(unknown)))
        if not unknown:continue
        value=0 if ones==hi else 1 if ones+len(unknown)==lo else -1
        if value==-1:continue
        for q in unknown:
            state[q]=value;assignments+=1
            for z in inc[q]:
                if z not in queued:queue.append(z);queued.add(z)
    return visits,assignments
def solve(inp):
    eps=inp["eps"];obs=inp["observations"];out={}
    for mode,order in ORDERS.items():
        state=[-1]*len(GRID);cs=[];steps=[];rays=0
        for k in order:
            new=[c for i,val in obs[k] for c in constraints(k,i,val,eps)]
            cs.extend(new);rays+=len(obs[k]);prev=state[:]
            visits,assigns=propagate(state,cs)
            assert all(p==-1 or p==q for p,q in zip(prev,state))
            steps.append({"key":k,"rays":rays,"constraint_count":len(cs),"visits":visits,"new_assignments":assigns,"state":state[:],"state_sha":d.digest(state)})
        out[mode]=steps
    # Separate all nine observations, not the matched six-view comparison.
    state=[-1]*len(GRID);cs=[c for k in KEYS for i,val in obs[k] for c in constraints(k,i,val,eps)]
    visits,assigns=propagate(state,cs)
    f={"input_sha":d.digest(inp),"policies":out,"all_nine":{"state":state,"state_sha":d.digest(state),"rays":sum(len(obs[k]) for k in KEYS),"visits":visits,"new_assignments":assigns}}
    return {"frozen":f,"frozen_sha":d.digest(f)}
def evaluate(s,v):
    # Withheld ground truth independent of inference. Known lower and
    # upper masks, not a reconstruction guess or an exhaustive SAT proof.
    bad=sum(t!=-1 and t!=int(q in v) for q,t in zip(GRID,s))
    return {"known_occupied":s.count(1),"known_empty":s.count(0),"unknown":s.count(-1),
        "false_commitments":bad,"coverage":1-s.count(-1)/len(s),"truth_occupied":len(v)}
def review(path,v,states):
    size=8;panel=N*size+28;w=panel*(len(states)+1);h=3*(N*size+26)+22
    colors={-1:"#e1b54d",0:"#edf2f7",1:"#263b53"}
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="100%" height="100%" fill="white"/>']
    views=[("Truth",[int(q in v) for q in GRID])]+list(states.items())
    for col,(name,s) in enumerate(views):
        x0=col*panel+10;parts.append(f'<text x="{x0}" y="15" font-size="12">{name}</text>')
        for row,z in enumerate((N//3,N//2,2*N//3)):
            y0=row*(N*size+26)+32
            parts.append(f'<text x="{x0}" y="{y0-4}" font-size="11">z={z}</text>')
            for x,y in itertools.product(range(N),repeat=2):
                c=colors[s[INDEX[x,y,z]]]
                parts.append(f'<rect x="{x0+x*size}" y="{y0+y*size}" width="{size}" height="{size}" fill="{c}"/>')
    parts.append('</svg>');path.write_text(''.join(parts))
def control():
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==PIN
    c=d.controls()
    # Full exact direct-ray witness with both first hits and sums.
    v=truth(SEEDS[0],"compound");pr=prediction(v);checks=0
    for k in KEYS:
        for i,t in enumerate(pr[k]):
            bits=[GRID[q] in v for q in RAYS[k,i]]
            direct=bits.index(True) if k[0]=="O" and any(bits) else N if k[0]=="O" else sum(bits)
            assert direct==t;checks+=1
    # Contradictory empty and occupied one-cell interval.
    try:propagate([-1]*len(GRID),[((0,),0,0),((0,),1,1)])
    except Conflict:pass
    else:raise AssertionError("contradiction missed")
    # Identical orthogonal optical and transmission projections but
    # different internal 6-connected cavity counts; the unknown must survive.
    box=d.voxels(d.make("solid",(2,16,2,16,2,16)))
    parity=[set(),set()]
    for i,j,k in itertools.product(range(2),repeat=3):parity[(i+j+k)%2].add((8+2*i,8+2*j,8+2*k))
    shared={(7,8,8)};a=box-(parity[0]|shared);b=box-(parity[1]|shared)
    assert a!=b and prediction(a)==prediction(b) and d.topo(a)!=d.topo(b)
    obs,off=sample(a,37,"clear");f=solve({"eps":0,"observations":obs})["frozen"];s=f["all_nine"]["state"]
    assert all(s[INDEX[q]]==-1 for q in a^b)
    assert evaluate(s,a)["false_commitments"]==evaluate(s,b)["false_commitments"]==0
    return c,checks,a,b,s,{"topology_a":d.topo(a),"topology_b":d.topo(b),"identical_observation_values":len(KEYS)*N*N,"symmetric_difference_voxels":len(a^b),"unknown_on_difference":sum(s[INDEX[q]]==-1 for q in a^b),"all_nine_unknown":s.count(-1)}
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic();c,checks,aa,bb,ss,sw=control()
    d.save(root/"controls.json",{"donor":c,"independent_direct_rays":checks,"contradiction_detected":True,"switching":sw})
    w=root/"switching";w.mkdir();d.write_obj(w/"a.obj",aa);d.write_obj(w/"b.obj",bb);review(w/"review.svg",aa,{"same projections bound":ss,"Alternative":[int(q in bb) for q in GRID]})
    rows=[];case=0
    for seed,f in itertools.product(SEEDS,FAMILIES):
        v=truth(seed+1009*FAMILIES.index(f),f);pr=prediction(v);prior=None
        for regime in REGIMES:
            dst=root/f"cell-{case:02d}";dst.mkdir()
            obs,off=sample(v,seed+503*FAMILIES.index(f),regime)
            ids={k:[i for i,t in x] for k,x in obs.items()}
            if regime=="stripe":prior=ids
            if regime=="stripe_noise":assert prior==ids
            inp={"eps":1 if regime=="stripe_noise" else 0,"observations":obs};d.save(dst/"observed.json",inp)
            # Pure inference function gets only measured values and bound.
            fr=solve(inp);assert fr["frozen_sha"]==d.digest(fr["frozen"])
            d.save(dst/"inference.json",fr)
            d.write_obj(dst/"reference.obj",v)
            d.save(dst/"reference.json",{"seed":seed,"family":f,"regime":regime,"offsets":off,"topology":d.topo(v),"occupied":sorted(v)})
            s=fr["frozen"];states={}
            for mode,steps in s["policies"].items():
                for j,t in enumerate(steps):
                    assert t["state_sha"]==d.digest(t["state"])
                    met=evaluate(t["state"],v);assert met["false_commitments"]==0
                    rows.append({"cell":case,"family":f,"regime":regime,"mode":mode,"step":j+1,"key":t["key"],"rays":t["rays"],"visits":t["visits"],"frozen_sha":fr["frozen_sha"],**met})
                states[mode]=steps[-1]["state"]
            t=s["all_nine"];met=evaluate(t["state"],v);assert met["false_commitments"]==0
            rows.append({"cell":case,"family":f,"regime":regime,"mode":"all_nine","step":9,"key":"all","rays":t["rays"],"visits":t["visits"],"frozen_sha":fr["frozen_sha"],**met})
            states["all_nine"]=t["state"];review(dst/"review.svg",v,states)
            for j in range(1,7):assert len({r["rays"] for r in rows[-19:] if r["step"]==j})==1
            d.save(dst/"results.json",rows[-19:]);case+=1
    assert case==36 and len(rows)==36*19
    summary={}
    for mode in (*ORDERS,"all_nine"):
        for step in (range(1,7) if mode!="all_nine" else (9,)):
            for regime in ("all",*REGIMES):
                a=[r for r in rows if r["mode"]==mode and r["step"]==step and (regime=="all" or r["regime"]==regime)]
                summary[f"{mode}/{step}/{regime}"]={"n":len(a),"mean_coverage":sum(r["coverage"] for r in a)/len(a),"mean_unknown":sum(r["unknown"] for r in a)/len(a),"false_commitments":sum(r["false_commitments"] for r in a),"rays":sum(r["rays"] for r in a),"visits":sum(r["visits"] for r in a)}
    report={"scope":"finite Boolean voxel domain propagation, conservative known masks under declared exact/bounded measurements; not complete inference or physical qualification",
        "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        "donor_sha256":PIN,"seeds":SEEDS,"groups":12,"cells":case,"rows":len(rows),"voxel_domain_values_checked":len(rows)*len(GRID),"switching":sw,"summary":summary,
        "wall_seconds":time.monotonic()-start,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"results":rows}
    d.save(root/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
if __name__=="__main__":main(pathlib.Path(sys.argv[1]))
