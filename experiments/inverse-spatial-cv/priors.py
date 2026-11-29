"""Fresh source-free inverse CSG prior ablation. No native Foundry or scan.
Fixed protocols before sampling. Test truth only consulted after frozen selections.
"""
import sys,json,time,resource,hashlib,zipfile
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-r226"))
import spatial_ablation as base
old=base.old
PIN="c219be2221d8c739ce2d1a6842d4010830b83b13079b11643ab11441609b73f6"
# Three new fixtures, not R226 test objects. All inside sampled domain.
def fixtures():
    e=old.entry;p=old.primitive
    return {
      "centered-annulus":[e(p("cylinder",(0,0,0),(.69,1.27))),e(p("cylinder",(0,0,0),(.31,1.72)),"difference")],
      "offset-bore":[e(p("box",(0,0,0),(1.36,1.44,1.02))),e(p("cylinder",(.08,-.25,0),(.27,1.65)),"difference")],
      "separated-lobes":[e(p("sphere",(-.53,0,0),(.35,))),e(p("sphere",(.53,0,0),(.36,)),"union")]
    }
def library():
    p=old.primitive
    return old.library()+[p("sphere",(x,y,0),(r,)) for x,y in [(-.5,0),(.5,0),(0,-.25),(0,.25)] for r in (.3,.4,.5)]+[p("cylinder",(0,y,0),(r,h)) for y in (-.25,.25) for r in (.25,.35) for h in (1.2,1.8)]
def refine_sym(prog,x,y):
    layout=[];v=[];bounds=[]
    for s in prog:
        p=s["primitive"];n=len(p["dims"]);layout.append((p["op"],s["combine"],n))
        v += [p["center"][0],p["center"][2]]+p["dims"]
        bounds += [(-.85,.85)]*2+[(.08,2.2)]*n
    def unpack(a):
        out=[];i=0
        for k,op,n in layout:
            out.append(old.entry(old.primitive(k,(a[i],0,a[i+1]),a[i+2:i+2+n]),op));i+=2+n
        return out
    sign=np.where(y,-1.,1.)
    def loss(a):return float(np.mean(np.logaddexp(0,-sign*old.eval_program(unpack(a),x)/.025)))
    return unpack(minimize(loss,np.array(v),method="Powell",bounds=bounds,options={"maxfev":650,"ftol":1e-5}).x)
def candidates(x,y,pool):
    a=old.search(x,y,pool,1,1);b=old.search(x,y,pool,8,2);c=old.search(x,y,pool,8,3)
    sympool=[p for p in pool if p["center"][1]==0.]
    d=old.search(x,y,sympool,8,2);e=old.search(x,y,sympool,8,3)
    return {"single":a,"single-refine":old.refine(a,x,y),"two-refine":old.refine(b,x,y),
            "beam":c,"beam-refine":old.refine(c,x,y),"sym-two":refine_sym(d,x,y),"sym-three":refine_sym(e,x,y)}
def samples(rng,n,lo,hi):
    x=rng.uniform(-1.15,1.15,(n,3));x[:,1]=rng.uniform(lo,hi,n);return x
def field_metrics(p,x,y):return base.metrics(p,x,y)
def cv_select(folds,full,penalty,allowed):
    # The objective is predeclared: mean equal-weight spatial-block IoU,
    # minus 0.01 per additional node (when enabled). No external test.
    def rank(k):
        vals=[f[k]["iou"] for f in folds];nodes=[f[k]["nodes"] for f in folds]
        return (float(np.mean(vals)-penalty*(np.mean(nodes)-1)), -len(full[k]), k)
    return max(allowed,key=rank)
