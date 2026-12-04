#!/usr/bin/env python3
"""Original prospective portfolio DOE reusing the exact public parametric donor."""
import hashlib, json, math, pathlib, random, resource, subprocess, sys, tempfile, time
import donor as d

N=d.N
BUDGET=96
ARMS=("discrete","refined","portfolio")
SEEDS=(37421,59773)
REGIMES=("complete","masked","masked_noise")
DONOR_SHA="c8ebc5f64e0ed5dca5ae7b42e5b3a54838daa53d56053668eb3d43250b1d6caa"
# Proper cyclic axis permutations, canonical bore z becomes world axis a.
PERM={0:(2,0,1),1:(1,2,0),2:(0,1,2)}
def rotate(p,a):return tuple(p[i] for i in PERM[a])
def world_key(direction,i,a):
    p=rotate(d.point(direction,i,0),a)
    ax=PERM[a].index("xyz".index(direction[0]))
    uv=[p[j] for j in range(3) if j!=ax]
    return "xyz"[ax]+direction[1],uv[0]*N+uv[1]
MAP={a:{world_key(direction,i,a):(direction,i) for direction in d.DIRS for i in range(N*N)} for a in range(3)}
def canonical(rows,a):
    return [[*MAP[a][(direction,i)],t] for direction,i,t in rows]
def voxels(q):
    a,p=q
    return {rotate(v,a) for v in d.voxels(p)}
def topology_signature(q):
    # Grammar-specific predicted signature; verify selected mesh independently.
    return {"solid":(1,0,2,0),"blind":(1,0,2,0),"through":(1,0,0,0),"sealed":(1,1,4,0)}[q[1][0]]
def serialize(q):return [q[0],list(q[1])]
def recipe(e):return (e["recipe"][0],tuple(e["recipe"][1]))
def complexity(q):return d.complexity(q[1])
def key(e):return (e["fit"],complexity(recipe(e)),recipe(e))
def observations(ds,regime,seed):
    rng=random.Random(seed)
    offset=rng.randint(3,12)
    train=[];val=[];held=[];missing=[];altered=0
    for direction in d.DIRS:
        for i,t in enumerate(ds[direction]):
            u,v=divmod(i,N)
            if direction=="zm" or (u+2*v)%3==2:
                held.append([direction,i,t]);continue
            if regime!="complete" and offset<=u<offset+5:
                missing.append([direction,i]);held.append([direction,i,t]);continue
            obs=t
            if regime=="masked_noise" and t<N:
                obs=d.clamp(t+rng.choices((-1,0,1),weights=(1,3,1))[0],0,N-1)
                altered+=obs!=t
            (train if (u+2*v)%3==0 else val).append([direction,i,obs])
    partitions=[{tuple(row[:2]) for row in rows} for rows in (train,val,held)]
    assert sum(map(len,partitions))==len(set.union(*partitions))==6*N*N
    assert not(set(map(tuple,missing))&(partitions[0]|partitions[1]))
    return train,val,held,missing,altered,offset
def initial_seed_due(stage_count,total_count):
    return stage_count==0 and total_count==0

