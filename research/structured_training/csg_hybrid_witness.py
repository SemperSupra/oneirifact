#!/usr/bin/env python3
"""Frozen synthetic CSG decoder + bounded observation-only inverse search.
No native graph or human anatomy claim; held-out labels enter evaluation only.
"""
import argparse, hashlib, json, time, zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import torch
from safetensors.torch import load
import compositional_csg as c

PINS={
1049:(15655958196,4728331,"3cb8828127158d0c6384db80fef19358484148856e1e0249b5fff05cae177502"),
1301:(15657462390,4727522,"ad09ca746f6e98f5384130b18f6f57369a8f280b65736c2d03e195bd69e09cec")}
SOURCE="9f2f7ab68f13c7ed646d72d9aee05fecd47ae8c4"
SOURCE_SHA="62e8fe67719f82312cb251459a1a88e45500aa94f38f05dcd47a5771ff615e1e"
BUDGET=192
BEAM=24
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def quant(x):
    a=np.asarray(x)
    if a.shape!=(9,c.N,c.N) or not np.isfinite(a).all() or a.min()<0 or a.max()>1:raise ValueError("observation domain")
    q=np.rint(a*c.N)
    if not np.array_equal(q/c.N,a):raise ValueError("unexpected observation quantization")
    return q.astype(np.int16)
def beam(logits,k=BEAM):
    # Independent categorical logits, not calibrated posterior probabilities.
    pool=[(0.,())]
    for i,n in enumerate(c.LIMITS):
        pool=sorted(((score-float(logits[i,j]),t+(j,)) for score,t in pool for j in range(n)))[:k]
    return [t for _,t in pool]
class Search:
    def __init__(self,observation,budget=BUDGET):
        self.obs=quant(observation);self.budget=budget;self.cache={}
    def score(self,t):
        t=tuple(t)
        if t in self.cache:return self.cache[t]
        if len(self.cache)>=self.budget:return None
        try:
            v=c.compile_tokens(list(t))
            residual=int(np.abs(quant(c.render(v))-self.obs).sum())
            row={"tokens":t,"residual":residual,"volume_sha256":sha(v.astype(np.uint8).tobytes())}
        except ValueError:row=None
        self.cache[t]=row
        return row
    def best(self):
        return sorted((r for r in self.cache.values() if r is not None),key=lambda r:(r["residual"],r["tokens"]))
    def result(self):
        rows=self.best()
        if not rows:return {"state":"ABSTAIN_NO_VALID_PROPOSAL","selected":None,"alternatives":[],"evaluations":len(self.cache),"unique_inverse_proven":False}
        top=rows[0];ties={}
        for r in rows:
            if r["residual"]!=top["residual"]:break
            ties.setdefault(r["volume_sha256"],r)
        if top["residual"]:
            state="APPROXIMATE_OBSERVATION_FIT"
        elif len(ties)>1:
            state="EXACT_OBSERVATION_MATCH_AMBIGUOUS"
        else:
            state="EXACT_OBSERVATION_MATCH_UNIQUENESS_UNPROVEN"
        return {"state":state,"selected":top,"alternatives":list(ties.values())[:8],
                "distinct_equal_residual_volumes_found":len(ties),"evaluations":len(self.cache),"valid_evaluations":len(rows),
                "alternative_set_truncated":len(ties)>8,"unique_inverse_proven":False}
def search(obs,logits):
    s=Search(obs)
    for t in beam(logits):s.score(t)
    # Explore coordinate neighbors of the best observed fits. No target, target
    # shape group, test label, or held-out true program enters selection.
    frontier=set()
    while len(s.cache)<s.budget:
        starts=[r for r in s.best() if r["tokens"] not in frontier][:2]
        if not starts:break
        old=len(s.cache)
        for row in starts:
            t=row["tokens"];frontier.add(t)
            for i,n in enumerate(c.LIMITS):
                for val in range(n):
                    if val==t[i]:continue
                    nxt=t[:i]+(val,)+t[i+1:];s.score(nxt)
                    if len(s.cache)>=s.budget:break
                if len(s.cache)>=s.budget:break
            if len(s.cache)>=s.budget:break
        if len(s.cache)==old:break
    return s.result()
