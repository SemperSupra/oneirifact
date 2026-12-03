#!/usr/bin/env python3
"""DOE-RES02: fixed-budget residual-region proposals versus uniform observed regions."""
import argparse,hashlib,io,json,sys,time
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-residual-attribution-v1"))
import diagnose as d
v=d.v;h=v.h;p=h.p;s=h.s;o=h.o
PINS={"museum":(15704179493,220446,"56a66c2ee64545b31806a89ee8f249b9e0070a1f24c09860ba45ba57534b9aae"),"character":(15704997303,193870,"0b2d02368c130adcb902469a2b7fa066376dc0caa9b437580251b01dd235bd11")}
HEAD="74ffbe07ee894127523700739444725a64bc009b"
CAPS=(2048,8192);REGIONS=32;FIELDS=512;PARTS=32
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,x):path.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def load_views(z,name,kind,angles):
    out=[]
    for i,angle in enumerate(angles):
        a=v.read_ref(z,name,kind,i);a["camera"]=o.camera(*angle)
        a["rgb"]=np.asarray(Image.open(io.BytesIO(z.read(f"{name}/{kind}-{i}-rgb.png"))).convert("RGB"))
        out.append(a)
    return out
def regions(obs,initial,expected):
    table={};uniform={};pts=[];vv,ff=h.compile_parts(initial)
    for i,a in enumerate(obs):
        pred=v.ray(vv,ff,a["camera"]);cl=d.classify(a,pred);d.lift_cells(a,cl,a["camera"],i,table)
        q=o.lift(a);pts.append(q)
        keys=np.floor(q/d.STEP).astype(int)
        for k in keys:
            k=tuple(map(int,k));r=uniform.setdefault(k,{"views":set(),"count":0});r["views"].add(i);r["count"]+=1
    ranked=[{"cell":list(k),"center_normalized":((np.array(k)+.5)*d.STEP).tolist(),"view_indices":sorted(r["views"]),"missing_samples":r["missing"],"too_far_samples":r["too_far"]} for k,r in table.items()]
    ranked.sort(key=lambda r:(-len(r["view_indices"]),-(r["missing_samples"]+r["too_far_samples"]),r["cell"]))
    assert ranked[:64]==expected["ranked_targets"] and len(ranked)==expected["total_cells"]
    # Uniform spatial coverage baseline, not a second residual policy:
    # deterministic farthest-center traversal of occupied observed cells.
    keys=sorted(uniform);assert len(keys)>=REGIONS and len(ranked)>=REGIONS
    centers=(np.asarray(keys)+.5)*d.STEP;start=max(range(len(keys)),key=lambda i:(uniform[keys[i]]["count"],-i));indices=[start]
    dist=np.sum((centers-centers[start])**2,axis=1);dist[start]=-1
    while len(indices)<REGIONS:
        j=int(np.argmax(dist));indices.append(j);dist=np.minimum(dist,np.sum((centers-centers[j])**2,axis=1));dist[indices]=-1
    return np.concatenate(pts),{"uniform":[centers[i].tolist() for i in indices],"residual":[x["center_normalized"] for x in ranked[:REGIONS]]}
def proposals(points,centers):
    out=[]
    for center in centers:
        dist=np.linalg.norm(points-np.asarray(center),axis=1)
        for radius in (.12,.21):
            q=points[dist<=radius]
            if len(q)<40:q=points[np.argsort(dist,kind="stable")[:40]]
            R=s.pca(q)
            for power in (2.,4.):
                part=s.fit_local(q,R,power,.95);vv,ff=h.mesh(part);assert p.valid(p.audit(vv,ff));out.append(part)
    assert len(out)==REGIONS*4
    return out