def run(archive,out):
    started=time.monotonic();out.mkdir(parents=True,exist_ok=False)
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==PIN
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        prev=json.loads(z.read("receipt.json"))
    pool=library();rng=np.random.default_rng(26719)
    train=samples(rng,7200,-1.15,.20);val=samples(rng,12000,-1.15,.20)
    # Fresh withheld slab y>.20, never used in fitting, CV, or model choice.
    te=samples(rng,40000,.20,1.15)
    # Three x-blocks of observations for genuine train/refit/validate CV.
    blocks=np.digitize(train[:,0],[-1.15/3,1.15/3])
    results=[];tags=["reference","observed-score","cv-free","cv-complexity","cv-symmetry","cv-topology-oracle"]
    im=Image.new("RGB",(1240,680),"#17232f");draw=ImageDraw.Draw(im)
    draw.text((10,10),"Fresh spatial holdout y > .20 | common-view actual 64-grid geometry",fill="white")
    for i,(name,truth) in enumerate(fixtures().items()):
        y=old.eval_program(truth,train)<0;yv=old.eval_program(truth,val)<0
        folds=[]
        for k in range(3):
            take=blocks!=k;held=~take
            proposals=candidates(train[take],y[take],pool)
            folds.append({n:dict(field_metrics(p,train[held],y[held]),nodes=len(p),program=p) for n,p in proposals.items()})
        full=candidates(train,y,pool)
        free=[n for n in full if not n.startswith("sym")]
        validation={n:field_metrics(p,val,yv) for n,p in full.items()}
        choices={"observed-score":max(free,key=lambda n:(validation[n]["iou"],-len(full[n]),n)),
          "cv-free":cv_select(folds,full,0.,free),
          "cv-complexity":cv_select(folds,full,.01,free),
          "cv-symmetry":cv_select(folds,full,.01,list(full))}
        # Separate explicitly privileged comparator: complete-object topology.
        prior=base.topology(truth);topos={n:base.topology(p) for n,p in full.items()}
        eligible=[n for n in full if topos[n]==prior]
        choices["cv-topology-oracle"]=cv_select(folds,full,.01,eligible) if eligible else None
        # Commit selections to disk BEFORE withheld labels are evaluated.
        frozen={"fixture":name,"choices":choices,"folds":folds,"programs":full,"validation":validation,"topology_prior":prior}
        fp=out/(name+"-frozen.json");fp.write_text(json.dumps(frozen,indent=2))
        ytest=old.eval_program(truth,te)<0
        rows={n:dict(field_metrics(p,te,ytest),topology=topos[n],topology_match=topos[n]==prior) for n,p in full.items()}
        progs={"reference":truth,**{k:full[v] for k,v in choices.items() if v is not None}}
        meshrows={}
        for j,tag in enumerate(tags):
            left=160+176*j;top=33+212*i
            if tag not in progs:
                draw.text((left,top+70),"NO MATCH",fill="white");continue
            p=progs[tag]
            try:
                v,f,m=base.mesh(p,64);v32,f32,m32=base.mesh(p,32)
                base.export(out/f"{name}-{tag}-64.obj",v,f);base.export(out/f"{name}-{tag}-32.obj",v32,f32)
                im.paste(base.render(v,f,(.56,.34)),(left,top))
                meshrows[tag]={"grid64":m,"grid32":m32}
            except (AssertionError,ValueError):
                draw.text((left,top+65),"MESH HELD",fill="white")
                meshrows[tag]={"status":"HELD_DOMAIN_OR_EMPTY"}
            score=1. if tag=="reference" else rows[choices[tag]]["iou"]
            draw.text((left+3,top+172),tag+"\nIoU "+format(score,".4f"),fill="white")
        draw.text((4,top+20),name+"\nnew fixture",fill="white")
        results.append({"fixture":name,"reference_program":truth,"selected":choices,"candidate_test":rows,"frozen_sha256":hashlib.sha256(fp.read_bytes()).hexdigest(),"mesh":meshrows})
    im.save(out/"comparison.png")
    receipt={"schema":"oneirifact.inverse-spatial-cv-priors/v1","scope":"original synthetic, not native or anatomy evidence","seed":26719,"train":7200,"validation":12000,"test":40000,"holdout":"y>.20","cv":"three refit x blocks in observed y<=.20; mean IoU","complexity_penalty":.01,"symmetry_prior":"optional all primitive centers fixed to y=0; not a measured fact","topology_oracle":"explicit complete-reference topology at 32/64, not blind","prior_artifact_sha256":PIN,"prior_scope":prev["scope"],"elapsed_s":time.monotonic()-started,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"results":results}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2))
    print("CV_PRIORS_RESULT",json.dumps({"elapsed_s":receipt["elapsed_s"],"peak_rss_kib":receipt["peak_rss_kib"],"results":[{"fixture":r["fixture"],"selected":{k:None if v is None else {"name":v,"iou":round(r["candidate_test"][v]["iou"],5),"topology":r["candidate_test"][v]["topology_match"],"mesh":r["mesh"].get(k)} for k,v in r["selected"].items()}} for r in results]}))
if __name__=="__main__":run(Path(sys.argv[1]),Path(sys.argv[2]))
