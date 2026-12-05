#!/usr/bin/env python3
"""Active acquisition and conditional finite-grammar observability."""
import collections,hashlib,itertools,json,pathlib,random,resource,subprocess,sys,time
from fractions import Fraction
import donor as d
N=d.N
PIN="c8ebc5f64e0ed5dca5ae7b42e5b3a54838daa53d56053668eb3d43250b1d6caa"
BOXES=((2,16,2,16,2,16),(3,16,2,15,3,17),(2,15,3,17,2,15))
PERM={0:(2,0,1),1:(1,2,0),2:(0,1,2)}
CLASSES={"solid":"simple","blind":"simple","through":"through","sealed":"sealed"}
SIGS={"simple":(1,0,2,0),"through":(1,0,0,0),"sealed":(1,1,4,0)}
ORDER=("xm","yp","zp","xp","ym","zm")
POLICIES=("fixed","random","active")
REGIMES=("clear","stripe","stripe_noise")
SEEDS=(28511,46273,71039,96911)
def rot(p,a):return tuple(p[i] for i in PERM[a])
def vox(q):return {rot(v,q[0]) for v in d.voxels(q[1])}
def rec(q):return [q[0],list(q[1])]
def sig(q):return CLASSES[q[1][0]]
def canon_solid(a,p):
    corners=[rot((x,y,z),a) for x in (p[1],p[2]) for y in (p[3],p[4]) for z in (p[5],p[6])]
    return 2,d.make("solid",tuple(k for ax in range(3) for k in (min(v[ax] for v in corners),max(v[ax] for v in corners))))
def library():
    rr=set()
    for a,b in itertools.product(range(3),BOXES):
        rr.add(canon_solid(a,d.make("solid",b)))
        x0,x1,y0,y1,z0,z1=b
        for dx,dy,r in itertools.product((-2,0,2),(-2,0,2),(2,3)):
            cx=(x0+x1)//2+dx;cy=(y0+y1)//2+dy
            rr.add((a,d.make("through",b,cx,cy,r)))
            for z in (z0+3,z1-3):rr.add((a,d.make("blind",b,cx,cy,r,z,z1)))
            for lo,hi in ((z0+2,z1-2),(z0+3,z1-3)):
                rr.add((a,d.make("sealed",b,cx,cy,r,lo,hi)))
    return sorted(rr)