def solve(inp):
    train=inp["train"];val=inp["validation"]
    assert inp["schema"]=="original-portfolio-observation/v1"
    assert not ({tuple(x[:2]) for x in train}&{tuple(x[:2]) for x in val})
    bounds={};hints={}
    for a in range(3):
        ct=canonical(train,a);bounds[a]=d.infer_box(ct);hints[a]=d.aperture_hint(ct,bounds[a])
    results={}
    for arm in ARMS:
        started=time.monotonic();records=[];seen=set();attempts=0;stage_counts=[]
        stages=[("discrete",96)] if arm=="discrete" else [("refined",96)] if arm=="refined" else [("discrete",48),("refined",48)]
        for mode,limit in stages:
            # First discrete proposals share seed with standalone discrete. Refined
            # uses a separate deterministic stream; portfolio excludes duplicates.
            rng=random.Random(inp["search_seed"]+(0 if mode=="discrete" else 7919))
            stage=[];local_attempts=0
            while len(stage)<limit:
                attempts+=1;local_attempts+=1
                if attempts>20000:raise RuntimeError(f"unique budget exhausted arm={arm} stage={mode} stage_count={len(stage)} total={len(records)}")
                n=len(stage);a=(local_attempts-1)%3;f=d.FAMILIES[((local_attempts-1)//3)%4]
                if initial_seed_due(n,len(records)):
                    a=2;p=d.make("solid",bounds[a])
                elif mode=="discrete" or n<limit//4:
                    p=d.sample(f,bounds[a] if rng.random()<.75 else d.jitter(bounds[a],rng),rng)
                elif n<5*limit//12 and hints[a] is not None:
                    p=d.sample(f,bounds[a],rng,hints[a])
                else:
                    order=sorted(stage,key=key)
                    elite=order[:5]
                    for sig in d.FAMILIES:
                        elite+=next(([x] for x in order if recipe(x)[1][0]==sig),[])
                    a,p=recipe(rng.choice(elite))
                    if rng.random()<.12:a=rng.randrange(3)
                    p=d.mutate(p,bounds[a],rng)
                if p[0]=="solid":
                    # Preserve geometry when canonicalizing solid orientation.
                    pts=[rotate((x,y,z),a) for x in (p[1],p[2]) for y in (p[3],p[4]) for z in (p[5],p[6])]
                    p=d.make("solid",tuple(k for ax in range(3) for k in (min(v[ax] for v in pts),max(v[ax] for v in pts))))
                    a=2
                q=(a,p)
                if q in seen:continue
                seen.add(q);ds=d.depths(voxels(q));e={"recipe":serialize(q),"fit":d.loss(ds,train),"stage":mode}
                stage.append(e);records.append(e)
            stage_counts.append({"mode":mode,"count":len(stage),"attempts":local_attempts})
        assert len(records)==len(seen)==BUDGET
        pool_sha=d.digest(records)
        for e in records:e["validation"]=d.loss(d.depths(voxels(recipe(e))),val)
        best=min((e["fit"],e["validation"]) for e in records)
        exact=[e for e in records if (e["fit"],e["validation"])==best]
        chosen=min(exact,key=lambda e:(complexity(recipe(e)),recipe(e)))
        # A priori tolerance, not tuned using truth: 0.03 depth units/ray.
        ft=math.ceil(.03*len(train));vt=math.ceil(.03*len(val))
        near=[e for e in records if e["fit"]<=best[0]+ft and e["validation"]<=best[1]+vt]
        assert all(e in near for e in exact)
        results[arm]={"pool_sha":pool_sha,"records":records,"best":best,"selected":chosen["recipe"],
                      "exact":[e["recipe"] for e in exact],"near":[e["recipe"] for e in near],
                      "tolerance":[ft,vt],"stage_counts":stage_counts,"attempts":attempts,
                      "train_evaluations":BUDGET,"validation_evaluations":BUDGET,
                      "seconds":time.monotonic()-started}
    frozen={"observations_sha":d.digest(inp),"arms":results}
    return {"frozen":frozen,"frozen_sha":d.digest(frozen)}
def controls():
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==DONOR_SHA
    c=d.controls()
    # Regression: second stage with an empty local pool and populated global
    # pool must not repeat the fixed initial seed. The old guard was n==0.
    assert initial_seed_due(0,0) and not initial_seed_due(0,48) and not initial_seed_due(1,1)
    b=(2,16,2,16,2,16)
    for a in range(3):
        assert len(MAP[a])==6*N*N
        solid=(a,d.make("solid",b));sealed=(a,d.make("sealed",b,9,9,3,7,12))
        assert d.depths(voxels(solid))==d.depths(voxels(sealed))
        for f in d.FAMILIES:
            q=(a,d.make(f,b,9,9,3,7,12));v=voxels(q)
            assert tuple(d.topo(v))==topology_signature(q)
            cd=d.depths(d.voxels(q[1]));wd=d.depths(v)
            for direction in d.DIRS:
                for i,t in enumerate(cd[direction]):
                    k,j=world_key(direction,i,a);assert wd[k][j]==t
    return {"donor":c,"rotated_ray_controls":3*4*6*N*N,"sealed_equivalence_all_axes":True}
def topo_set(items):
    return sorted(set(topology_signature((q[0],tuple(q[1]))) for q in items))
def main(root,seed):
    assert seed in SEEDS
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic()
    d.save(root/"controls.json",controls());rows=[];case=0
    for fi,f in enumerate(d.FAMILIES):
        p=d.ref_recipe(seed+1009*fi,f)
        a=(SEEDS.index(seed)+fi)%3
        ref=(a,p);v=voxels(ref);ds=d.depths(v);rt=tuple(d.topo(v))
        assert rt==topology_signature(ref)
        for ri,regime in enumerate(REGIMES):
            cell=root/f"cell-{case:02d}";cell.mkdir()
            train,val,held,missing,altered,offset=observations(ds,regime,seed+503*fi+37*ri)
            inp={"schema":"original-portfolio-observation/v1","search_seed":seed*100+case,"train":train,"validation":val}
            d.save(cell/"observed.json",inp)
            with tempfile.TemporaryDirectory() as td:
                ip=pathlib.Path(td)/"observed.json";op=pathlib.Path(td)/"frozen.json";d.save(ip,inp)
                subprocess.run([sys.executable,__file__,"--solve",str(ip),str(op)],check=True,timeout=80)
                frozen=json.loads(op.read_text())
            assert frozen["frozen_sha"]==d.digest(frozen["frozen"])
            assert frozen["frozen"]["observations_sha"]==d.digest(inp)
            d.save(cell/"selection.json",frozen)
            # Held and true recipe not passed across solver interface.
            d.save(cell/"reference.json",{"recipe":serialize(ref),"topology":rt,"held":held,"missing":missing,"altered":altered,"mask_offset":offset})
            d.write_obj(cell/"reference.obj",v)
            models=[("Reference",v)]
            for arm in ARMS:
                ar=frozen["frozen"]["arms"][arm];rec=ar["records"]
                assert len(rec)==len({recipe(e) for e in rec})==BUDGET
                assert d.digest([{"recipe":e["recipe"],"fit":e["fit"],"stage":e["stage"]} for e in rec])==ar["pool_sha"]
                assert tuple(ar["best"])==min((e["fit"],e["validation"]) for e in rec)
                assert [e["recipe"] for e in rec if (e["fit"],e["validation"])==tuple(ar["best"])]==ar["exact"]
                ft,vt=ar["tolerance"]
                assert [e["recipe"] for e in rec if e["fit"]<=ar["best"][0]+ft and e["validation"]<=ar["best"][1]+vt]==ar["near"]
                q=(ar["selected"][0],tuple(ar["selected"][1]));w=voxels(q);wd=d.depths(w);wt=tuple(d.topo(w))
                assert wt==topology_signature(q)
                assert [d.loss(wd,train),d.loss(wd,val)]==ar["best"]
                exact=topo_set(ar["exact"]);near=topo_set(ar["near"])
                ms=d.write_obj(cell/(arm+".obj"),w)
                row={"seed":seed,"cell":case,"regime":regime,"reference_family":f,"reference_axis":a,
                     "arm":arm,"selected":serialize(q),"topology_correct":wt==rt,"family_correct":q[1][0]==f,
                     "axis_correct":q[0]==a if f!="solid" else None,
                     "exact_topology_set":exact,"near_topology_set":near,"exact_unique":len(exact)==1,
                     "near_unique":len(near)==1,"exact_contains":rt in exact,"near_contains":rt in near,
                     "exact_false_unique":len(exact)==1 and rt not in exact,"near_false_unique":len(near)==1 and rt not in near,
                     "fit_loss":ar["best"][0],"validation_loss":ar["best"][1],"held_mean_l1":d.loss(wd,held)/len(held),
                     "train_rays":len(train),"validation_rays":len(val),"held_rays":len(held),
                     "missing_rays":len(missing),"altered_observations":altered,"attempts":ar["attempts"],
                     "train_evaluations":BUDGET,"validation_evaluations":BUDGET,"seconds":ar["seconds"],
                     "mesh":ms,"choice_sha":frozen["frozen_sha"],**d.geometry(v,w)}
                rows.append(row);models.append((arm,w))
            d.review(cell/"comparison.svg",models);d.save(cell/"results.json",rows[-3:]);case+=1
    assert case==12 and len(rows)==36
    summary={}
    for arm in ARMS:
        summary[arm]={}
        for regime in ("all",*REGIMES):
            rs=[r for r in rows if r["arm"]==arm and (regime=="all" or r["regime"]==regime)]
            summary[arm][regime]={"n":len(rs),"mean_iou":sum(r["iou"] for r in rs)/len(rs),
              "mean_held_l1":sum(r["held_mean_l1"] for r in rs)/len(rs),
              **{k:sum(r[k] for r in rs) for k in ("topology_correct","family_correct","exact_unique","near_unique","exact_contains","near_contains","exact_false_unique","near_false_unique","attempts","seconds","train_evaluations","validation_evaluations")},
              "bad_oriented_edges":sum(r["mesh"]["bad_oriented_edges"] for r in rs)}
    report={"scope":"original synthetic finite voxel CSG, cyclic unknown bore axis, no captured or native qualification",
            "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "seed":seed,"grid":N,"cells":case,"rows":len(rows),"donor_sha256":DONOR_SHA,
            "source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
            "wall_seconds":time.monotonic()-start,"child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "summary":summary,"results":rows}
    d.save(root/"report.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--solve":
        d.save(sys.argv[3],solve(json.loads(pathlib.Path(sys.argv[2]).read_text())))
    else:main(pathlib.Path(sys.argv[1]),int(sys.argv[2]))
