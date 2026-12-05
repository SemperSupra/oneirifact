#!/usr/bin/env python3
"""Complementary first-hit and ideal homogeneous line-integral observations."""
import collections,hashlib,itertools,json,math,pathlib,random,resource,subprocess,sys,time
from fractions import Fraction
import donor as d
N=d.N
PIN="c8ebc5f64e0ed5dca5ae7b42e5b3a54838daa53d56053668eb3d43250b1d6caa"
BOXES=((2,16,2,16,2,16),(3,16,2,15,3,17),(2,15,3,17,2,15))
AXES=(0,1,2)
PERM={0:(2,0,1),1:(1,2,0),2:(0,1,2)}
MODES=("optical","mixed","adaptive")
REGIMES=("clear","stripe","stripe_noise")
OPT=("O:xm","O:yp","O:zp","O:xp","O:ym","O:zm")
TRANS=("T:xm","T:ym","T:zp")
MIX=("O:xm","T:ym","O:zp","T:zp","O:yp","T:xm")
KEYS=OPT+TRANS
SEEDS=(37139,86561,103007,141353)
def rot(p,a):return tuple(p[i] for i in PERM[a])
def vox(q):
    a,p,h=q
    return {rot(v,a) for v in d.voxels(p)}-set(h)
def rec(q):return [q[0],list(q[1]),[list(x) for x in q[2]]]
def qkey(q):return d.digest(rec(q))
def klass(v):
    # Discrete 6-connectivity, not a certificate of continuous topology.
    # Return solid connected component count and enclosed complement count,
    # together with Euler number of exact voxel boundary when valid.
    t=d.topo(v)
    return tuple(t[:3])
def solidcanon(a,p):
    pts=[rot((x,y,z),a) for x in (p[1],p[2]) for y in (p[3],p[4]) for z in (p[5],p[6])]
    return 2,d.make("solid",tuple(k for ax in range(3) for k in (min(v[ax] for v in pts),max(v[ax] for v in pts))))
