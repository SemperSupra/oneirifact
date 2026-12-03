#!/usr/bin/env python3
"""Equal-cap bounded restart versus replacement on frozen real-observation inputs."""
import argparse,hashlib,io,json,sys,time,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-fresh-realistic-hybrid-v1"))
import hybrid as h
p=h.p;s=h.s;o=h.o
PINS={"museum":(15701133304,1199151,"e1dc93958b4794a8484ee3396d28f24f674477d2130151056a4b82bc9b6e092d",("mammoth","triceratops")),"character":(15700993548,1159873,"b733cf7b6f48ab3ca45dbfe2e811e0e7bf07996d3e0811aa5544bbea012ca431",("r245-male185flat","r245-female155flat"))}
HEAD="5d9ff3d1d5d145754180338531630cd11ef22dc1"
CAP=8192;FIELDS=512;PARTS=32
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,x):path.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def load_views(z,name,kind,angles):
    out=[]
    for i,angle in enumerate(angles):
        root=name+"/"+kind+"-"+str(i)
        m=np.asarray(Image.open(io.BytesIO(z.read(root+"-mask.png"))).convert("L"))>127
        d=np.load(io.BytesIO(z.read(root+"-depth.npy")),allow_pickle=False)
        assert m.shape==d.shape==(o.N,o.N) and np.isfinite(d).all() and (d[m]>0).all() and (d[~m]==0).all()
        rgb=np.asarray(Image.open(io.BytesIO(z.read(root+"-rgb.png"))).convert("RGB"))
        out.append({"mask":m,"depth":d,"camera":o.camera(*angle),"rgb":rgb})
    return out
