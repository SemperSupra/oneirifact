#!/usr/bin/env python3
"""Prospective paired observation factorial; finite original voxel CSG."""
import collections, hashlib, json, math, pathlib, random, resource, statistics, subprocess, sys, tempfile, time
import donor as d
N=d.N
SEEDS=(18371,75923)
MASKS=("clear","stripe")
NOISE=("clean","jitter","outlier")
ANCHORS=("extrema","median")
LOSSES=("l1","clipped","region")
BUDGET=64
PIN="c8ebc5f64e0ed5dca5ae7b42e5b3a54838daa53d56053668eb3d43250b1d6caa"
PERM={0:(2,0,1),1:(1,2,0),2:(0,1,2)}
def rot(p,a):return tuple(p[i] for i in PERM[a])
def world_key(direction,i,a):
    p=rot(d.point(direction,i,0),a)
    ax=PERM[a].index("xyz".index(direction[0]))
    uv=[p[j] for j in range(3) if j!=ax]
    return "xyz"[ax]+direction[1],uv[0]*N+uv[1]
MAP={a:{world_key(k,i,a):(k,i) for k in d.DIRS for i in range(N*N)} for a in range(3)}
def canonical(rows,a):return [[*MAP[a][(k,i)],t] for k,i,t in rows]
def vox(q):return {rot(p,q[0]) for p in d.voxels(q[1])}
def rec(q):return [q[0],list(q[1])]
def sig(q):return {"solid":(1,0,2,0),"blind":(1,0,2,0),"through":(1,0,0,0),"sealed":(1,1,4,0)}[q[1][0]]
def bounds(train,a,mode):
    ct=canonical(train,a);base=d.infer_box(ct)
    if mode=="extrema":return base
    b=list(base)
    for ax in range(3):
        for side in range(2):
            direction="xyz"[ax]+("m" if side==0 else "p")
            hits=[t if side==0 else N-1-t for k,i,t in ct if k==direction and t<N]
            if hits:b[2*ax+side]=int(round(statistics.median(hits)))
    return d.boxfix(b)
def observe(ds,seed,mask,noise):
    rng=random.Random(seed);offset=rng.randint(3,12)
    # Draw once for all rays, regardless of condition or mask.
    draws={(k,i):(rng.choices((-1,0,1),weights=(1,3,1))[0],rng.random(),rng.choice((-5,5))) for k in d.DIRS for i in range(N*N)}
    tr=[];va=[];he=[];missing=[];changed=0
    for k in d.DIRS:
        for i,t in enumerate(ds[k]):
            u,v=divmod(i,N);phase=(u+2*v)%3
            if k=="zm" or phase==2:he.append([k,i,t]);continue
            if mask=="stripe" and offset<=u<offset+5:
                missing.append([k,i]);he.append([k,i,t]);continue
            q=t
            if t<N and noise!="clean":
                j,coin,out=draws[k,i]
                q=d.clamp(t+(out if noise=="outlier" and coin<.12 else j),0,N-1)
            changed+=q!=t
            (tr if phase==0 else va).append([k,i,q])
    parts=[{tuple(r[:2]) for r in x} for x in (tr,va,he)]
    assert sum(map(len,parts))==len(set.union(*parts))==6*N*N
    assert not(set(map(tuple,missing))&(parts[0]|parts[1]))
    return tr,va,he,missing,changed,offset