class Search:
    def __init__(self,obs,initial,proposals):
        self.parts=initial+proposals;self.initial=list(range(len(initial)));self.cost=[h.cost(q) for q in self.parts];self.keys=[h.encode(q) for q in self.parts]
        self.target=s.targets(obs);self.fg=int(np.isfinite(self.target).sum());self.cache=[]
        for q in self.parts:
            vv,ff=h.mesh(q);a=s.render_depth(vv,ff,obs);ix=np.flatnonzero(np.isfinite(a)).astype(np.int32);self.cache.append((ix,a[ix]))
        assert self.admissible(self.initial)
    def admissible(self,ids):
        return 0<len(ids)<=PARTS and len({self.keys[i] for i in ids})==len(ids) and sum(self.cost[i] for i in ids)<=FIELDS
    def prediction(self,ids):
        cur=np.full_like(self.target,np.inf)
        for i in ids:s.combine(cur,self.cache[i])
        return cur
    def run(self):
        start=time.monotonic();best=self.initial.copy();current=float(s.total_loss(self.prediction(best),self.target));initial=current
        calls=pixels=step=updates=0;full=1;rows={};trace=[]
        for cap in CAPS:
            while calls<cap:
                # Same cyclic replacement/fill schedule, no oracle or held-view feedback.
                fill=step%5==4 and len(best)<PARTS and sum(self.cost[i] for i in best)+16<=FIELDS
                slot=step%len(best);rest=best.copy() if fill else best[:slot]+best[slot+1:];step+=1
                used={self.keys[i] for i in rest};spent=sum(self.cost[i] for i in rest)
                eligible=[i for i in range(len(self.parts)) if self.keys[i] not in used and spent+self.cost[i]<=FIELDS]
                if not eligible:raise AssertionError("no eligible restoration")
                offset=(step*17)%len(eligible);eligible=eligible[offset:]+eligible[:offset]
                cur=self.prediction(rest);old=float(s.total_loss(cur,self.target));full+=1
                best_rank=None;pick=None
                for i in eligible[:cap-calls]:
                    ix,z=self.cache[i];gain=float(s.gain(cur,self.target,ix,z));calls+=1;pixels+=len(ix)
                    rank=(gain,-i)
                    if best_rank is None or rank>best_rank:best_rank=rank;pick=i
                trial=rest+[pick];assert self.admissible(trial)
                value=float(s.total_loss(self.prediction(trial),self.target));full+=1
                if value<current-1e-7:
                    best=trial;current=value;updates+=1;trace.append({"calls":calls,"loss":current/self.fg,"parts":len(best),"fields":sum(self.cost[i] for i in best)})
                elif rest and self.admissible(rest) and old<current-1e-7:
                    best=rest;current=old;updates+=1;trace.append({"calls":calls,"loss":current/self.fg,"parts":len(best),"fields":sum(self.cost[i] for i in best)})
            assert calls==cap and current<=initial+1e-7
            rows[cap]={"ids":best.copy(),"stats":{"logical_scores":calls,"sparse_pixels_visited":pixels,"full_loss_calls":full,"updates":updates,"observed_objective":current/self.fg,"seconds":time.monotonic()-start}}
        return rows,trace
