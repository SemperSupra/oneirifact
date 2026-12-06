#!/usr/bin/env python3
"""Conservative bounded component enumeration over measured cardinality intervals."""
import collections,hashlib,itertools,json,pathlib,random,resource,subprocess,sys,time
import evidence as e
import donor as d
SEEDS=(22817,59333,84221)
ORDERS={"mixed_six":e.ORDERS["mixed"],"all_nine":e.KEYS}
MAX_VARS=20
NODE_CAP=4096
TOTAL_CAP=32768
PIN_E="6b1eb47c32363a7480faa1fe861c3010b6ffbc8423e22c0c9320200d62b3d9ba"
def residual(s,cs):
    out=[]
    for ray,lo,hi in cs:
        ones=sum(s[q]==1 for q in ray);u=tuple(q for q in ray if s[q]==-1)
        low=max(0,lo-ones);high=min(len(u),hi-ones)
        if low>high:raise e.Conflict("infeasible residual")
        if low==0 and high==len(u):continue
        assert u
        out.append((u,low,high))
    return out
def partition(cs):
    parent={}
    def find(q):
        parent.setdefault(q,q)
        while parent[q]!=q:
            parent[q]=parent[parent[q]];q=parent[q]
        return q
    def union(a,b):
        x,y=find(a),find(b)
        if x!=y:parent[max(x,y)]=min(x,y)
    for u,lo,hi in cs:
        for v in u:union(u[0],v)
    buckets=collections.defaultdict(list);groups=collections.defaultdict(list)
    for q in parent:buckets[find(q)].append(q)
    for c in cs:groups[find(c[0][0])].append(c)
    return sorted(((tuple(sorted(v)),groups[k]) for k,v in buckets.items()),key=lambda z:(len(z[0]),z[0]))
def enumerate_component(variables,cs,cap):
    ix={q:i for i,q in enumerate(variables)};full=(1<<len(ix))-1
    masks=[(sum(1<<ix[q] for q in u),lo,hi) for u,lo,hi in cs]
    order=sorted(range(len(ix)),key=lambda i:(-sum(bool(mask&(1<<i)) for mask,_,_ in masks),i))
    nodes=0;models=0;union=0;intersection=full;truncated=False
    def visit(ones,zeros):
        nonlocal nodes,models,union,intersection,truncated
        if nodes>=cap:truncated=True;return
        nodes+=1
        # Apply exact local unit/cardinality propagation until a fixed point.
        while True:
            new1,new0=ones,zeros;unknown=full&~(ones|zeros)
            for mask,lo,hi in masks:
                c=(mask&ones).bit_count();u=mask&unknown;n=u.bit_count()
                if c>hi or c+n<lo:return
                if c==hi:new0|=u
                if c+n==lo:new1|=u
            if new1&new0:return
            if (new1,new0)==(ones,zeros):break
            ones,zeros=new1,new0
        if ones|zeros==full:
            models+=1;union|=ones;intersection&=ones;return
        i=next(i for i in order if not (ones|zeros)&(1<<i));bit=1<<i
        visit(ones,zeros|bit)
        if not truncated:visit(ones|bit,zeros)
    visit(0,0)
    forced={}
    if not truncated and models:
        forced={q:1 if intersection&(1<<i) else 0 for q,i in ix.items() if intersection&(1<<i) or not union&(1<<i)}
    return {"complete":not truncated,"nodes":nodes,"models_seen":models,"forced":forced}