class Search:
    def __init__(self,obs,initial):
        pts=np.concatenate([o.lift(x) for x in obs]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),24000),dtype=int)]
        nodes,_=s.hierarchy(pts);proposals,_=h.pool(nodes[:h.MAX_NODES],True)
        assert len(proposals)==508
        self.parts=[];seen={}
        for q in initial+proposals:
            key=h.encode(q)
            if key not in seen:seen[key]=len(self.parts);self.parts.append(q)
        self.initial=[seen[h.encode(q)] for q in initial];assert len(self.initial)==len(set(self.initial))
        self.cost=[h.cost(q) for q in self.parts];self.target=s.targets(obs)
        self.fg=int(np.isfinite(self.target).sum());self.cache=[]
        for q in self.parts:
            v,f=h.mesh(q);d=s.render_depth(v,f,obs);ix=np.flatnonzero(np.isfinite(d)).astype(np.int32);self.cache.append((ix,d[ix]))
        assert 1<=len(self.parts)<=540 and self.admitted(self.initial)
    def admitted(self,ids):return len(ids)<=PARTS and len(set(ids))==len(ids) and sum(self.cost[i] for i in ids)<=FIELDS
    def prediction(self,ids):
        a=np.full_like(self.target,np.inf)
        for i in ids:s.combine(a,self.cache[i])
        return a
    def loss(self,ids):return float(s.total_loss(self.prediction(ids),self.target))
    def run(self,mode):
        start=time.monotonic();calls=0;pixels=0;trace=[];best=self.initial.copy();bestloss=self.loss(best);initialloss=bestloss
        # Identical logical scoring cap; actual sparse pixels and full-array loss calls reported separately.
        full_calls=1;predict_calls=0
        def state(ids):
            nonlocal predict_calls
            predict_calls+=1;return self.prediction(ids)
        def loss(ids):
            nonlocal full_calls,predict_calls
            full_calls+=1;predict_calls+=1;return self.loss(ids)
        def propose(base,exponent,excluded=None):
            nonlocal calls,pixels
            cur=state(base);spent=sum(self.cost[i] for i in base)
            if len(base)>=PARTS:return None
            candidates=[i for i in range(len(self.parts)) if i not in base and i!=excluded and spent+self.cost[i]<=FIELDS]
            # Deterministic cyclic scan so truncation does not always privilege early pool entries.
            if candidates:
                offset=(calls*17+len(base)*31)%len(candidates);candidates=candidates[offset:]+candidates[:offset]
            ans=None
            for i in candidates[:CAP-calls]:
                ix,z=self.cache[i];g=float(s.gain(cur,self.target,ix,z));calls+=1;pixels+=len(ix)
                key=(g/(self.cost[i]**exponent),g,-i)
                if ans is None or key>ans[0]:ans=(key,i)
            return ans[1] if ans is not None and ans[0][1]>1e-8 else None
        def accept(ids,event):
            nonlocal best,bestloss
            assert self.admitted(ids)
            value=loss(ids)
            if value<bestloss-1e-7:
                best=ids.copy();bestloss=value;trace.append({"event":event,"calls":calls,"loss":value/self.fg,"parts":len(ids),"fields":sum(self.cost[i] for i in ids)})
                return True
            return False
        if mode=="restart":
            for exp in (0.,.5,1.5,2.,1.):
                ids=[]
                while calls<CAP:
                    i=propose(ids,exp)
                    if i is None:break
                    ids.append(i);accept(ids,"restart:"+str(exp))
                if calls>=CAP:break
        else:
            assert mode=="replace"
            # One removal may permit a cheaper replacement and a second fill. Commit only strict improvements.
            # Deterministic sweeps over low unique contribution components first.
            for sweep in range(8):
                if calls>=CAP:break
                before=calls;changed=False
                order=sorted(best,key=lambda i:(-(loss(best)-loss([j for j in best if j!=i])),i))
                for i in order:
                    if calls>=CAP:break
                    if i not in best:continue
                    rest=[j for j in best if j!=i]
                    if not rest:continue
                    proposal=propose(rest,0.,excluded=i)
                    trial=rest+([proposal] if proposal is not None else [])
                    if accept(trial,"remove-or-replace"):changed=True
                    if calls<CAP:
                        fill=propose(best,1.)
                        if fill is not None and accept(best+[fill],"fill"):changed=True
                if calls==before or not changed:break
        assert calls<=CAP and self.admitted(best) and bestloss<=initialloss+1e-7
        return best,{"mode":mode,"logical_score_cap":CAP,"logical_candidate_scores":calls,"sparse_pixels_visited":pixels,"full_loss_calls":full_calls,"prediction_rebuilds":predict_calls,"initial_objective":initialloss/self.fg,"final_objective":bestloss/self.fg,"accepted_updates":trace,"seconds":time.monotonic()-start}
