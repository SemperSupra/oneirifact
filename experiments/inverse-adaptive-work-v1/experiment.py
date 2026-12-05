#!/usr/bin/env python3
"""Prospective work-count-matched adaptive search. Original finite CSG."""
import hashlib,json,math,pathlib,random,resource,statistics,subprocess,sys,tempfile,time
import donor as d
N=d.N
SEEDS=(13579,82721)
REGIMES=("clear","stripe","stripe_outlier")
ARMS=("discrete","fixed","adaptive")
BUDGET=96
CHUNK=24
PIN="c8ebc5f64e0ed5dca5ae7b42e5b3a54838daa53d56053668eb3d43250b1d6caa"
PERM={0:(2,0,1),1:(1,2,0),2:(0,1,2)}
def rot(p,a):return tuple(p[i] for i in PERM[a])
def world_key(k,i,a):
    p=rot(d.point(k,i,0),a);ax=PERM[a].index("xyz".index(k[0]))
    uv=[p[j] for j in range(3) if j!=ax]
    return "xyz"[ax]+k[1],uv[0]*N+uv[1]
MAP={a:{world_key(k,i,a):(k,i) for k in d.DIRS for i in range(N*N)} for a in range(3)}
def canonical(rows,a):return [[*MAP[a][(k,i)],t] for k,i,t in rows]
def vox(q):return {rot(v,q[0]) for v in d.voxels(q[1])}
def rec(q):return [q[0],list(q[1])]
def recipe(e):return e["recipe"][0],tuple(e["recipe"][1])
def sig(q):return {"solid":(1,0,2,0),"blind":(1,0,2,0),"through":(1,0,0,0),"sealed":(1,1,4,0)}[q[1][0]]
def first(p,k,i):
    # All bore footprints lie strictly inside the outer x/y rectangle.
    f,x0,x1,y0,y1,z0,z1,cx,cy,r,a,b=p;u,v=divmod(i,N)
    if k[0]=="x":
        if not(y0<=u<=y1 and z0<=v<=z1):return N
        return x0 if k=="xm" else N-1-x1
    if k[0]=="y":
        if not(x0<=u<=x1 and z0<=v<=z1):return N
        return y0 if k=="ym" else N-1-y1
    if not(x0<=u<=x1 and y0<=v<=y1):return N
    cut=f!="solid" and (u-cx)**2+(v-cy)**2<=r*r
    if k=="zp":
        if cut and b==z1:return N if a==z0 else N-a
        return N-1-z1
    if cut and a==z0:return N if b==z1 else b+1
    return z0
def loss(q,rows):
    a,p=q
    return sum(abs(first(p,*MAP[a][(k,i)])-t) for k,i,t in rows)
def anchor(rows,a):
    ct=canonical(rows,a);b=list(d.infer_box(ct))
    for ax in range(3):
        for side in range(2):
            k="xyz"[ax]+("m" if side==0 else "p")
            hits=[t if side==0 else N-1-t for kk,i,t in ct if kk==k and t<N]
            if hits:b[2*ax+side]=int(round(statistics.median(hits)))
    b=d.boxfix(b)
    return b,d.aperture_hint(ct,b)
def norm(a,p):
    if p[0]!="solid":return a,p
    corners=[rot((x,y,z),a) for x in (p[1],p[2]) for y in (p[3],p[4]) for z in (p[5],p[6])]
    return 2,d.make("solid",tuple(k for ax in range(3) for k in (min(v[ax] for v in corners),max(v[ax] for v in corners))))
def observe(ds,seed,regime):
    rng=random.Random(seed);off=rng.randint(3,12)
    draws={(k,i):(rng.choices((-1,0,1),weights=(1,3,1))[0],rng.random(),rng.choice((-5,5))) for k in d.DIRS for i in range(N*N)}
    tr=[];va=[];he=[];missing=[];changed=0
    for k in d.DIRS:
        for i,t in enumerate(ds[k]):
            u,v=divmod(i,N);phase=(u+2*v)%3
            if k=="zm" or phase==2:he.append([k,i,t]);continue
            if regime!="clear" and off<=u<off+5:missing.append([k,i]);he.append([k,i,t]);continue
            q=t
            if regime=="stripe_outlier" and t<N:
                j,c,o=draws[k,i];q=d.clamp(t+(o if c<.12 else j),0,N-1)
            changed+=q!=t
            (tr if phase==0 else va).append([k,i,q])
    parts=[{tuple(row[:2]) for row in x} for x in (tr,va,he)]
    assert sum(map(len,parts))==len(set.union(*parts))==6*N*N
    return tr,va,he,missing,changed,off
