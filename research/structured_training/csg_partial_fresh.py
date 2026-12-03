#!/usr/bin/env python3
"""Fresh disjoint CSG groups, explicitly incomplete observations and abstention.
Synthetic regression extension only. Frozen model has never trained on missingness.
"""
import argparse, itertools, json, random, time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
import torch
from safetensors.torch import load
import compositional_csg as c
import csg_hybrid_witness as h

MODES=("complete","partial","severe")
BUDGET=192
TARGET_IOU=.90
MAX_EMPIRICAL_RISK=.10
def blob(b):
    import hashlib
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def silhouette_hash(x):return h.sha(x[[0,3,6]].astype(np.uint8).tobytes())
def full_hash(x):return h.sha(x.astype("<f4").tobytes())

def fresh_corpus(seed,old,manifest):
    excluded={tuple(g) for row in manifest.values() for g in row["groups"]}
    groups=sorted(set(itertools.product(range(2),range(4),range(4),range(4)))-excluded)
    assert len(excluded)==96 and len(groups)==32
    rng=random.Random(seed+85017);rng.shuffle(groups)
    partitions={"calibration":groups[:16],"test":groups[16:]}
    old_full=set();old_sil=set()
    for x,_ in old.values():
        for v in x.numpy():
            old_full.add(full_hash(v));old_sil.add(silhouette_hash(v))
    reserved={}
    for split,gg in partitions.items():
        for g in gg:
            b=c.solid(c.program([0,*g,0,0,0,0,0,0,0])["base"])
            sid=silhouette_hash(c.render(b))
            if sid in reserved and reserved[sid]!=split:raise RuntimeError("fresh base silhouette collision")
            reserved[sid]=split
    seen_full=set();owner={};observations={};truth={};receipt={}
    for split,gg in partitions.items():
        obs=[];targets=[];rejected=0
        for g in gg:
            b=c.render(c.solid(c.program([0,*g,0,0,0,0,0,0,0])["base"]))
            for op in (0,1):
                for _ in range(30000):
                    t=[op,*g,rng.randrange(2),*(rng.randrange(5) for _ in range(3)),*(rng.randrange(4) for _ in range(3))]
                    try:v=c.compile_tokens(t)
                    except ValueError:rejected+=1;continue
                    im=c.render(v);sid=silhouette_hash(im);fid=full_hash(im)
                    if (np.array_equal(im,b) or fid in old_full or sid in old_sil or fid in seen_full
                        or (sid in owner and owner[sid]!=split) or (sid in reserved and reserved[sid]!=split)):
                        rejected+=1;continue
                    seen_full.add(fid);owner[sid]=split
                    ident=h.sha(c.canon([seed,split,list(g),op,fid]).encode())
                    obs.append({"id":ident,"image":im,"observation_sha256":fid})
                    targets.append({"id":ident,"tokens":t,"group":list(g)})
                    break
                else:raise RuntimeError("fresh group sampling exhausted "+c.canon([split,g,op]))
        observations[split]=obs;truth[split]=targets
        receipt[split]={"groups":[list(g) for g in gg],"cases":len(obs),"rejected":rejected,
                        "full_hashes":[r["observation_sha256"] for r in obs],
                        "silhouette_hashes":[silhouette_hash(r["image"]) for r in obs]}
    assert len(seen_full)==64
    assert not old_full&seen_full and not old_sil&set(owner)
    assert not set(receipt["calibration"]["silhouette_hashes"])&set(receipt["test"]["silhouette_hashes"])
    return observations,truth,receipt

def masked(image,mode,seed,index):
    # Masks describe missing observations, not background. No geometry-dependent
    # masking or truth labels enter the solver. All channels of a pixel agree.
    rng=np.random.default_rng(seed+200000+index)
    known=np.ones((9,16,16),dtype=bool)
    if mode=="partial":
        for v in range(3):
            y=int(rng.integers(2,7));x=int(rng.integers(2,7))
            known[3*v:3*v+3,y:y+8,x:x+8]=False
    elif mode=="severe":
        drop=int(rng.integers(0,3));known[drop*3:drop*3+3]=False
        for v in range(3):
            if v!=drop:
                x=int(rng.integers(3,8));known[v*3:v*3+3,:,x:x+8]=False
    elif mode!="complete":raise ValueError("mode")
    return np.where(known,image,0).astype(np.float32),known

