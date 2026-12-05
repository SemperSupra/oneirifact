#!/usr/bin/env python3
"""Prospective paired regional inverse correction, on fresh original shapes."""
import collections,hashlib,itertools,json,math,pathlib,resource,statistics as st,subprocess,sys,tempfile,time
import anchor as a
import donor as d
SEEDS=(54139,90523)
ARMS=("global","region")
ANCHORS=a.METHODS
PIN_ANCHOR="34f72295a3978527a3afc49f68ac3d9aa3fb326a32951e0e569f94a63da478eb"
PIN_DONOR=a.PIN
GRID=a.GRID
N=d.N
# Raw L1 and equal-weight average L1 across each observed 5x5 tile.
# Empty tiles have no evidentiary weight. Keep integers for deterministic ranking.
def scores(ds,rows):
    plain=0;regions=collections.defaultdict(lambda:[0,0])
    for k,i,t in rows:
        err=abs(ds[k][i]-t);plain+=err
        u,v=divmod(i,N);g=(k,u//5,v//5)
        regions[g][0]+=err;regions[g][1]+=1
    return [plain,sum(100000*s//n for s,n in regions.values())]
def rk(recipe):
    return d.digest(recipe)
def raster(recipe,cache):
    axes=tuple(tuple(x) for x in recipe["axes"])
    if axes not in cache:cache[axes]=[(p,a.project(p,axes)) for p in GRID]
    b=recipe["bounds"];mid=tuple((x+y)/2 for x,y in b);h=tuple(max(.5,(y-x)/2) for x,y in b)
    return {p for p,q in cache[axes] if a.inside(a.sub(q,mid),h,recipe["shape"])}
def neighbor(recipe,index):
    # Cycle the same deterministic bound/translation primitives for each arm.
    # Six variants per scale per axis: expand, contract, translate, one side.
    ax=index%3;kind=(index//3)%8;step=.5*(1+index//24)
    ds=(( -step,step),(step,-step),(step,step),(-step,-step),(-step,0),(0,step),(step,0),(0,-step))[kind]
    b=[list(x) for x in recipe["bounds"]]
    b[ax][0]+=ds[0];b[ax][1]+=ds[1]
    if b[ax][1]-b[ax][0]<1:return None
    return {"axes":recipe["axes"],"bounds":b,"shape":recipe["shape"]}
def evaluate(recipe,origin,tr,cache):
    v=raster(recipe,cache)
    if not v:return None
    return {"recipe":recipe,"origin":origin,"fit":scores(d.depths(v),tr)}
def rank(e,j):
    return (e["fit"][j],rk(e["recipe"]),e["origin"])
def solve(inp):
    tr,va=inp["train"],inp["validation"];assert not ({tuple(x[:2]) for x in tr}&{tuple(x[:2]) for x in va})
    cache={};base=[]
    for origin in ANCHORS:
        f=a.fit(tr,origin)
        for shape in ("box","ellipsoid"):
            recipe={"axes":f["axes"],"bounds":f["bounds"],"shape":shape}
            # Normalize JSON representation before hashing or moving bounds.
            e=evaluate(json.loads(json.dumps(recipe)),origin,tr,cache)
            assert e is not None
            base.append(e)
    assert len(base)==8
    results={}
    for arm,j in zip(ARMS,range(2)):
        begin=time.monotonic();rr=[dict(e) for e in base];seen={rk(e["recipe"]) for e in rr};attempts=0;rejected=0
        # Round-robin retention: six novel perturbations per initializer.
        # Parent changes only after scoring fit observations.
        for roundno in range(6):
            for origin in ANCHORS:
                parent=min((e for e in rr if e["origin"]==origin),key=lambda e:rank(e,j))
                found=False
                for index in range(roundno*4,roundno*4+240):
                    attempts+=1;q=neighbor(parent["recipe"],index)
                    if q is None or rk(q) in seen:continue
                    e=evaluate(q,origin,tr,cache)
                    if e is None:rejected+=1;continue
                    e["parent_sha"]=rk(parent["recipe"]);e["move"]=index;e["round"]=roundno
                    rr.append(e);seen.add(rk(q));found=True;break
                assert found,("exhausted",arm,origin,roundno)
        assert len(rr)==32 and len({rk(e["recipe"]) for e in rr[8:]})==24 and not({rk(e["recipe"]) for e in rr[8:]}&{rk(e["recipe"]) for e in base})
        pool_sha=d.digest(rr)
        for e in rr:e["validation"]=scores(d.depths(raster(e["recipe"],cache)),va)
        choices={}
        for jj,name in enumerate(ARMS):
            idx=min(range(len(rr)),key=lambda i:(rr[i]["fit"][jj],rr[i]["validation"][jj],rk(rr[i]["recipe"]),rr[i]["origin"]))
            choices[name]=idx
        results[arm]={"records":rr,"pool_sha":pool_sha,"choices":choices,"attempts":attempts,"empty_rejected":rejected,
            "fit_ray_queries":len(tr)*32,"validation_ray_queries":len(va)*32,"seconds":time.monotonic()-begin}
    assert [e["recipe"] for e in results["global"]["records"][:8]]==[e["recipe"] for e in results["region"]["records"][:8]]
    f={"observations_sha":d.digest(inp),"arms":results}
    return {"frozen":f,"frozen_sha":d.digest(f)}
def controls():
    assert hashlib.sha256(pathlib.Path(a.__file__).read_bytes()).hexdigest()==PIN_ANCHOR
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==PIN_DONOR
    c=a.controls();v,_=a.source(SEEDS[0],"box","oblique");ds=d.depths(v)
    tr,va,he,_,_,_=a.observe(ds,37,"clear")
    cache={};checks=0
    for o in ANCHORS:
        z=a.fit(tr,o)
        for shape in ("box","ellipsoid"):
            q={"axes":z["axes"],"bounds":z["bounds"],"shape":shape}
            assert raster(q,cache)==a.raster(q);checks+=1
    # Deliberately unequal tile sample counts: global favors the many rays,
    # regional favors equal per-tile evidence.
    fake={k:[N]*(N*N) for k in d.DIRS}
    rows=[["xp",i,N-1] for i in (0,1,2,3,4)]+[["xp",5,N-4]]
    assert scores(fake,rows)==[9,500000]
    c["cached_raster_equivalence"]=checks;c["region_equal_weight_control"]=True
    return c
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic();d.save(root/"controls.json",controls());rows=[];case=0
    for seed,f,pose in itertools.product(SEEDS,a.FAMILIES,a.POSES):
        v,truth=a.source(seed,f,pose);ds=d.depths(v);rt=d.topo(v);masked=None
        for regime in a.REGIMES:
            dst=root/f"cell-{case:02d}";dst.mkdir()
            tr,va,he,missing,changed,off=a.observe(ds,seed+503*a.FAMILIES.index(f)+37*a.POSES.index(pose),regime)
            ids=([x[:2] for x in tr],[x[:2] for x in va],he,missing,off)
            if regime=="stripe":masked=ids
            if regime=="stripe_outlier":assert masked==ids
            inp={"train":tr,"validation":va};d.save(dst/"observed.json",inp)
            with tempfile.TemporaryDirectory() as td:
                ip=pathlib.Path(td)/"obs.json";op=pathlib.Path(td)/"frozen.json";d.save(ip,inp)
                subprocess.run([sys.executable,__file__,"--solve",str(ip),str(op)],check=True,timeout=100)
                fr=json.loads(op.read_text())
            assert fr["frozen_sha"]==d.digest(fr["frozen"]) and fr["frozen"]["observations_sha"]==d.digest(inp)
            d.save(dst/"selection.json",fr);d.save(dst/"reference.json",{"truth":truth,"held":he,"missing":missing,"changed":changed,"topology":rt})
            d.write_obj(dst/"reference.obj",v);models=[("Reference",v)]
            cache={}
            for arm,j in zip(ARMS,range(2)):
                ar=fr["frozen"]["arms"][arm];rr=ar["records"]
                assert len(rr)==32 and len({rk(e["recipe"]) for e in rr[8:]})==24
                assert ar["pool_sha"]==d.digest([{k:v for k,v in e.items() if k!="validation"} for e in rr])
                for name,jj in zip(ARMS,range(2)):
                    idx=min(range(32),key=lambda i:(rr[i]["fit"][jj],rr[i]["validation"][jj],rk(rr[i]["recipe"]),rr[i]["origin"]))
                    assert ar["choices"][name]==idx
                idx=ar["choices"][arm];e=rr[idx];w=raster(e["recipe"],cache);wd=d.depths(w)
                assert e["fit"]==scores(wd,tr) and e["validation"]==scores(wd,va)
                wt=d.topo(w);m=d.write_obj(dst/(arm+".obj"),w)
                row={"cell":case,"seed":seed,"family":f,"pose":pose,"regime":regime,"arm":arm,"selected":e["recipe"],
                    "origin":e["origin"],"selected_index":idx,"changed":changed,"held_l1":d.loss(wd,he)/len(he),
                    "fit":e["fit"],"validation":e["validation"],"choice_sha":fr["frozen_sha"],"fit_ray_queries":ar["fit_ray_queries"],
                    "validation_ray_queries":ar["validation_ray_queries"],"attempts":ar["attempts"],"seconds":ar["seconds"],
                    "topology_equal":wt==rt,"reference_topology":rt,"selected_topology":wt,"bad_edges":m["bad_oriented_edges"],**d.geometry(v,w)}
                rows.append(row);models.append((arm,w))
            assert rows[-1]["fit_ray_queries"]==rows[-2]["fit_ray_queries"] and rows[-1]["validation_ray_queries"]==rows[-2]["validation_ray_queries"]
            d.review(dst/"comparison.svg",models);d.save(dst/"results.json",rows[-2:]);case+=1
    assert case==36 and len(rows)==72
    summary={}
    for arm in ARMS:
        for pose in ("all",*a.POSES):
            for regime in ("all",*a.REGIMES):
                x=[r for r in rows if r["arm"]==arm and (pose=="all" or r["pose"]==pose) and (regime=="all" or r["regime"]==regime)]
                summary[f"{arm}/{pose}/{regime}"]={"n":len(x),"mean_iou":st.mean(r["iou"] for r in x),"mean_held_l1":st.mean(r["held_l1"] for r in x),
                    "topology_equal":sum(r["topology_equal"] for r in x),"bad_edges":sum(r["bad_edges"] for r in x),"seconds":sum(r["seconds"] for r in x),
                    "fit_ray_queries":sum(r["fit_ray_queries"] for r in x),"validation_ray_queries":sum(r["validation_ray_queries"] for r in x),
                    "proposal_attempts":sum(r["attempts"] for r in x)}
    report={"scope":"original finite voxel anchor-bounds refinement, equal logical ray queries (common baseline reused), no native or real sensor claim",
        "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        "anchor_sha256":PIN_ANCHOR,"donor_sha256":PIN_DONOR,"seeds":SEEDS,"groups":12,"cells":case,"candidates_per_arm_cell":32,"additional_unique_per_arm_cell":24,
        "summary":summary,"wall_seconds":time.monotonic()-start,"child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,"results":rows}
    d.save(root/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--solve":d.save(sys.argv[3],solve(json.loads(pathlib.Path(sys.argv[2]).read_text())))
    else:main(pathlib.Path(sys.argv[1]))