def controls():
    a=[1,0,2,2,2,0,2,2,2,0,0,0];b=[1,0,2,2,2,0,3,2,2,0,0,0]
    v=c.compile_tokens(a);q=c.compile_tokens(b);obs=c.render(v)
    assert np.array_equal(obs,c.render(q)) and not np.array_equal(v,q)
    s=Search(obs,2);s.score(a);s.score(b);r=s.result()
    assert r["state"]=="EXACT_OBSERVATION_MATCH_AMBIGUOUS" and len(r["alternatives"])==2 and not r["unique_inverse_proven"]
    single=Search(obs,1);single.score(a);assert single.result()["state"]=="EXACT_OBSERVATION_MATCH_UNIQUENESS_UNPROVEN"
    invalid=Search(obs,1);invalid.score([-1]*len(c.FIELDS));assert invalid.result()["state"]=="ABSTAIN_NO_VALID_PROPOSAL"
    assert invalid.score(a) is None and len(invalid.cache)==1
    try:quant(np.full((9,16,16),np.nan))
    except ValueError:pass
    else:raise AssertionError("nonfinite accepted")
    return {"hidden_cavity_alternatives":r,"different_voxels":int((v^q).sum()),"same_all_observation_channels":True,
            "single_hypothesis_not_unique":True,"invalid_and_budget_rejected":True,"nonfinite_rejected":True}
def read_bundle(p,seed):
    aid,size,digest=PINS[seed];b=p.read_bytes()
    if len(b)!=size or sha(b)!=digest:raise ValueError("archive identity")
    with zipfile.ZipFile(p) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or z.testzip() is not None:raise ValueError("archive integrity")
        required={"report.json","corpus.json","source-commit.txt","depth.safetensors","depth-predictions.json"}
        if not required<=set(names):raise ValueError("missing witness")
        if z.read("source-commit.txt").decode().strip()!=SOURCE:raise ValueError("source revision")
        report=json.loads(z.read("report.json"));manifest=json.loads(z.read("corpus.json"));weights=z.read("depth.safetensors")
        if report["seed"]!=seed or report["source_sha256"]!=SOURCE_SHA or report["corpus"]!=manifest:raise ValueError("source/corpus identity")
        if sha(weights)!=report["arms"]["depth"]["checkpoint_sha256"]:raise ValueError("checkpoint hash")
        return report,manifest,weights,json.loads(z.read("depth-predictions.json"))
def raw_result(obs,t):
    s=Search(obs,1);s.score(t);return s.result()
def metric(row,target,truth):
    r=row["selected"]
    if r is None:return {"valid":False,"iou":0.,"exact_program":False,"residual":None}
    v=c.compile_tokens(list(r["tokens"]));return {"valid":True,"iou":c.overlap(v,truth),"exact_program":list(r["tokens"])==target,"residual":r["residual"]}
def summarize(metrics):
    return {"valid_rate":float(np.mean([m["valid"] for m in metrics])),
            "voxel_iou":float(np.mean([m["iou"] for m in metrics])),
            "exact_program_rate":float(np.mean([m["exact_program"] for m in metrics])),
            "exact_observation_rate":float(np.mean([m["residual"]==0 for m in metrics]))}
def gallery(path,rows):
    im=Image.new("RGB",(640,34+8*68),"white");d=ImageDraw.Draw(im)
    for j,title in enumerate(("Truth","Raw model","Hybrid","Prior search")):d.text((j*160+5,8),title,fill="black")
    for i,row in enumerate(rows[:8]):
        vals=[row["target"]]+[row[k]["selected"]["tokens"] if row[k]["selected"] else None for k in ("raw","hybrid","prior_search")]
        for j,t in enumerate(vals):
            if t is None:d.text((j*160+3,34+i*68+12),"ABSTAIN",fill="black");continue
            v=c.compile_tokens(list(t))
            for k,axis in enumerate(range(3)):
                a=Image.fromarray((v.any(axis=axis)*255).astype(np.uint8)).resize((50,50),Image.Resampling.NEAREST).convert("RGB")
                im.paste(a,(j*160+k*52,34+i*68))
    im.save(path)
