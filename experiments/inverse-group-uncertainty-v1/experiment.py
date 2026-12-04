#!/usr/bin/env python3
"""Group-disjoint uncertainty experiment, original finite fixed-axis voxel CSG."""
import hashlib,json,math,pathlib,random,resource,subprocess,sys,tempfile,time
import donor as d
N=d.N
CAL=(21017,48371,63197)
TEST=(81737,94109,116819)
REGIMES=("side","complete","stripe_outlier")
BUDGET=48
CLASSES=("simple","through","sealed")
ALPHAS=(.20,.35)
PIN="c8ebc5f64e0ed5dca5ae7b42e5b3a54838daa53d56053668eb3d43250b1d6caa"
def cls(p):return "simple" if p[0] in ("solid","blind") else p[0]
def sig(p):return {"simple":(1,0,2,0),"through":(1,0,0,0),"sealed":(1,1,4,0)}[cls(p)]
def observe(ds,regime,seed):
    rng=random.Random(seed);offset=rng.randint(3,12)
    tr=[];va=[];he=[];missing=[];changed=0
    for k in d.DIRS:
        for i,t in enumerate(ds[k]):
            u,v=divmod(i,N);phase=(u+2*v)%3
            if k=="zm" or (regime=="side" and k=="zp") or phase==2:he.append([k,i,t]);continue
            if regime=="stripe_outlier" and offset<=u<offset+5:
                missing.append([k,i]);he.append([k,i,t]);continue
            q=t
            if regime=="stripe_outlier" and t<N:
                q=d.clamp(t+(rng.choice((-5,5)) if rng.random()<.12 else rng.choices((-1,0,1),weights=(1,3,1))[0]),0,N-1)
            changed+=q!=t
            (tr if phase==0 else va).append([k,i,q])
    parts=[{tuple(row[:2]) for row in rows} for rows in (tr,va,he)]
    assert sum(map(len,parts))==len(set.union(*parts))==6*N*N
    return tr,va,he,missing,changed
def regret(records,n):
    assert n>0
    best=min(e["validation"] for e in records)
    values={}
    for c in CLASSES:
        scores=[e["validation"] for e in records if cls(e["recipe"])==c]
        values[c]=(min(scores)-best)/n if scores else None
    return values
def sets(values,t):
    # None encodes infinity. Infinite threshold retains the complete grammar.
    return list(CLASSES) if t is None else [c for c in CLASSES if values[c] is not None and values[c]<=t+1e-12]
def cutoff(groups,alpha):
    scores=[max((math.inf if v is None else v) for v in group) for group in groups]
    k=math.ceil((len(scores)+1)*(1-alpha))
    q=sorted(scores)[k-1] if k<=len(scores) else math.inf
    return {"n_groups":len(scores),"order":k,"threshold":None if math.isinf(q) else q,"group_maxima":[None if math.isinf(x) else x for x in scores]}