class MaskedSearch(h.Search):
    def __init__(self,observation,known,budget=BUDGET):
        if known.shape!=(9,16,16) or known.dtype!=np.bool_:raise ValueError("validity shape")
        super().__init__(observation,budget);self.known=known
        if np.any(self.obs[~known]!=0):raise ValueError("canonical missing value")
    def score(self,t):
        t=tuple(t)
        if t in self.cache:return self.cache[t]
        if len(self.cache)>=self.budget or not self.known.any():return None
        try:
            v=c.compile_tokens(list(t))
            residual=int(np.abs(h.quant(c.render(v))-self.obs)[self.known].sum())
            row={"tokens":t,"residual":residual,"volume_sha256":h.sha(v.astype(np.uint8).tobytes())}
        except ValueError:row=None
        self.cache[t]=row
        return row
    def result(self):
        row=super().result()
        row["observed_values"]=int(self.known.sum())
        row["coverage"]=float(self.known.mean())
        row["normalized_observed_residual"]=(row["selected"]["residual"]/(16*int(self.known.sum()))) if row["selected"] else None
        row["hidden_geometry_status"]="UNKNOWN"
        return row

def search(obs,known,logits,budget=BUDGET):
    s=MaskedSearch(obs,known,budget)
    if not known.any():return s.result()
    for t in h.beam(logits):s.score(t)
    frontier=set()
    while len(s.cache)<s.budget:
        starts=[r for r in s.best() if r["tokens"] not in frontier][:2]
        if not starts:break
        old=len(s.cache)
        for row in starts:
            t=row["tokens"];frontier.add(t)
            for i,n in enumerate(c.LIMITS):
                for v in range(n):
                    if v!=t[i]:s.score(t[:i]+(v,)+t[i+1:])
                    if len(s.cache)>=s.budget:break
                if len(s.cache)>=s.budget:break
            if len(s.cache)>=s.budget:break
        if len(s.cache)==old:break
    return s.result()

def controls():
    a=[1,0,2,2,2,0,2,2,2,0,0,0];b=[1,0,2,2,2,0,3,2,2,0,0,0]
    im=c.render(c.compile_tokens(a));assert np.array_equal(im,c.render(c.compile_tokens(b)))
    full=np.ones(im.shape,dtype=bool);s=MaskedSearch(im,full,2);s.score(a);s.score(b)
    assert s.result()["state"]=="EXACT_OBSERVATION_MATCH_AMBIGUOUS"
    empty=np.zeros_like(full);s=MaskedSearch(np.zeros_like(im),empty,2);s.score(a)
    assert s.result()["selected"] is None and len(s.cache)==0
    # A genuinely observed zero disagrees with a foreground prediction. Marking
    # that same pixel missing instead must remove its residual, not imply zero.
    ix=tuple(np.argwhere(im>0)[0]);known=np.zeros_like(full);known[ix]=True
    s=MaskedSearch(np.zeros_like(im),known,1);s.score(a);assert s.result()["selected"]["residual"]>0
    s=MaskedSearch(np.zeros_like(im),empty,1);assert s.score(a) is None
    return {"hidden_cavity_alternatives":True,"all_missing_abstains":True,"known_zero_not_missing":True}

def propose(rows,model,prior,seed):
    out=[]
    for i,r in enumerate(rows):
        for mode in MODES:
            obs,known=masked(r["image"],mode,seed,i)
            with torch.no_grad():logits=model(torch.from_numpy(obs[None]))[0].numpy()
            t=np.argmax(logits,axis=-1).tolist();raw=MaskedSearch(obs,known,1);raw.score(t)
            out.append({"id":r["id"],"condition":mode,"observed_sha256":full_hash(obs),
                        "validity_sha256":h.sha(known.astype(np.uint8).tobytes()),"raw":raw.result(),
                        "hybrid":search(obs,known,logits),"prior_search":search(obs,known,prior)})
    return out