def main():
    p=argparse.ArgumentParser();p.add_argument("--archive",type=Path,required=True);p.add_argument("--seed",type=int,choices=list(PINS),required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False);start=time.monotonic();torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    assert sha(Path(c.__file__).read_bytes())==SOURCE_SHA
    control=controls();write(a.out/"ambiguity-controls.json",control)
    report,manifest,weights,archived=read_bundle(a.archive,a.seed)
    data,regenerated=c.corpus(a.seed)
    assert regenerated==manifest
    x,y=data["test"];m=c.Net();m.load_state_dict(load(weights));m.eval()
    with torch.no_grad():logits=m(x).cpu().numpy()
    raw=np.argmax(logits,axis=-1).tolist()
    assert [{"pred":c.program(t),"target":c.program(b)} for t,b in zip(raw,y.tolist())]==archived
    ty=data["train"][1].numpy();prior=np.full((len(c.FIELDS),5),-10000.,dtype=np.float64)
    for i,n in enumerate(c.LIMITS):prior[i,:n]=np.log(np.bincount(ty[:,i],minlength=n)+1)
    # Predetermined 2 cases per operation per held-out group; no quality selection.
    ids=[g*24+offset for g in range(16) for offset in (0,1,12,13)]
    outputs=[]
    for i in ids:
        obs=x[i].numpy()
        outputs.append({"index":i,"observation_sha256":sha(obs.astype("<f4").tobytes()),
                        "raw":raw_result(obs,raw[i]),"hybrid":search(obs,logits[i]),"prior_search":search(obs,prior)})
    # Freeze observation-only proposals before touching held-out target values for scoring.
    write(a.out/"proposals-before-scoring.json",outputs)
    freeze=sha((a.out/"proposals-before-scoring.json").read_bytes())
    all_scores={k:[] for k in ("raw","hybrid","prior_search")}
    for row in outputs:
        t=y[row["index"]].tolist();truth=c.compile_tokens(t);row["target"]=t;row["metrics"]={}
        for k in all_scores:
            score=metric(row[k],t,truth);all_scores[k].append(score);row["metrics"][k]=score
    scores={k:summarize(v) for k,v in all_scores.items()}
    for k in scores:
        scores[k]["mean_render_evaluations"]=float(np.mean([r[k]["evaluations"] for r in outputs]))
        scores[k]["ambiguity_sets_found"]=sum(r[k]["state"]=="EXACT_OBSERVATION_MATCH_AMBIGUOUS" for r in outputs)
    nonworse=all(r["raw"]["selected"] is None or (r["hybrid"]["selected"] is not None and r["hybrid"]["selected"]["residual"]<=r["raw"]["selected"]["residual"]) for r in outputs)
    gates={"archive_and_corpus_replayed":True,"all_384_original_predictions_replayed":True,"hidden_cavity_control":True,
           "bounded_search":all(r[k]["evaluations"]<=BUDGET for r in outputs for k in ("hybrid","prior_search")),
           "observation_residual_nonworse_than_raw":nonworse,"no_unique_inverse_claim":all(not r[k]["unique_inverse_proven"] for r in outputs for k in all_scores)}
    quality={"hybrid_improves_raw":scores["hybrid"]["voxel_iou"]>scores["raw"]["voxel_iou"],
             "hybrid_exceeds_equal_cap_prior":scores["hybrid"]["voxel_iou"]>scores["prior_search"]["voxel_iou"]}
    write(a.out/"scored-proposals.json",outputs);gallery(a.out/"review.png",outputs)
    result={"scope":"frozen previous synthetic held-out regression, not fresh population or native geometry qualification","seed":a.seed,"cases":len(ids),"source_artifact":PINS[a.seed][0],
            "per_search_evaluation_cap":BUDGET,"beam":BEAM,"frozen_proposals_sha256":freeze,"scores":scores,"gates":gates,"quality":quality,
            "passed":all(gates.values()),"seconds":time.monotonic()-start,"source_sha256":sha(Path(__file__).read_bytes())}
    write(a.out/"report.json",result);print(json.dumps(result,indent=2),flush=True)
    if not result["passed"]:raise SystemExit(2)
if __name__=="__main__":main()