def strengthen(s,cs):
    v=s[:];rs=residual(v,cs);groups=partition(rs);records=[];total=0
    for variables,c in groups:
        record={"variables":list(variables),"constraint_count":len(c),"residual_sha":d.digest(c)}
        if len(variables)>MAX_VARS or total>=TOTAL_CAP:
            record.update({"status":"SKIP_SIZE" if len(variables)>MAX_VARS else "SKIP_TOTAL","nodes":0,"models_seen":0,"forced":[]})
        else:
            result=enumerate_component(variables,c,min(NODE_CAP,TOTAL_CAP-total))
            total+=result["nodes"]
            if result["complete"] and not result["models_seen"]:raise e.Conflict("exact component unsatisfiable")
            status="COMPLETE" if result["complete"] else "TRUNCATED"
            f=sorted(result["forced"].items()) if status=="COMPLETE" else []
            for q,value in f:
                assert v[q]==-1
                v[q]=value
            record.update({"status":status,"nodes":result["nodes"],"models_seen":result["models_seen"],"forced":f})
        records.append(record)
    assert total<=TOTAL_CAP and all(a==-1 or a==b for a,b in zip(s,v))
    return v,records
def solve(inp):
    out={}
    for mode,order in ORDERS.items():
        cs=[c for k in order for i,val in inp["observations"][k] for c in e.constraints(k,i,val,inp["eps"])]
        state=[-1]*len(e.GRID);visits,_=e.propagate(state,cs)
        v,records=strengthen(state,cs)
        out[mode]={"baseline":state,"strengthened":v,"baseline_sha":d.digest(state),"strengthened_sha":d.digest(v),
                   "components":records,"constraint_count":len(cs),"baseline_visits":visits,
                   "rays":sum(len(inp["observations"][k]) for k in order)}
    f={"input_sha":d.digest(inp),"budgets":out}
    return {"frozen":f,"frozen_sha":d.digest(f)}
def brute(variables,cs):
    models=[]
    for bits in itertools.product((0,1),repeat=len(variables)):
        z=dict(zip(variables,bits))
        if all(lo<=sum(z[q] for q in u)<=hi for u,lo,hi in cs):models.append(bits)
    forced={q:models[0][i] for i,q in enumerate(variables) if models and all(x[i]==models[0][i] for x in models)}
    return len(models),forced