def score(rows,truth):
    targets={r["id"]:r for r in truth};out=[]
    for r in rows:
        t=targets[r["id"]];v=c.compile_tokens(t["tokens"])
        out.append({**r,"target":t["tokens"],"group":t["group"],"metrics":{k:h.metric(r[k],t["tokens"],v) for k in ("raw","hybrid","prior_search")}})
    return out

def accepted(row,policy):
    r=row["hybrid"];s=r["selected"]
    return bool(policy is not None and s is not None and r["distinct_equal_residual_volumes_found"]==1
                and r["coverage"]>=policy["min_coverage"] and r["normalized_observed_residual"]<=policy["max_residual"])

def risk(rows,policy):
    selected=[r for r in rows if accepted(r,policy)]
    bad=sum(r["metrics"]["hybrid"]["iou"]<TARGET_IOU for r in selected)
    return {"cases":len(rows),"accepted":len(selected),"accepted_groups":len({tuple(r["group"]) for r in selected}),
            "coverage":len(selected)/len(rows),"below_target":bad,"empirical_risk":bad/len(selected) if selected else None,
            "accepted_mean_iou":float(np.mean([r["metrics"]["hybrid"]["iou"] for r in selected])) if selected else None}

def calibrate(rows):
    candidates=[]
    for cov in (.25,.50,.75,1.):
        for residual in (0.,.002,.005,.01,.02):
            p={"min_coverage":cov,"max_residual":residual};m=risk(rows,p)
            if m["accepted"]>=12 and m["accepted_groups"]>=8 and m["empirical_risk"]<=MAX_EMPIRICAL_RISK:
                candidates.append((p,m))
    if not candidates:return None
    return sorted(candidates,key=lambda x:(-x[1]["accepted"],x[1]["empirical_risk"],x[0]["max_residual"],-x[0]["min_coverage"]))[0][0]

def summarize(rows,policy):
    result={}
    for condition in ("all",*MODES):
        rr=rows if condition=="all" else [r for r in rows if r["condition"]==condition]
        scores={k:h.summarize([r["metrics"][k] for r in rr]) for k in ("raw","hybrid","prior_search")}
        scores["selective"]=risk(rr,policy)
        scores["ambiguous_exact_matches_found"]=sum(r["hybrid"]["state"]=="EXACT_OBSERVATION_MATCH_AMBIGUOUS" for r in rr)
        result[condition]=scores
    return result

def review(out,rows,observations,seed,policy):
    rows=[r for r in rows if r["condition"]=="severe"][:8];byid={r["id"]:(i,r) for i,r in enumerate(observations)}
    canvas=Image.new("RGB",(640,34+len(rows)*70),"white");d=ImageDraw.Draw(canvas)
    for j,title in enumerate(("Observed / missing","Ground truth","Learned + search","Decision")):d.text((j*160+4,8),title,fill="black")
    for i,r in enumerate(rows):
        idx,source=byid[r["id"]];x,k=masked(source["image"],"severe",seed,idx);y=34+i*70
        for v in range(3):
            img=np.repeat((x[v*3]*255).astype(np.uint8)[:,:,None],3,axis=2);img[~k[v*3]]=[170,170,170]
            canvas.paste(Image.fromarray(img).resize((50,50),Image.Resampling.NEAREST),(v*52,y))
        for j,t in enumerate((r["target"],r["hybrid"]["selected"]["tokens"] if r["hybrid"]["selected"] else None),1):
            if t is None:continue
            vol=c.compile_tokens(list(t))
            for v in range(3):
                img=Image.fromarray((vol.any(axis=v)*255).astype(np.uint8)).resize((50,50),Image.Resampling.NEAREST).convert("RGB")
                canvas.paste(img,(j*160+v*52,y))
        d.text((484,y+5),"FIT CANDIDATE" if accepted(r,policy) else "ABSTAIN",fill="black")
        d.text((484,y+20),f"IoU {r['metrics']['hybrid']['iou']:.3f}",fill="black")
    canvas.save(out/"review.png")