def cost(ds,rows):
    plain=0;clipped=0;regions=collections.defaultdict(lambda:[0,0])
    for k,i,t in rows:
        p=ds[k][i];r=abs(p-t)
        c=4 if (p==N)!=(t==N) else min(r,2)
        plain+=r;clipped+=c
        u,v=divmod(i,N);g=(k,u//5,v//5)
        regions[g][0]+=c;regions[g][1]+=1
    # Integer fixed-point mean of per-region average; no truth/held input.
    region=sum((100000*s)//n for s,n in regions.values())
    return (plain,clipped,region)
def pool(train,mode,seed):
    rng=random.Random(seed);bs=[bounds(train,a,mode) for a in range(3)]
    hints=[d.aperture_hint(canonical(train,a),bs[a]) for a in range(3)]
    seen=set();recipes=[];attempts=0
    while len(recipes)<BUDGET:
        attempts+=1
        if attempts>15000:raise RuntimeError("proposal exhaustion "+mode)
        a=(attempts-1)%3;f=d.FAMILIES[((attempts-1)//3)%4]
        b=bs[a]
        if len(recipes)==0:a=2;p=d.make("solid",bs[a])
        else:
            bb=b if rng.random()<.65 else d.jitter(b,rng)
            p=d.sample(f,bb,rng,hints[a] if hints[a] and rng.random()<.5 else None)
        if p[0]=="solid":
            corners=[rot((x,y,z),a) for x in (p[1],p[2]) for y in (p[3],p[4]) for z in (p[5],p[6])]
            p=d.make("solid",tuple(k for ax in range(3) for k in (min(v[ax] for v in corners),max(v[ax] for v in corners))));a=2
        q=(a,p)
        if q in seen:continue
        seen.add(q);recipes.append(q)
    return recipes,attempts,bs
def solve(inp):
    tr=inp["train"];va=inp["validation"];out={}
    assert not ({tuple(x[:2]) for x in tr}&{tuple(x[:2]) for x in va})
    for mode in ANCHORS:
        start=time.monotonic();ps,attempts,bs=pool(tr,mode,inp["search_seed"])
        rr=[]
        for q in ps:
            ds=d.depths(vox(q));rr.append({"recipe":rec(q),"fit":cost(ds,tr),"validation":cost(ds,va)})
        choices={}
        for j,name in enumerate(LOSSES):
            def k(e):return (e["fit"][j],e["validation"][j],d.complexity(e["recipe"][1]),e["recipe"])
            winner=min(rr,key=k)
            ties=[e["recipe"] for e in rr if (e["fit"][j],e["validation"][j])==(winner["fit"][j],winner["validation"][j])]
            choices[name]={"selected":winner["recipe"],"score":[winner["fit"][j],winner["validation"][j]],"ties":ties}
        out[mode]={"records":rr,"pool_sha":d.digest(rr),"attempts":attempts,"anchors":bs,"choices":choices,"seconds":time.monotonic()-start}
    f={"observations_sha":d.digest(inp),"pools":out}
    return {"frozen":f,"frozen_sha":d.digest(f)}
def controls():
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==PIN
    c=d.controls()
    b=(2,16,2,16,2,16)
    for a in range(3):
        assert len(MAP[a])==6*N*N
        for f in d.FAMILIES:
            q=(a,d.make(f,b,9,9,3,7,12));v=vox(q)
            assert tuple(d.topo(v))==sig(q)
            ds=d.depths(d.voxels(q[1]));wd=d.depths(v)
            for k in d.DIRS:
                for i,t in enumerate(ds[k]):
                    x,j=world_key(k,i,a);assert wd[x][j]==t
    ds=d.depths(d.voxels(d.make("solid",b)))
    for m in MASKS:
        sets=[]
        for n in NOISE:
            tr,va,he,miss,ch,off=observe(ds,17,m,n)
            sets.append(([(k,i) for k,i,t in tr],[(k,i) for k,i,t in va],he,miss,off))
            if n=="clean":assert ch==0 and cost(ds,tr)==(0,0,0)
        assert sets[0]==sets[1]==sets[2]
    # Large finite hit error clipped; hit/miss disagreement retains penalty.
    fake={k:[N]*(N*N) for k in d.DIRS};fake["xp"][0]=2
    assert cost(fake,[["xp",0,10]])[:2]==(8,2)
    assert cost(fake,[["xp",0,N]])[:2]==(18,4)
    return {"donor":c,"rotation_ray_checks":28800,"paired_masks":True,"clip_controls":True}
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic();d.save(root/"controls.json",controls())
    rows=[];case=0
    for si,seed in enumerate(SEEDS):
        for fi,f in enumerate(d.FAMILIES):
            p=d.ref_recipe(seed+1009*fi,f);a=(si+fi)%3;q=(a,p);v=vox(q);ds=d.depths(v);rt=tuple(d.topo(v))
            pair={}
            for mi,m in enumerate(MASKS):
                for ni,n in enumerate(NOISE):
                    dst=root/f"cell-{case:02d}";dst.mkdir()
                    tr,va,he,miss,changed,off=observe(ds,seed+503*fi,m,n)
                    ids=([r[:2] for r in tr],[r[:2] for r in va],he,miss,off)
                    if m in pair:assert pair[m]==ids
                    else:pair[m]=ids
                    # Same search seed for every paired observation treatment.
                    inp={"train":tr,"validation":va,"search_seed":seed*100+fi}
                    d.save(dst/"observed.json",inp)
                    with tempfile.TemporaryDirectory() as td:
                        ip=pathlib.Path(td)/"obs.json";op=pathlib.Path(td)/"frozen.json";d.save(ip,inp)
                        subprocess.run([sys.executable,__file__,"--solve",str(ip),str(op)],check=True,timeout=80)
                        fr=json.loads(op.read_text())
                    assert d.digest(fr["frozen"])==fr["frozen_sha"] and fr["frozen"]["observations_sha"]==d.digest(inp)
                    d.save(dst/"selection.json",fr)
                    d.save(dst/"reference.json",{"recipe":rec(q),"topology":rt,"held":he,"missing":miss,"offset":off,"changed":changed})
                    d.write_obj(dst/"reference.obj",v)
                    models=[("Reference",v)]
                    for mode in ANCHORS:
                        ar=fr["frozen"]["pools"][mode];rr=ar["records"]
                        assert d.digest(rr)==ar["pool_sha"] and len(rr)==len({(e["recipe"][0],tuple(e["recipe"][1])) for e in rr})==BUDGET
                        for j,name in enumerate(LOSSES):
                            sel=ar["choices"][name];z=sel["selected"];zz=(z[0],tuple(z[1]));w=vox(zz);wd=d.depths(w);wt=tuple(d.topo(w))
                            assert wt==sig(zz) and [cost(wd,tr)[j],cost(wd,va)[j]]==sel["score"]
                            assert sel["score"]==list(min((e["fit"][j],e["validation"][j]) for e in rr))
                            mesh=d.write_obj(dst/(mode+"-"+name+".obj"),w)
                            row={"cell":case,"seed":seed,"family":f,"mask":m,"noise":n,"anchor":mode,"loss":name,
                                 "selected":z,"topology_correct":wt==rt,"family_correct":z[1][0]==f,
                                 "held_l1":d.loss(wd,he)/len(he),"changed":changed,"missing":len(miss),
                                 "fit":sel["score"][0],"validation":sel["score"][1],"choice_sha":fr["frozen_sha"],
                                 "proposals":BUDGET,"attempts":ar["attempts"],"pool_seconds":ar["seconds"],
                                 "bad_edges":mesh["bad_oriented_edges"],**d.geometry(v,w)}
                            rows.append(row)
                            if mode=="median":models.append((name,w))
                    d.review(dst/"comparison.svg",models);d.save(dst/"results.json",rows[-6:]);case+=1
    assert case==48 and len(rows)==288
    summary={}
    for mode in ANCHORS:
        for name in LOSSES:
            for n in ("all",*NOISE):
                a=[r for r in rows if r["anchor"]==mode and r["loss"]==name and (n=="all" or r["noise"]==n)]
                summary[f"{mode}/{name}/{n}"]={"n":len(a),"iou":sum(r["iou"] for r in a)/len(a),"held_l1":sum(r["held_l1"] for r in a)/len(a),"correct_topology":sum(r["topology_correct"] for r in a),"bad_edges":sum(r["bad_edges"] for r in a)}
    report={"scope":"finite cyclic-axis synthetic paired observations, no captured or native qualification","source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),"donor_sha256":PIN,"seeds":SEEDS,"cells":case,"source_shapes":8,"unique_candidates":case*2*BUDGET,"candidate_fit_and_validation_vector_evaluations":case*2*BUDGET*2,"rows":len(rows),"summary":summary,"wall_seconds":time.monotonic()-start,"child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,"results":rows}
    d.save(root/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--solve":d.save(sys.argv[3],solve(json.loads(pathlib.Path(sys.argv[2]).read_text())))
    else:main(pathlib.Path(sys.argv[1]))