def case(z,name,out):
    out.mkdir();prior=json.loads(z.read(name+"/report.json"));freeze=z.read(name+"/frozen-candidates.json")
    assert sha(freeze)==prior["freeze_sha256"];old=json.loads(freeze)["rows"]["hybrid-512"]
    rb=z.read(name+"/hybrid-512-recipe.json");gb=z.read(name+"/hybrid-512-candidate.glb")
    assert sha(rb)==old["recipe_sha256"] and sha(gb)==old["glb_sha256"]
    initial=json.loads(rb)["parts"];v,f=h.compile_parts(initial);assert p.glb(v,f)==gb
    obs=load_views(z,name,"observed",h.OBS);search=Search(obs,initial)
    assert abs(search.loss(search.initial)/search.fg-old["observed"]["objective"])<1e-8
    sol={"initial":search.initial};stats={}
    for mode in ("restart","replace"):sol[mode],stats[mode]=search.run(mode)
    rows={};products={}
    for tag,ids in sol.items():
        parts=[search.parts[i] for i in ids];assert search.admitted(ids)
        rec={"schema":"oneirifact.public-rdte.bounded-reallocation/v1","parts":parts,"unknown_hidden_geometry":True,"not_native_graph":True,"source_recipe_sha256":sha(rb)}
        rv,rf=h.compile_parts(parts);b=p.glb(rv,rf);bb=h.encode(rec)
        cv,cf=h.compile_parts(json.loads(bb)["parts"]);assert p.glb(cv,cf)==b
        for part in parts:q,g=h.mesh(part);assert p.valid(p.audit(q,g))
        m,_=h.metric(obs,rv,rf)
        rows[tag]={"recipe_sha256":sha(bb),"glb_sha256":sha(b),"recipe_bytes":len(bb),"glb_bytes":len(b),"parts":len(parts),"fields":sum(map(h.cost,parts)),"lofts":sum(x["kind"]=="loft" for x in parts),"observed":m}
        (out/(tag+"-recipe.json")).write_bytes(bb);(out/(tag+"-candidate.glb")).write_bytes(b);products[tag]=(rv,rf,rec)
    selected=min(rows,key=lambda k:(rows[k]["observed"]["objective"],rows[k]["fields"],k))
    frozen={"source_archive_recipe_sha256":sha(rb),"pool_size":len(search.parts),"logical_extra_score_cap":CAP,"selected_observed_only":selected,"rows":rows}
    write(out/"frozen-candidates.json",frozen);digest=sha((out/"frozen-candidates.json").read_bytes())
    # Historical held views are only read after candidates and selection freeze.
    held=load_views(z,name,"held",h.HELD);scores={};panels={}
    for tag,(v,f,rec) in products.items():
        m,rr=h.metric(held,v,f);scores[tag]={"held":m,**rows[tag]};panels[tag]=rr
    assert abs(scores["initial"]["held"]["mean_iou"]-prior["scores"]["hybrid-512"]["held"]["mean_iou"])<1e-9
    h.review(out/"review.png",held,panels)
    rec=json.loads(json.dumps(products[selected][2]));q=rec["parts"][0]
    if q["kind"]=="loft":q["stations"][1][3]*=1.1
    else:q["radii"][0]*=1.1
    v,f=h.compile_parts(rec["parts"]);eb=p.glb(v,f);assert sha(eb)!=rows[selected]["glb_sha256"]
    write(out/"edited-recipe.json",rec);(out/"edited-example.glb").write_bytes(eb)
    summary={tag:{"held_iou":x["held"]["mean_iou"],"held_depth_mae":x["held"]["mean_overlap_depth_mae"],"observed_objective":x["observed"]["objective"],"fields":x["fields"],"parts":x["parts"],"lofts":x["lofts"],"recipe_bytes":x["recipe_bytes"]} for tag,x in scores.items()}
    report={"subject":name,"scope":"Frozen PR288 observation replay and historical held-view regression. Common initial candidate and proposal pool; matched extra logical score CAP not equal CPU/pixel work. No new population, physical, native or occlusion qualification.","freeze_sha256":digest,"pool_size":len(search.parts),"selected_observed_only":selected,"stats":stats,"summary":summary,"scores":scores}
    write(out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="scores"},sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--group",choices=list(PINS),required=True);a.add_argument("--archive",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args()
    a.out.mkdir(parents=True,exist_ok=False);assert p.blob(Path(h.__file__).read_bytes())=="c323f16aa1df8003cc9ed16306cbf0ca80628fed";h.controls()
    aid,size,digest,names=PINS[a.group];raw=a.archive.read_bytes();assert len(raw)==size and sha(raw)==digest
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert len(z.infolist())<=500 and sum(i.file_size for i in z.infolist())<=64_000_000 and z.testzip() is None
        assert z.read("source-commit.txt").decode().strip()==HEAD
        results=[case(z,name,a.out/name) for name in names]
    write(a.out/"report.json",{"group":a.group,"archive_id":aid,"archive_sha256":digest,"source_sha256":sha(Path(__file__).read_bytes()),"subjects":[{"subject":r["subject"],"selected":r["selected_observed_only"],"summary":r["summary"]} for r in results]})
if __name__=="__main__":main()