def main():
    p=argparse.ArgumentParser();p.add_argument("--archive",type=Path,required=True);p.add_argument("--seed",type=int,choices=list(h.PINS),required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False);start=time.monotonic();torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    assert blob(Path(h.__file__).read_bytes())=="f3e20a54c6bb13d8504591d98672ad2253cfe738" and h.sha(Path(c.__file__).read_bytes())==h.SOURCE_SHA
    control=controls();report,manifest,weights,_=h.read_bundle(a.archive,a.seed)
    old,old_manifest=c.corpus(a.seed);assert old_manifest==manifest
    observations,truth,partition=fresh_corpus(a.seed,old,manifest);h.write(a.out/"partition.json",partition)
    model=c.Net();model.load_state_dict(load(weights));model.eval()
    ty=old["train"][1].numpy();prior=np.full((len(c.FIELDS),5),-10000.,dtype=np.float64)
    for i,n in enumerate(c.LIMITS):prior[i,:n]=np.log(np.bincount(ty[:,i],minlength=n)+1)
    del old,ty
    # Both proposal sets are frozen before calibration or test scoring.
    proposals={s:propose(rr,model,prior,a.seed+1000*idx) for idx,(s,rr) in enumerate(observations.items())}
    h.write(a.out/"frozen-proposals.json",proposals)
    frozen=h.sha((a.out/"frozen-proposals.json").read_bytes())
    cal=score(proposals["calibration"],truth["calibration"]);policy=calibrate(cal)
    h.write(a.out/"frozen-policy.json",{"policy":policy,"target_iou":TARGET_IOU,"max_empirical_risk":MAX_EMPIRICAL_RISK,"calibration":risk(cal,policy),"method":"empirical group-disjoint calibration, not a population guarantee"})
    test=score(proposals["test"],truth["test"]);h.write(a.out/"scored-test.json",test);h.write(a.out/"scored-calibration.json",cal)
    metrics=summarize(test,policy);review(a.out,test,observations["test"],a.seed+1000,policy)
    gates={"fresh_base_groups_disjoint_from_all_prior_groups":True,"exact_full_and_silhouette_observations_disjoint_from_prior":True,
           "calibration_and_test_groups_disjoint":True,"missingness_controls":all(control.values()),
           "budget_and_no_unique_inference":all(r[k]["evaluations"]<=BUDGET and not r[k]["unique_inverse_proven"] for r in cal+test for k in ("raw","hybrid","prior_search"))}
    sel=metrics["all"]["selective"]
    quality={"nontrivial_selective_coverage":sel["coverage"]>=.20,
             "test_empirical_risk_at_most_0_10":sel["empirical_risk"] is not None and sel["empirical_risk"]<=MAX_EMPIRICAL_RISK,
             "partial_hybrid_beats_raw":metrics["partial"]["hybrid"]["voxel_iou"]>metrics["partial"]["raw"]["voxel_iou"],
             "severe_hybrid_beats_prior":metrics["severe"]["hybrid"]["voxel_iou"]>metrics["severe"]["prior_search"]["voxel_iou"]}
    result={"scope":"fresh synthetic CSG groups, per-model previously unused morphology groups; masked orthographic observations; hidden geometry unknown",
            "seed":a.seed,"fresh_groups":32,"calibration_cases":len(cal),"test_cases":len(test),"source_artifact":h.PINS[a.seed][0],
            "frozen_proposals_sha256":frozen,"policy":policy,"test_metrics":metrics,"calibration":risk(cal,policy),"gates":gates,"quality":quality,
            "passed":all(gates.values()),"quality_passed":all(quality.values()),"seconds":time.monotonic()-start,"source_sha256":h.sha(Path(__file__).read_bytes())}
    h.write(a.out/"report.json",result);print(json.dumps(result,indent=2),flush=True)
    if not result["passed"]:raise SystemExit(2)
if __name__=="__main__":main()