def controls(root):
    assert hashlib.sha256(pathlib.Path(e.__file__).read_bytes()).hexdigest()==PIN_E
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==e.PIN
    # Stronger than interval propagation: overlapping exact cardinality rows.
    cs=[((0,1,2),1,1),((0,1),1,1)];s=[-1]*3;e.propagate(s,cs);assert s==[-1]*3
    r=enumerate_component(tuple(range(3)),cs,100)
    assert r["complete"] and r["models_seen"]==2 and r["forced"]=={2:0}
    odd=[((0,1),1,1),((1,2),1,1),((0,2),1,1)]
    s=[-1]*3;e.propagate(s,odd);r=enumerate_component(tuple(range(3)),odd,100)
    assert r["complete"] and r["models_seen"]==0 and not r["forced"]
    cap=enumerate_component(tuple(range(8)),[],1);assert not cap["complete"] and not cap["forced"]
    rng=random.Random(63289);random_cases=0;models=0
    for k in range(128):
        n=6+k%3;variables=tuple(range(n));cs=[]
        for _ in range(2+k%7):
            u=tuple(sorted(rng.sample(variables,rng.randint(1,n))));lo=rng.randint(0,len(u));hi=rng.randint(lo,len(u));cs.append((u,lo,hi))
        count,forced=brute(variables,cs)
        r=enumerate_component(variables,cs,8192)
        assert r["complete"] and r["models_seen"]==count and r["forced"]==forced
        random_cases+=1;models+=count
    c,checks,aa,bb,ss,sw=e.control()
    obs,_=e.sample(aa,37,"clear");z=solve({"eps":0,"observations":obs})["frozen"]["budgets"]["all_nine"]
    assert all(z["strengthened"][e.INDEX[q]]==-1 for q in aa^bb)
    assert e.evaluate(z["strengthened"],aa)["false_commitments"]==e.evaluate(z["strengthened"],bb)["false_commitments"]==0
    w=root/"switching";w.mkdir();d.write_obj(w/"a.obj",aa);d.write_obj(w/"b.obj",bb)
    e.review(w/"review.svg",aa,{"baseline":z["baseline"],"exact components":z["strengthened"]})
    d.save(w/"evidence.json",z)
    return {"prior_controls":c,"direct_checks":checks,"small_bruteforce_systems":random_cases,"enumerated_reference_models":models,
            "overlap_backbone":True,"odd_cycle_inconsistent":True,"cap_abstains":True,"switching":sw,
            "switching_strengthened_unknown":z["strengthened"].count(-1)}
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic();d.save(root/"controls.json",controls(root))
    rows=[];case=0
    for seed,f in itertools.product(SEEDS,e.FAMILIES):
        v=e.truth(seed+1009*e.FAMILIES.index(f),f);prior=None
        for regime in e.REGIMES:
            dst=root/f"cell-{case:02d}";dst.mkdir();obs,off=e.sample(v,seed+503*e.FAMILIES.index(f),regime)
            ids={k:[i for i,t in a] for k,a in obs.items()}
            if regime=="stripe":prior=ids
            if regime=="stripe_noise":assert prior==ids
            inp={"eps":1 if regime=="stripe_noise" else 0,"observations":obs};d.save(dst/"observed.json",inp)
            fr=solve(inp);assert fr["frozen_sha"]==d.digest(fr["frozen"]);d.save(dst/"inference.json",fr)
            d.save(dst/"reference.json",{"seed":seed,"family":f,"regime":regime,"occupied":sorted(v),"offsets":off})
            d.write_obj(dst/"reference.obj",v)
            states={}
            for mode,z in fr["frozen"]["budgets"].items():
                a,b=e.evaluate(z["baseline"],v),e.evaluate(z["strengthened"],v)
                assert a["false_commitments"]==b["false_commitments"]==0 and b["unknown"]<=a["unknown"]
                rr=z["components"];statuses=collections.Counter(x["status"] for x in rr)
                assert sum(len(x["forced"]) for x in rr)==a["unknown"]-b["unknown"]
                rows.append({"cell":case,"seed":seed,"family":f,"regime":regime,"budget":mode,"rays":z["rays"],
                             "baseline":a,"strengthened":b,"new_forced":a["unknown"]-b["unknown"],
                             "components":len(rr),"status_counts":dict(statuses),"nodes":sum(x["nodes"] for x in rr),
                             "frozen_sha":fr["frozen_sha"]})
                states[mode+" base"]=z["baseline"];states[mode+" exact"]=z["strengthened"]
            e.review(dst/"review.svg",v,states);d.save(dst/"results.json",rows[-2:]);case+=1
    assert case==36 and len(rows)==72
    summary={}
    for mode in ORDERS:
        for regime in ("all",*e.REGIMES):
            x=[r for r in rows if r["budget"]==mode and (regime=="all" or r["regime"]==regime)]
            status=collections.Counter()
            for r in x:status.update(r["status_counts"])
            summary[f"{mode}/{regime}"]={"n":len(x),"baseline_coverage":sum(r["baseline"]["coverage"] for r in x)/len(x),
                "strengthened_coverage":sum(r["strengthened"]["coverage"] for r in x)/len(x),"new_forced":sum(r["new_forced"] for r in x),
                "improved_cells":sum(r["new_forced"]>0 for r in x),"false_commitments":sum(r["strengthened"]["false_commitments"] for r in x),
                "nodes":sum(r["nodes"] for r in x),"component_status_counts":dict(status),"rays":sum(r["rays"] for r in x)}
    report={"scope":"finite voxel cardinality interval propagation plus bounded exact component enumeration; conditional on correct measurement bounds, not general SAT completeness",
        "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        "prior_sha256":PIN_E,"donor_sha256":e.PIN,"seeds":SEEDS,"groups":12,"cells":case,"budget_pairs":len(rows),
        "max_vars":MAX_VARS,"node_cap":NODE_CAP,"total_cap_per_pair":TOTAL_CAP,"summary":summary,
        "wall_seconds":time.monotonic()-start,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"results":rows}
    d.save(root/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
if __name__=="__main__":main(pathlib.Path(sys.argv[1]))