def solve(inp):
    tr=inp["train"];va=inp["validation"];rng=random.Random(inp["search_seed"])
    assert not ({tuple(x[:2]) for x in tr}&{tuple(x[:2]) for x in va})
    b=d.infer_box(tr);hint=d.aperture_hint(tr,b);seen=set();rr=[];attempts=0
    x0,x1,y0,y1,z0,z1=b
    initial=[d.make("solid",b),d.make("sealed",b,(x0+x1)//2,(y0+y1)//2,2,z0+2,z1-2)]
    while len(rr)<BUDGET:
        attempts+=1
        if attempts>15000:raise RuntimeError("proposal exhaustion")
        if len(rr)<2:p=initial[len(rr)]
        else:
            f=d.FAMILIES[(attempts-1)%4]
            p=d.sample(f,b if rng.random()<.7 else d.jitter(b,rng),rng,hint if hint and rng.random()<.5 else None)
        if p in seen:continue
        seen.add(p);ds=d.depths(d.voxels(p));rr.append({"recipe":list(p),"fit":d.loss(ds,tr),"validation":d.loss(ds,va)})
    assert len(rr)==len(seen)==BUDGET
    # Validation regret, one best score per topology class. Fit used as
    # tie-break, not to access reference truth.
    selected=min(rr,key=lambda e:(e["validation"],e["fit"],d.complexity(e["recipe"]),e["recipe"]))
    values=regret(rr,len(va))
    frozen={"observations_sha":d.digest(inp),"records":rr,"pool_sha":d.digest(rr),"attempts":attempts,"selected":selected["recipe"],"regret":values}
    return {"frozen":frozen,"frozen_sha":d.digest(frozen)}
def controls():
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==PIN
    c=d.controls()
    b=(2,16,2,16,2,16);s=d.make("solid",b);h=d.make("sealed",b,9,9,2,5,12)
    assert d.depths(d.voxels(s))==d.depths(d.voxels(h))
    rr=[{"recipe":s,"validation":0},{"recipe":h,"validation":0}]
    v=regret(rr,100)
    assert v=={"simple":0,"through":None,"sealed":0} and sets(v,0)==["simple","sealed"]
    assert sets(v,None)==list(CLASSES)
    assert cutoff([[0],[None]],.2)["threshold"] is None
    assert cutoff([[0],[.01],[.02],[.03]],.4)["threshold"]==.02
    return {"donor":c,"missing_class_and_infinite_threshold":True,"sealed_equivalence":True,"finite_rank_control":True}
def process(root,seeds,split,calibration=None):
    rows=[];groups={};shapehashes=set()
    for seed in seeds:
        for fi,f in enumerate(d.FAMILIES):
            group=f"{seed}-{f}";p=d.ref_recipe(seed+1009*fi,f);v=d.voxels(p);ds=d.depths(v);rt=tuple(d.topo(v));assert rt==sig(p)
            ph=d.digest(p);assert ph not in shapehashes;shapehashes.add(ph)
            group_scores=[]
            for ri,regime in enumerate(REGIMES):
                dst=root/split/group/regime;dst.mkdir(parents=True)
                tr,va,he,miss,ch=observe(ds,regime,seed+503*fi)
                inp={"train":tr,"validation":va,"search_seed":seed*100+fi}
                d.save(dst/"observed.json",inp)
                with tempfile.TemporaryDirectory() as td:
                    ip=pathlib.Path(td)/"obs.json";op=pathlib.Path(td)/"frozen.json";d.save(ip,inp)
                    subprocess.run([sys.executable,__file__,"--solve",str(ip),str(op)],check=True,timeout=60)
                    fr=json.loads(op.read_text())
                ar=fr["frozen"];rr=ar["records"]
                assert fr["frozen_sha"]==d.digest(ar) and ar["observations_sha"]==d.digest(inp)
                assert ar["pool_sha"]==d.digest(rr) and len(rr)==len({tuple(e["recipe"]) for e in rr})==BUDGET
                assert ar["regret"]==regret(rr,len(va))
                assert ar["selected"]==min(rr,key=lambda e:(e["validation"],e["fit"],d.complexity(e["recipe"]),e["recipe"]))["recipe"]
                # Persist test-time decisions before writing reference truth.
                choices={"exact":sets(ar["regret"],0),"fixed_003":sets(ar["regret"],.03)}
                if calibration is not None:
                    for name,cc in calibration.items():choices[name]=sets(ar["regret"],cc["threshold"])
                d.save(dst/"selection.json",fr);d.save(dst/"decision.json",{"sets":choices,"calibration_sha":d.digest(calibration) if calibration is not None else None})
                truth=cls(p);group_scores.append(ar["regret"][truth])
                q=tuple(ar["selected"]);w=d.voxels(q);wd=d.depths(w);wt=tuple(d.topo(w));assert wt==sig(q)
                d.save(dst/"reference.json",{"recipe":p,"topology":rt,"class":truth,"held":he,"missing":miss,"changed":ch})
                d.write_obj(dst/"reference.obj",v);d.write_obj(dst/"selected.obj",w)
                d.review(dst/"comparison.svg",[("Reference",v),("Selected",w)])
                row={"group":group,"seed":seed,"reference_hash":ph,"regime":regime,"class":truth,"selected_class":cls(q),"regret":ar["regret"],"sets":choices,
                     "held_l1":d.loss(wd,he)/len(he),"changed":ch,"missing":len(miss),"attempts":ar["attempts"],"choice_sha":fr["frozen_sha"],**d.geometry(v,w)}
                rows.append(row);d.save(dst/"result.json",row)
            groups[group]=group_scores
    return rows,groups,shapehashes
def metrics(rows):
    out={}
    for name in rows[0]["sets"]:
        cells=[(r["class"] in r["sets"][name],len(r["sets"][name])) for r in rows]
        grouped={g:[r for r in rows if r["group"]==g] for g in sorted({r["group"] for r in rows})}
        out[name]={"cells":len(cells),"covered_cells":sum(c for c,n in cells),
                   "unique":sum(n==1 for c,n in cells),"false_unique":sum(n==1 and not c for c,n in cells),
                   "empty":sum(n==0 for c,n in cells),"mean_set_size":sum(n for c,n in cells)/len(cells),
                   "group_simultaneous_coverage":sum(all(r["class"] in r["sets"][name] for r in gr) for gr in grouped.values()),
                   "groups":len(grouped),"per_regime":{g:{"n":len([r for r in rows if r["regime"]==g]),"covered":sum(r["class"] in r["sets"][name] for r in rows if r["regime"]==g),"unique":sum(len(r["sets"][name])==1 for r in rows if r["regime"]==g),"false_unique":sum(len(r["sets"][name])==1 and r["class"] not in r["sets"][name] for r in rows if r["regime"]==g)} for g in REGIMES}}
    return out
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic();d.save(root/"controls.json",controls())
    cr,cg,ch=process(root,CAL,"calibration")
    assert len(cr)==36 and len(cg)==len(ch)==12
    cal={f"group_alpha_{a:.2f}":cutoff(list(cg.values()),a) for a in ALPHAS}
    d.save(root/"frozen-calibration.json",{"calibration_groups":cg,"shape_hashes":sorted(ch),"thresholds":cal,"thresholds_sha":d.digest(cal)})
    tr,tg,th=process(root,TEST,"confirmation",cal)
    assert len(tr)==36 and len(tg)==len(th)==12 and not(ch&th)
    assert all(r["class"] in CLASSES for r in cr+tr)
    report={"scope":"finite grammar calibration screen, no distribution-free real-world guarantee; family-stratified small groups",
            "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),"donor_sha256":PIN,
            "calibration_seeds":CAL,"confirmation_seeds":TEST,"calibration_groups":12,"confirmation_groups":12,"cells":72,"unique_candidates":72*BUDGET,
            "thresholds":cal,"thresholds_sha":d.digest(cal),"calibration_metrics":metrics(cr),"confirmation_metrics":metrics(tr),
            "missing_truth_class_cal":sum(r["regret"][r["class"]] is None for r in cr),"missing_truth_class_test":sum(r["regret"][r["class"]] is None for r in tr),
            "test_mean_iou":sum(r["iou"] for r in tr)/len(tr),"wall_seconds":time.monotonic()-start,"child_peak_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "calibration_rows":cr,"confirmation_rows":tr}
    d.save(root/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k not in ("calibration_rows","confirmation_rows")},indent=2))
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--solve":d.save(sys.argv[3],solve(json.loads(pathlib.Path(sys.argv[2]).read_text())))
    else:main(pathlib.Path(sys.argv[1]))