def choose_key(e):return (e["fit"],d.complexity(e["recipe"][1]),e["recipe"])
def arm_solve(inp,arm,anchors):
    tr=inp["train"];va=inp["validation"];started=time.monotonic()
    rngs={m:random.Random(inp["search_seed"]+(0 if m=="explore" else 7919)) for m in ("explore","refine")}
    attempts={m:0 for m in rngs};counts={m:0 for m in rngs};gain={m:0 for m in rngs}
    seen=set();rr=[];trace=[]
    for block in range(4):
        if arm=="discrete":mode="explore"
        elif arm=="fixed":mode="explore" if block<2 else "refine"
        elif block<2:mode=("explore","refine")[block]
        else:
            # Choose based only on previously measured fit improvement.
            mode=min(gain,key=lambda m:(-gain[m],counts[m],m))
        rng=rngs[mode];before=min((e["fit"] for e in rr),default=None);prior=len(rr)
        while len(rr)<prior+CHUNK:
            attempts[mode]+=1;j=attempts[mode]
            if sum(attempts.values())>15000:raise RuntimeError("proposal exhaustion "+arm+" "+mode)
            a=(j-1)%3;f=d.FAMILIES[((j-1)//3)%4];b,hint=anchors[a]
            if not rr:a=2;p=d.make("solid",anchors[a][0])
            elif mode=="explore" or rng.random()<.20:
                bb=b if rng.random()<.70 else d.jitter(b,rng)
                p=d.sample(f,bb,rng,hint if hint is not None and rng.random()<.5 else None)
            else:
                ordered=sorted(rr,key=choose_key);elite=ordered[:5]
                for fam in d.FAMILIES:elite+=next(([e] for e in ordered if e["recipe"][1][0]==fam),[])
                a,p=recipe(rng.choice(elite))
                if rng.random()<.12:a=rng.randrange(3)
                p=d.mutate(p,anchors[a][0],rng)
            q=norm(a,p)
            if q in seen:continue
            seen.add(q);rr.append({"recipe":rec(q),"fit":loss(q,tr),"mode":mode,"block":block})
        after=min(e["fit"] for e in rr)
        baseline=rr[0]["fit"] if before is None else before
        gain[mode]=baseline-after;counts[mode]+=CHUNK
        trace.append({"block":block,"mode":mode,"before":before,"after":after,"gain":gain[mode],"counts":dict(counts),"last_gains":dict(gain)})
    assert len(rr)==len(seen)==BUDGET
    frozen_pool=d.digest(rr)
    for e in rr:e["validation"]=loss(recipe(e),va)
    winner=min(rr,key=lambda e:(e["fit"],e["validation"],d.complexity(e["recipe"][1]),e["recipe"]))
    ties=[e["recipe"] for e in rr if (e["fit"],e["validation"])==(winner["fit"],winner["validation"])]
    return {"records":rr,"pool_sha":frozen_pool,"selected":winner["recipe"],"ties":ties,"trace":trace,"counts":counts,"attempts":attempts,
            "fit_ray_queries":len(tr)*BUDGET,"validation_ray_queries":len(va)*BUDGET,"seconds":time.monotonic()-started}
def solve(inp):
    tr=inp["train"];va=inp["validation"]
    assert not ({tuple(x[:2]) for x in tr}&{tuple(x[:2]) for x in va})
    anchors=[anchor(tr,a) for a in range(3)]
    arms={arm:arm_solve(inp,arm,anchors) for arm in ARMS}
    assert all(arms[m]["records"][:CHUNK]==arms["discrete"]["records"][:CHUNK] for m in ARMS)
    f={"observations_sha":d.digest(inp),"anchors":anchors,"arms":arms}
    return {"frozen":f,"frozen_sha":d.digest(f)}
def controls():
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==PIN
    c=d.controls();rng=random.Random(3017);checks=0
    for a in range(3):
        assert len(MAP[a])==6*N*N
        for f in d.FAMILIES:
            for j in range(5):
                p=d.sample(f,d.ref_recipe(5501+j,"solid")[1:7],rng)
                q=(a,p);ds=d.depths(vox(q))
                for k in d.DIRS:
                    for i,t in enumerate(ds[k]):
                        assert first(p,*MAP[a][(k,i)])==t
                        checks+=1
    return {"donor":c,"analytic_vs_voxel_ray_checks":checks}
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic();d.save(root/"controls.json",controls())
    rows=[];case=0
    for si,seed in enumerate(SEEDS):
        for fi,f in enumerate(d.FAMILIES):
            q=((si+fi)%3,d.ref_recipe(seed+1009*fi,f));v=vox(q);ds=d.depths(v);rt=tuple(d.topo(v));assert rt==sig(q)
            masked=None
            for regime in REGIMES:
                dst=root/f"cell-{case:02d}";dst.mkdir()
                tr,va,he,missing,changed,off=observe(ds,seed+503*fi,regime)
                if regime=="stripe":masked=([x[:2] for x in tr],[x[:2] for x in va],he,missing,off)
                if regime=="stripe_outlier":assert masked==([x[:2] for x in tr],[x[:2] for x in va],he,missing,off)
                inp={"train":tr,"validation":va,"search_seed":seed*100+fi};d.save(dst/"observed.json",inp)
                with tempfile.TemporaryDirectory() as td:
                    ip=pathlib.Path(td)/"obs.json";op=pathlib.Path(td)/"frozen.json";d.save(ip,inp)
                    subprocess.run([sys.executable,__file__,"--solve",str(ip),str(op)],check=True,timeout=80)
                    fr=json.loads(op.read_text())
                assert fr["frozen_sha"]==d.digest(fr["frozen"]) and fr["frozen"]["observations_sha"]==d.digest(inp)
                d.save(dst/"selection.json",fr)
                d.save(dst/"reference.json",{"recipe":rec(q),"topology":rt,"held":he,"missing":missing,"changed":changed,"offset":off})
                d.write_obj(dst/"reference.obj",v);models=[("Reference",v)]
                for arm in ARMS:
                    ar=fr["frozen"]["arms"][arm];rr=ar["records"]
                    assert len(rr)==len({recipe(e) for e in rr})==BUDGET
                    assert d.digest([{k:v for k,v in e.items() if k!="validation"} for e in rr])==ar["pool_sha"]
                    assert ar["fit_ray_queries"]==len(tr)*BUDGET and ar["validation_ray_queries"]==len(va)*BUDGET
                    z=ar["selected"];zz=(z[0],tuple(z[1]));w=vox(zz);wd=d.depths(w);wt=tuple(d.topo(w))
                    assert wt==sig(zz)
                    best=min(rr,key=lambda e:(e["fit"],e["validation"],d.complexity(e["recipe"][1]),e["recipe"]))
                    assert z==best["recipe"] and d.loss(wd,tr)==best["fit"] and d.loss(wd,va)==best["validation"]
                    mesh=d.write_obj(dst/(arm+".obj"),w)
                    row={"cell":case,"seed":seed,"family":f,"regime":regime,"arm":arm,"selected":z,"topology_correct":wt==rt,"family_correct":z[1][0]==f,
                         "topology_set":[list(x) for x in sorted({sig((x[0],tuple(x[1]))) for x in ar["ties"]})],
                         "held_l1":d.loss(wd,he)/len(he),"fit":best["fit"],"validation":best["validation"],"choice_sha":fr["frozen_sha"],
                         "fit_ray_queries":ar["fit_ray_queries"],"validation_ray_queries":ar["validation_ray_queries"],"attempts":ar["attempts"],"counts":ar["counts"],"trace":ar["trace"],"seconds":ar["seconds"],
                         "bad_edges":mesh["bad_oriented_edges"],**d.geometry(v,w)}
                    rows.append(row);models.append((arm,w))
                assert len({(x["fit_ray_queries"],x["validation_ray_queries"]) for x in rows[-3:]})==1
                d.review(dst/"comparison.svg",models);d.save(dst/"results.json",rows[-3:]);case+=1
    assert case==24 and len(rows)==72
    summary={}
    for arm in ARMS:
        for regime in ("all",*REGIMES):
            a=[r for r in rows if r["arm"]==arm and (regime=="all" or r["regime"]==regime)]
            summary[f"{arm}/{regime}"]={"n":len(a),"mean_iou":sum(r["iou"] for r in a)/len(a),"mean_held_l1":sum(r["held_l1"] for r in a)/len(a),
                "correct_topology":sum(r["topology_correct"] for r in a),"correct_family":sum(r["family_correct"] for r in a),"seconds":sum(r["seconds"] for r in a),
                "attempts":sum(sum(r["attempts"].values()) for r in a),"explore":sum(r["counts"]["explore"] for r in a),"refine":sum(r["counts"]["refine"] for r in a),
                "fit_ray_queries":sum(r["fit_ray_queries"] for r in a),"validation_ray_queries":sum(r["validation_ray_queries"] for r in a),
                "bad_edges":sum(r["bad_edges"] for r in a)}
    report={"scope":"original synthetic finite CSG; exact matched ray query count not matched total wall or actual CPU instructions","source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),"donor_sha256":PIN,"seeds":SEEDS,"cells":case,"source_shapes":8,
            "distinct_candidates_per_arm_cell":BUDGET,"total_candidates":case*3*BUDGET,"summary":summary,"wall_seconds":time.monotonic()-start,
            "child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,"results":rows}
    d.save(root/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--solve":d.save(sys.argv[3],solve(json.loads(pathlib.Path(sys.argv[2]).read_text())))
    else:main(pathlib.Path(sys.argv[1]))