def library():
    rr=set()
    for a,b in itertools.product(AXES,BOXES):
        x0,x1,y0,y1,z0,z1=b
        for f in ("solid","through","blind","sealed"):
            for rad in ((0,) if f=="solid" else (2,3)):
                if f=="solid":aa,p=solidcanon(a,d.make(f,b))
                else:aa,p=a,d.make(f,b,(x0+x1)//2,(y0+y1)//2,rad,z0+4,z1-4)
                base=(aa,p,());v=vox(base);rr.add(base)
                # Select two predetermined hidden interior locations without
                # reference to an observation. Must remain surrounded by solid.
                x0b,x1b,y0b,y1b,z0b,z1b=[p[i] for i in range(1,7)]
                test=[rot((x0b+2,y0b+2,z0b+2),aa),rot((x1b-2,y1b-2,z1b-2),aa)]
                hidden=[q for q in test if q in v and all(w in v for w in d.adjacent(q))]
                for q in hidden:rr.add((aa,p,(q,)))
                if len(hidden)==2 and sum(abs(x-y) for x,y in zip(*hidden))>1:rr.add((aa,p,tuple(sorted(hidden))))
    return sorted(rr)
def pred(v):
    dep=d.depths(v)
    out={"O:"+k:bytes(dep[k]) for k in d.DIRS}
    tx=bytearray(N*N);ty=bytearray(N*N);tz=bytearray(N*N)
    for x,y,z in v:
        tx[y*N+z]+=1;ty[x*N+z]+=1;tz[x*N+y]+=1
    out.update({"T:xm":bytes(tx),"T:ym":bytes(ty),"T:zp":bytes(tz)})
    return out
def direct(v,k,i):
    a,b=k.split(":")
    if a=="O":return next((t for t in range(N) if d.point(b,i,t) in v),N)
    return sum(d.point(b,i,t) in v for t in range(N))
def mask_indices(seed,regime):
    rng=random.Random(seed)
    # Optical and transmission of same axis/direction use identical mask.
    offsets={k:rng.randint(3,12) for k in d.DIRS}
    ids={k:[i for i in range(N*N) if regime=="clear" or not(offsets[k[2:]]<=i//N<offsets[k[2:]]+5)] for k in KEYS}
    assert len({len(v) for v in ids.values()})==1
    return ids,offsets
def broker(p,ids,seed,regime):
    rng=random.Random(seed+713)
    noise={(k,i):rng.choice((-1,0,0,0,1)) for k in KEYS for i in range(N*N)}
    def acquire(k):
        a=[]
        for i in ids[k]:
            t=p[k][i]
            if regime=="stripe_noise":
                if k.startswith("O:") and t<N:t=d.clamp(t+noise[k,i],0,N-1)
                elif k.startswith("T:"):t=d.clamp(t+noise[k,i],0,N)
            a.append(t)
        return bytes(a)
    return acquire
def compatible(k,a,b,eps):
    if not eps:return a==b
    return all((not k.startswith("O:") or (x==N)==(y==N)) and abs(x-y)<=eps for x,y in zip(a,b))
def discr(k,sigs,classes,alive):
    # Equal weight per class, exact-signature disagreement (heuristic;
    # ignores overlap of bounded-noise neighborhoods).
    hist=collections.defaultdict(collections.Counter)
    for j in alive:hist[classes[j]][sigs[k][j]]+=1
    z=Fraction(0)
    for a,b in itertools.combinations(sorted(hist),2):
        ca,cb=hist[a],hist[b];na=sum(ca.values());nb=sum(cb.values())
        same=sum(n*cb.get(x,0) for x,n in ca.items())
        z+=Fraction(na*nb-same,na*nb)
    return z
def run_policy(mode,sigs,classes,ids,acquire,eps):
    alive=list(range(len(classes)));seen=[];obs={};steps=[]
    for step in range(6):
        scores={}
        if step==0:k=OPT[0]
        elif mode=="optical":k=next(k for k in OPT if k not in seen)
        elif mode=="mixed":k=next(k for k in MIX if k not in seen)
        else:
            allowed=[k for k in KEYS if k not in seen]
            scores={k:discr(k,sigs,classes,alive) for k in allowed}
            k=max(allowed,key=lambda x:(scores[x],-KEYS.index(x)))
        before=len(alive)
        o=acquire(k);assert len(o)==len(ids[k]);obs[k]=list(o)
        alive=[i for i in alive if compatible(k,sigs[k][i],o,eps)]
        cs=sorted(set(classes[i] for i in alive));seen.append(k)
        steps.append({"step":step+1,"key":k,"scores":{kk:[v.numerator,v.denominator] for kk,v in scores.items()},
            "alive":alive[:],"classes":cs,"decision":"INCONSISTENT" if not cs else "UNIQUE_IN_DECLARED_GRAMMAR" if len(cs)==1 else "AMBIGUOUS",
            "signature_tests":before,"rays":sum(len(ids[kk]) for kk in seen),"selected":min(alive) if alive else None})
    return {"mode":mode,"observations":obs,"steps":steps}
def case(root,lib,pp,classes,v,truth_id,label,regime,seed):
    root.mkdir(exist_ok=False,parents=True);p=pred(v);truth=klass(v);ids,offsets=mask_indices(seed,regime)
    ss={k:[bytes(a[k][i] for i in ids[k]) for a in pp] for k in KEYS}
    eps=1 if regime=="stripe_noise" else 0
    acquire=broker(p,ids,seed,regime)
    results=[run_policy(m,ss,classes,ids,acquire,eps) for m in MODES]
    freeze={"indices":ids,"offsets":offsets,"eps":eps,"seed":seed,"regime":regime,"policies":results}
    sha=d.digest(freeze);d.save(root/"acquisition.json",{"frozen":freeze,"frozen_sha":sha})
    d.save(root/"reference.json",{"truth_id":truth_id,"label":label,"topology_class":truth,"signatures":{k:list(a) for k,a in p.items()}})
    d.write_obj(root/"reference.obj",v)
    rows=[];models=[("Reference",v)]
    for ar in results:
        for s in ar["steps"]:
            cs=[tuple(a) for a in s["classes"]];j=s["selected"]
            if truth_id is not None:
                assert truth_id in s["alive"] and truth in cs
            row={"label":label,"regime":regime,"policy":ar["mode"],"step":s["step"],"truth_in_grammar":truth_id is not None,
                "covered":truth in cs,"unique":len(cs)==1,"false_unique":len(cs)==1 and truth not in cs,
                "empty":not cs,"class_count":len(cs),"candidate_count":len(s["alive"]),"rays":s["rays"],"signature_tests":s["signature_tests"],
                "key":s["key"],"selected_id":j,"freeze_sha":sha}
            if j is not None:
                w=vox(lib[j]);row["iou"]=len(v&w)/len(v|w)
                if s["step"]==6:
                    d.write_obj(root/(ar["mode"]+"-final.obj"),w);models.append((ar["mode"],w))
            rows.append(row)
    for step in range(1,7):assert len({r["rays"] for r in rows if r["step"]==step})==1
    if len(models)>1:d.review(root/"comparison.svg",models)
    d.save(root/"results.json",rows)
    return rows
def cavities(v):
    # Independent exterior flood-fill on the complement; 6-connectivity.
    unseen=set(itertools.product(range(N),repeat=3))-v
    groups=[]
    while unseen:
        stack=[unseen.pop()];count=0;outside=False
        while stack:
            p=stack.pop();count+=1
            if any(x in (0,N-1) for x in p):outside=True
            for q in d.adjacent(p):
                if q in unseen:unseen.remove(q);stack.append(q)
        groups.append((outside,count))
    return sorted(n for outside,n in groups if not outside)
def switching_control(root):
    root.mkdir(parents=True,exist_ok=False)
    v=d.voxels(d.make("solid",BOXES[0]))
    parity=[set(),set()]
    for i,j,k in itertools.product(range(2),repeat=3):
        parity[(i+j+k)%2].add((8+2*i,8+2*j,8+2*k))
    shared={(7,8,8)}
    a=v-(parity[0]|shared);b=v-(parity[1]|shared)
    pa,pb=pred(a),pred(b)
    assert pa==pb and a!=b
    ca,cb=cavities(a),cavities(b)
    assert len(ca)==4 and len(cb)==5,(ca,cb)
    assert klass(a)!=klass(b)
    direct_checks=0
    for k in KEYS:
        for i in range(N*N):
            assert pa[k][i]==pb[k][i]==direct(a,k,i)==direct(b,k,i);direct_checks+=2
    d.write_obj(root/"switch-a.obj",a);d.write_obj(root/"switch-b.obj",b)
    d.review(root/"comparison.svg",[("Switch A",a),("Switch B",b)])
    out={"identical_observation_values":len(KEYS)*N*N,"direct_checks":direct_checks,"cavities_a":ca,"cavities_b":cb,
        "topology_a":klass(a),"topology_b":klass(b),"symmetric_difference_voxels":len(a^b),
        "removed_a":sorted(parity[0]|shared),"removed_b":sorted(parity[1]|shared),
        "scope":"exact axis first-hit plus three axis line-integral projection equality, distinct discrete internal cavity count; additional angled projections or other modalities may distinguish"}
    d.save(root/"witness.json",out);return out
def metrics(rows):
    out={}
    for m in MODES:
        for n in range(1,7):
            for reg in ("all",*REGIMES):
                a=[r for r in rows if r["policy"]==m and r["step"]==n and (reg=="all" or r["regime"]==reg)]
                if not a:continue
                out[f"{m}/{n}/{reg}"]={"n":len(a),"covered":sum(r["covered"] for r in a),"unique":sum(r["unique"] for r in a),
                    "false_unique":sum(r["false_unique"] for r in a),"empty":sum(r["empty"] for r in a),
                    "mean_classes":sum(r["class_count"] for r in a)/len(a),"mean_candidates":sum(r["candidate_count"] for r in a)/len(a),
                    "rays":sum(r["rays"] for r in a),"mean_iou":sum(r.get("iou",0) for r in a)/len(a),
                    "transmission_queries_at_step":sum(r["key"].startswith("T:") for r in a)}
    return out
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic()
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==PIN
    c=d.controls();lib=library();vv=[vox(q) for q in lib];classes=[klass(v) for v in vv];pp=[pred(v) for v in vv]
    checks=0;rng=random.Random(13717)
    for v,p in zip(vv,pp):
        for k in KEYS:
            for i in (0,N*N-1,(N//2)*N+N//2,*rng.sample(range(N*N),5)):
                assert p[k][i]==direct(v,k,i);checks+=1
    # Solid and hidden voxel cavity exact optical equality, transmission not.
    pairs=0;idx={q:i for i,q in enumerate(lib)}
    for j,(a,p,h) in enumerate(lib):
        if h:
            k=idx[(a,p,())]
            assert all(pp[j][key]==pp[k][key] for key in OPT)
            assert all(pp[j][key]!=pp[k][key] for key in TRANS)
            pairs+=1
    switch=switching_control(root/"negative"/"projection-switch")
    d.save(root/"controls.json",{"donor":c,"independent_sampled_direct_checks":checks,"hidden_cavity_pairs":pairs,"switching":switch})
    d.save(root/"library.json",[{"id":i,"recipe":rec(q),"class":classes[i],"view_sha256":{k:hashlib.sha256(a).hexdigest() for k,a in pp[i].items()}} for i,q in enumerate(lib)])
    rows=[];used=set();groups=[]
    for si,seed in enumerate(SEEDS):
        rr=random.Random(seed)
        for f,hidden in (("solid",False),("solid",True),("through",False),("through",True)):
            eligible=[j for j,q in enumerate(lib) if q[1][0]==f and bool(q[2])==hidden and j not in used]
            j=rr.choice(eligible);used.add(j);label=f"{seed}-{f}-{int(hidden)}";groups.append({"label":label,"truth_id":j,"recipe":rec(lib[j]),"class":classes[j]})
            for reg in REGIMES:rows+=case(root/"cells"/label/reg,lib,pp,classes,vv[j],j,label,reg,seed+1009*j)
    assert len(groups)==len(used)==16 and len(rows)==864
    report={"scope":"ideal homogeneous discrete line integrals and first-hit rays; finite grammar only, no physical modality/sensor/native qualification",
        "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        "donor_sha256":PIN,"library_recipes":len(lib),"library_class_counts":[[list(k),n] for k,n in sorted(collections.Counter(classes).items())],
        "groups":groups,"cells":48,"steps":len(rows),"summary":metrics(rows),"switching":switch,
        "wall_seconds":time.monotonic()-start,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"results":rows}
    d.save(root/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k not in ("results","groups")},indent=2))
if __name__=="__main__":main(pathlib.Path(sys.argv[1]))