def case(refzip,modelzip,diagzip,name,out):
    out.mkdir();prior=json.loads(modelzip.read(name+"/report.json"));freeze=modelzip.read(name+"/frozen-candidates.json");assert sha(freeze)==prior["freeze_sha256"]
    selected=json.loads(freeze)["selected_observed_only"];assert selected==prior["selected_observed_only"];r=json.loads(freeze)["rows"][selected]
    rb=modelzip.read(f"{name}/{selected}-recipe.json");gb=modelzip.read(f"{name}/{selected}-candidate.glb")
    assert sha(rb)==r["recipe_sha256"] and sha(gb)==r["glb_sha256"]
    initial=json.loads(rb)["parts"];vv,ff=h.compile_parts(initial);assert p.glb(vv,ff)==gb
    dr=json.loads(diagzip.read(name+"/report.json"));target=diagzip.read(name+"/observed-residual-targets.json");assert sha(target)==dr["observed_targets_sha256"]
    expected=json.loads(target);assert expected["selected"]==selected
    obs=load_views(refzip,name,"observed",h.OBS);points,centers=regions(obs,initial,expected)
    target_loss=s.targets(obs);fg=int(np.isfinite(target_loss).sum());base_loss=float(s.total_loss(s.render_depth(vv,ff,obs),target_loss)/fg)
    assert abs(base_loss-r["observed"]["objective"])<1e-8
    products={"initial":(initial,vv,ff,rb,gb)};records={"initial":{"fields":sum(map(h.cost,initial)),"parts":len(initial),"observed_objective":base_loss,"recipe_sha256":sha(rb),"glb_sha256":sha(gb)}}
    trace={};region_hash={}
    for arm,cs in centers.items():
        pool=proposals(points,cs);write(out/f"{arm}-proposal-pool.json",{"centers":cs,"parts":pool});region_hash[arm]=sha((out/f"{arm}-proposal-pool.json").read_bytes())
        search=Search(obs,initial,pool);snap,trace[arm]=search.run()
        for cap,x in snap.items():
            parts=[search.parts[i] for i in x["ids"]];assert search.admissible(x["ids"])
            recipe={"schema":"oneirifact.public-rdte.residual02/v1","parts":parts,"source_recipe_sha256":sha(rb),"authored_structure":"UNKNOWN","unknown_hidden_geometry":True,"not_native_graph":True}
            b=h.encode(recipe);q,t=h.compile_parts(parts);g=p.glb(q,t);aa,bb=h.compile_parts(json.loads(b)["parts"]);assert p.glb(aa,bb)==g
            tag=f"{arm}-{cap}";products[tag]=(parts,q,t,b,g);records[tag]={"fields":sum(map(h.cost,parts)),"parts":len(parts),"recipe_sha256":sha(b),"glb_sha256":sha(g),**x["stats"]}
            (out/f"{tag}-recipe.json").write_bytes(b);(out/f"{tag}-candidate.glb").write_bytes(g)
    frozen={"subject":name,"initial_source":selected,"initial_recipe_sha256":sha(rb),"residual_target_sha256":sha(target),"proposal_pool_sha256":region_hash,"records":records,"trace":trace,"selection":"observed-only ray loss; two fixed caps; no held selection"}
    write(out/"frozen.json",frozen);digest=sha((out/"frozen.json").read_bytes())
    # Historical held views are only read here, after all candidate identities are frozen.
    held=load_views(refzip,name,"held",h.HELD);scores={};panels={}
    for tag,(parts,q,t,b,g) in products.items():
        metric,rr=h.metric(held,q,t);scores[tag]={"held_iou":metric["mean_iou"],"held_depth_mae":metric["mean_overlap_depth_mae"],**records[tag]}
        if tag=="initial" or tag.endswith("8192"):panels[tag]=rr
    assert abs(scores["initial"]["held_iou"]-prior["scores"][selected]["held"]["mean_iou"])<1e-9
    h.review(out/"review.png",held,panels)
    rec=json.loads(products["residual-8192"][3]);part=rec["parts"][0]
    if part["kind"]=="loft":part["stations"][1][3]*=1.1
    else:part["radii"][0]*=1.1
    q,t=h.compile_parts(rec["parts"]);edited=p.glb(q,t);assert sha(edited)!=records["residual-8192"]["glb_sha256"]
    write(out/"edited-recipe.json",rec);(out/"edited-example.glb").write_bytes(edited)
    report={"subject":name,"freeze_sha256":digest,"scores":scores,"scope":"Historical held regression on existing normalized source fixtures, not independent new reconstruction truth; geometric proxies only."}
    write(out/"report.json",report);print(json.dumps(report,sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--group",choices=list(PINS),required=True);a.add_argument("--reference",type=Path,required=True);a.add_argument("--candidates",type=Path,required=True);a.add_argument("--diagnostic",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(d.__file__).read_bytes())=="faa61714558c2a61e746b131ad78e228d3b1f68a";d.controls()
    pr,pc,names=d.PINS[a.group];pd=PINS[a.group]
    with d.archive(a.reference,pr,d.HEADS[0]) as ref,d.archive(a.candidates,pc,d.HEADS[1]) as mod,d.archive(a.diagnostic,pd,HEAD) as diag:
        reports=[case(ref,mod,diag,n,a.out/n) for n in names]
    write(a.out/"report.json",{"group":a.group,"subjects":reports,"source_sha256":sha(Path(__file__).read_bytes()),"design":{"regions":REGIONS,"new_proposals_per_arm":REGIONS*4,"logical_caps":CAPS,"field_cap":FIELDS,"part_cap":PARTS,"paired_subjects":list(names)}})
if __name__=="__main__":main()