def predictions(lib):
    out=[];checks=0
    rng=random.Random(47913)
    for q in lib:
        v=vox(q);ds=d.depths(v)
        # Independent direct first-hit ray oracle across all candidates,
        # four sampled rays per direction plus four center/edge rays.
        for k in d.DIRS:
            for i in (0,N*N-1,(N//2)*N+N//2, N+1,*rng.sample(range(N*N),4)):
                t=next((x for x in range(N) if d.point(k,i,x) in v),N)
                assert ds[k][i]==t;checks+=1
        out.append({k:bytes(ds[k]) for k in d.DIRS})
    return out,checks
def indices(seed,regime):
    rng=random.Random(seed)
    offsets={k:rng.randint(3,12) for k in d.DIRS}
    ids={k:[i for i in range(N*N) if regime=="clear" or not(offsets[k]<=i//N<offsets[k]+5)] for k in d.DIRS}
    assert len({len(v) for v in ids.values()})==1
    return ids,offsets
def observed_views(ds,ids,seed,regime,corrupt=False):
    rng=random.Random(seed+1723)
    # Same per-ray draws regardless of which views get requested.
    noise={(k,i):rng.choice((-1,0,0,0,1)) for k in d.DIRS for i in range(N*N)}
    def acquire(k):
        vals=[]
        for i in ids[k]:
            t=ds[k][i]
            q=d.clamp(t+noise[k,i],0,N-1) if regime=="stripe_noise" and t<N else t
            if corrupt and k=="xm" and i==0:q=0
            vals.append(q)
        return bytes(vals)
    return acquire
def masked_signatures(pred,ids):
    return {k:[bytes(x[k][i] for i in ids[k]) for x in pred] for k in d.DIRS}
def compatible(pred,obs,eps):
    if eps==0:return pred==obs
    return all((p==N)==(o==N) and abs(p-o)<=eps for p,o in zip(pred,obs))
def discrimination(k,sigs,lib,alive):
    # Exact-signature class-conditional disagreement heuristic. Equal class
    # weighting avoids rewarding a class merely because it has more recipes.
    # This is not a probabilistic sensor information-gain guarantee.
    hist=collections.defaultdict(collections.Counter)
    for j in alive:hist[sig(lib[j])][sigs[k][j]]+=1
    score=Fraction(0)
    for a,b in itertools.combinations(sorted(hist),2):
        ca,cb=hist[a],hist[b];na=sum(ca.values());nb=sum(cb.values())
        same=sum(n*cb.get(x,0) for x,n in ca.items())
        score+=Fraction(na*nb-same,na*nb)
    return score
def policy_run(policy,lib,sigs,ids,acquire,eps,seed):
    alive=list(range(len(lib)));seen=[];trace=[];obs={};started=time.monotonic()
    order=list(ORDER)
    if policy=="random":
        rest=order[1:];random.Random(seed).shuffle(rest);order=[order[0],*rest]
    for step in range(6):
        allowed=[k for k in order if k not in seen]
        scores={}
        if step==0:k="xm"
        elif policy=="active":
            scores={k:discrimination(k,sigs,lib,alive) for k in allowed}
            k=max(allowed,key=lambda k:(scores[k],-ORDER.index(k)))
        else:k=allowed[0]
        # Query decision fixed from previous acquired evidence before retrieval.
        chosen={"view":k,"scores":{kk:[v.numerator,v.denominator] for kk,v in scores.items()},"prior_count":len(alive)}
        o=acquire(k);assert len(o)==len(ids[k]);obs[k]=list(o)
        alive=[j for j in alive if compatible(sigs[k][j],o,eps)]
        classes=sorted({sig(lib[j]) for j in alive})
        selected=min(alive,key=lambda j:(d.complexity(lib[j][1]),lib[j])) if alive else None
        seen.append(k)
        trace.append({"step":step+1,"choice":chosen,"acquired_rays":sum(len(ids[kk]) for kk in seen),"alive":alive[:],"classes":classes,
            "decision":"INCONSISTENT" if not classes else "UNIQUE_IN_DECLARED_GRAMMAR" if len(classes)==1 else "AMBIGUOUS",
            "selected":selected,"signature_tests":chosen["prior_count"]})
    return {"policy":policy,"order":seen,"observed":obs,"trace":trace,"seconds":time.monotonic()-started}
def controls(lib,pred):
    c=d.controls()
    # Every sealed recipe has a corresponding solid with identical first hits.
    idx={q:i for i,q in enumerate(lib)};pairs=0
    for j,(a,p) in enumerate(lib):
        if p[0]=="sealed":
            k=idx[canon_solid(a,d.make("solid",p[1:7]))]
            assert pred[j]==pred[k];pairs+=1
    assert compatible(bytes([0,5,N]),bytes([1,4,N]),1)
    assert not compatible(bytes([0,5,N]),bytes([2,4,N]),1)
    assert not compatible(bytes([0,5,N]),bytes([0,5,N-1]),1)
    return {"donor":c,"sealed_solid_equivalent_recipe_pairs":pairs,"bounded_noise_and_hit_miss":True}
def case_run(root,lib,pred,v,truth_id,truth_class,regime,seed,label,corrupt=False):
    root.mkdir(parents=True,exist_ok=False);ds=d.depths(v);rt=tuple(d.topo(v))
    ids,offsets=indices(seed,regime);sigs=masked_signatures(pred,ids)
    broker=observed_views(ds,ids,seed,regime,corrupt)
    eps=1 if regime=="stripe_noise" else 0
    # No truth ID, topology, or unacquired observation passed to policy_run.
    results=[policy_run(p,lib,sigs,ids,broker,eps,seed+8309) for p in POLICIES]
    frozen={"regime":regime,"eps":eps,"seed":seed,"indices":ids,"offsets":offsets,"policies":results}
    freeze=d.digest(frozen)
    d.save(root/"acquisition.json",{"frozen":frozen,"frozen_sha":freeze})
    # Evaluate only after frozen acquisition record.
    d.save(root/"reference.json",{"label":label,"truth_id":truth_id,"truth_class":truth_class,"reference_topology":rt,"outside_declared_grammar":truth_id is None,"corrupt":corrupt,
        "true_depths":ds,"reference_recipe":rec(lib[truth_id]) if truth_id is not None else None})
    d.write_obj(root/"reference.obj",v)
    rows=[];models=[("Reference",v)]
    for p in results:
        for t in p["trace"]:
            cs=t["classes"];j=t["selected"]
            assert t["decision"]==("INCONSISTENT" if not cs else "UNIQUE_IN_DECLARED_GRAMMAR" if len(cs)==1 else "AMBIGUOUS")
            if truth_id is not None and not corrupt:
                assert truth_id in t["alive"] and truth_class in cs
            row={"label":label,"regime":regime,"policy":p["policy"],"step":t["step"],"truth_class":truth_class,
                 "truth_in_grammar":truth_id is not None and not corrupt,"covered":truth_class in cs,"unique":len(cs)==1,
                 "false_unique":len(cs)==1 and truth_class not in cs,"empty":not cs,"class_count":len(cs),
                 "candidate_count":len(t["alive"]),"rays":t["acquired_rays"],"signature_tests":t["signature_tests"],
                 "chosen_view":t["choice"]["view"],"selected_id":j,"freeze_sha":freeze}
            if j is not None:
                w=vox(lib[j]);row["iou"]=len(v&w)/len(v|w)
                if t["step"]==2:
                    d.write_obj(root/(p["policy"]+"-step2.obj"),w);models.append((p["policy"],w))
                elif t["step"]==6:d.write_obj(root/(p["policy"]+"-final.obj"),w)
            rows.append(row)
    for step in range(1,7):assert len({r["rays"] for r in rows if r["step"]==step})==1
    if len(models)>1:d.review(root/"comparison.svg",models)
    d.save(root/"results.json",rows)
    return rows
def metrics(rows):
    out={}
    for p in POLICIES:
        for step in range(1,7):
            a=[r for r in rows if r["policy"]==p and r["step"]==step]
            if not a:continue
            for regime in ("all",*REGIMES):
                x=[r for r in a if regime=="all" or r["regime"]==regime]
                if not x:continue
                out[f"{p}/{step}/{regime}"]={"n":len(x),"covered":sum(r["covered"] for r in x),"unique":sum(r["unique"] for r in x),
                    "false_unique":sum(r["false_unique"] for r in x),"empty":sum(r["empty"] for r in x),
                    "mean_classes":sum(r["class_count"] for r in x)/len(x),"mean_candidates":sum(r["candidate_count"] for r in x)/len(x),
                    "acquired_rays":sum(r["rays"] for r in x),"mean_iou":sum(r.get("iou",0) for r in x)/len(x)}
    return out
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic()
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==PIN
    lib=library();pred,checks=predictions(lib)
    cc=controls(lib,pred);cc["independent_sampled_direct_ray_checks"]=checks;d.save(root/"controls.json",cc)
    d.save(root/"library.json",[{"id":i,"recipe":rec(q),"class":sig(q),"view_sha256":{k:hashlib.sha256(pred[i][k]).hexdigest() for k in d.DIRS}} for i,q in enumerate(lib)])
    rows=[];used=set();groups=[]
    for si,seed in enumerate(SEEDS):
        rng=random.Random(seed)
        for fi,f in enumerate(d.FAMILIES):
            eligible=[j for j,q in enumerate(lib) if q[1][0]==f and j not in used and (f=="solid" or q[0]==(si+fi)%3)]
            j=rng.choice(eligible);used.add(j);q=lib[j];v=vox(q)
            assert tuple(d.topo(v))==SIGS[sig(q)]
            label=f"{seed}-{f}";groups.append({"label":label,"truth_id":j,"recipe":rec(q)})
            for regime in REGIMES:rows+=case_run(root/"cells"/label/regime,lib,pred,v,j,sig(q),regime,seed+1009*fi,label)
    assert len(groups)==len(used)==16 and len(rows)==16*3*3*6
    # Explicit model-misspecification negatives, never counted in in-domain coverage.
    negatives=[]
    b=BOXES[0]
    solid=(2,d.make("solid",b));idx=lib.index(solid)
    negatives+=case_run(root/"negative"/"inconsistent-sensor",lib,pred,vox(solid),idx,"simple","clear",11301,"inconsistent-sensor",True)
    assert all(r["empty"] for r in negatives)
    hidden=(2,d.make("sealed",b,9,9,1,5,12));assert hidden not in lib
    negatives+=case_run(root/"negative"/"unseen-sealed-parameter",lib,pred,vox(hidden),None,"sealed","clear",11303,"unseen-sealed-parameter")
    through=(2,d.make("through",b,9,9,2));v=vox(through);extra=(b[0]+1,b[2]+1,b[4]+1)
    assert extra in v and all(x in v for x in d.adjacent(extra));w=v-{extra}
    assert d.depths(v)==d.depths(w) and tuple(d.topo(w)) not in SIGS.values()
    negatives+=case_run(root/"negative"/"unseen-combined-topology",lib,pred,w,None,"outside","clear",11307,"unseen-combined-topology")
    # Soundness is conditional. A visible through bore plus a hidden void
    # may be falsely unique in an incomplete grammar even with all six views.
    combo=[r for r in negatives if r["label"]=="unseen-combined-topology" and r["step"]==6]
    assert len(combo)==3
    report={"scope":"complete enumerated finite synthetic CSG grammar and declared bounded error only; outside-grammar uniqueness is NOT a certificate of real authored or physical topology",
        "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        "donor_sha256":PIN,"library_recipes":len(lib),"library_class_counts":dict(collections.Counter(sig(q) for q in lib)),"source_groups":groups,
        "cells":48,"acquisition_steps":len(rows),"summary":metrics(rows),"negatives":negatives,
        "negative_combined_final_false_unique":sum(r["false_unique"] for r in combo),"wall_seconds":time.monotonic()-start,
        "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"results":rows}
    d.save(root/"report.json",report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("results","negatives","source_groups")},indent=2))
if __name__=="__main__":main(pathlib.Path(sys.argv[1]))
