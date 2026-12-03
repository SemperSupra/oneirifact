#!/usr/bin/env python3
"""DOE-VIEW-01: prospective acquisition policies with explicit unknown rays."""
import argparse,hashlib,importlib.util,itertools,json,sys,time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import maximum_filter,minimum_filter
spec=importlib.util.spec_from_file_location("cd02",Path(__file__).resolve().parents[1]/"reconstruction-cd02-heterogeneous-v1/experiment.py")
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
m=c.m;p=c.p;s=c.s;o=c.o
CAMERAS=[(17,9),(47,-24),(77,34),(107,-11),(137,25),(167,-36),(197,11),(227,-22),(257,39),(287,-15),(317,23),(347,-34)]
HELD=[(36,43),(119,-40),(218,29),(331,-7)]
STRIPES=(80,80,52,111,80,43,117,80,63,100,41,119)
FACTORS={"components":[1,3,6],"sensor":["complete","shifted_stripe"],"view_budget":[3,5]}
ARMS=("angular","mask_only","adaptive")
SEEDS=(38303,90721)
GRID=np.stack(np.meshgrid(*[np.linspace(-.76,.76,25)]*3,indexing="ij"),axis=-1).reshape(-1,3)
MARGIN=.065
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def encode(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def metadata(sensor):
    rows=[]
    for i,angle in enumerate(CAMERAS):
        known=np.ones((o.N,o.N),bool)
        if sensor=="shifted_stripe":
            k=STRIPES[i]
            if i%2:known[k-22:k+22,:]=False
            else:known[:,k-22:k+22]=False
        rows.append({"angle":angle,"camera":o.camera(*angle),"known":known})
    return rows
def projection(points,cam):
    q=points@cam.T;x=np.floor(o.MID+o.PIX*q[:,0]).astype(int);y=np.floor(o.MID-o.PIX*q[:,1]).astype(int)
    valid=(x>=0)&(x<o.N)&(y>=0)&(y<o.N)
    return y,x,o.DIST-q[:,2],valid
def compatibility(obs):
    # Outer compatibility hypothesis only. Outside frame and unknown neighbors never carve.
    support=np.ones(len(GRID),bool)
    for a in obs:
        y,x,depth,inside=projection(GRID,a["camera"])
        known=a["known"];near_unknown=maximum_filter(~known,size=3,mode="constant",cval=True)
        nearest=minimum_filter(np.where(a["mask"],a["depth"],np.inf),size=3,mode="constant",cval=np.inf)
        idx=np.flatnonzero(inside);z=nearest[y[idx],x[idx]]
        possible=near_unknown[y[idx],x[idx]]|(np.isfinite(z)&(depth[idx]>=z-MARGIN))
        support[idx]&=possible
    return support
def coverage(points,meta):
    if not len(points):return 0.
    y,x,_,valid=projection(points,meta["camera"]);idx=np.flatnonzero(valid)
    return float(meta["known"][y[idx],x[idx]].sum()/len(points))
def choose(arm,meta,used,obs):
    if not used:return 0,{"initial_common":True}
    support=compatibility(obs) if arm=="adaptive" else np.ones(len(GRID),bool)
    active=GRID[support];fallback=not len(active)
    if fallback:active=GRID
    scores=[]
    for i,q in enumerate(meta):
        if i in used:continue
        direction=q["camera"][2]
        novelty=min((1-float(np.dot(direction,meta[j]["camera"][2])))/2 for j in used)
        novelty=float(np.clip(novelty,0,1))
        cov=1. if arm=="angular" else coverage(active,q)
        rank=novelty if arm=="angular" else cov*(.25+.75*novelty)
        scores.append({"index":i,"novelty":novelty,"expected_known_grid_fraction":cov,"rank":rank})
    best=max(scores,key=lambda q:(q["rank"],-q["index"]))
    return best["index"],{"support_grid_count":int(support.sum()),"empty_support_fallback":fallback,"candidates":scores}
def acquire(arm,meta,capture):
    used=[];obs=[];trace=[]
    for i in range(max(FACTORS["view_budget"])):
        pick,evidence=choose(arm,meta,used,obs)
        assert pick not in used
        # The only oracle access: actual selected camera capture. Selector never receives future images.
        a=capture(pick);used.append(pick);obs.append(a)
        trace.append({"step":i+1,"selected_index":pick,"evidence_before_capture":evidence,"known_foreground_after_capture":int(a["mask"].sum()),"known_pixels":int(a["known"].sum())})
    return used,obs,trace
def controls():
    cam=o.camera(*CAMERAS[0]);blank={"camera":cam,"mask":np.zeros((o.N,o.N),bool),"depth":np.zeros((o.N,o.N),np.float32),"known":np.zeros((o.N,o.N),bool)}
    assert compatibility([blank]).all()
    # Known empty ray constrains only the portion inside the frame; no evidence is not empty space.
    known={**blank,"known":np.ones((o.N,o.N),bool)}
    assert compatibility([known]).sum()<len(GRID)
    meta=metadata("shifted_stripe");a,ev=choose("adaptive",meta,[0],[blank]);assert a!=0 and len(ev["candidates"])==len(meta)-1
    return {"unknown_not_empty":True,"known_empty_carves":True,"no_repeated_camera":True}
def run_pair(out,seed,n,sensor):
    out.mkdir();start=time.monotonic();v,f,truth=c.oracle(n,"mixed",seed);ref=p.glb(v,f);meta=metadata(sensor);cache={}
    # Capture function has oracle source, but exposes only a selected, sensor-masked observation.
    def capture(i):
        if i not in cache:
            a=o.render(v,f,meta[i]["camera"]);known=meta[i]["known"].copy()
            a["known"]=known;a["mask"]&=known;a["depth"]=np.where(a["mask"],a["depth"],0)
            a["rgb"]=a["rgb"].copy();a["rgb"][~known]=[180,180,180];cache[i]=a
        return cache[i]
    traces={};frozen={"components":n,"sensor":sensor,"camera_metadata":[{"angle":q["angle"],"known_mask_sha256":sha(q["known"].astype(np.uint8).tobytes())} for q in meta],"held_cameras":HELD,"arms":{}}
    products={}
    for arm in ARMS:
        used,obs,trace=acquire(arm,meta,capture);traces[arm]=(used,obs)
        r={"indices":used,"trace":trace,"budgets":{}}
        for budget in FACTORS["view_budget"]:
            records,meshes,choices,features,counts=c.search(obs[:budget],seed)
            tag=choices.get("mixed");sel=None
            if tag is not None:
                rec,q,g,rb,b=meshes[tag];sel=records[tag]
                assert sha(rb)==sel["recipe_sha256"] and sha(b)==sel["glb_sha256"]
                (out/f"{arm}-{budget}-selected.glb").write_bytes(b);(out/f"{arm}-{budget}-recipe.json").write_bytes(rb)
                products[(arm,budget)]=(rec,q,g)
            r["budgets"][str(budget)]={"selected":tag,"selected_record":sel,"records":records,"features":features,"counts":counts,"known_foreground":sum(int(a["mask"].sum()) for a in obs[:budget]),"selected_indices":used[:budget],"unknown_hidden_geometry":True}
        frozen["arms"][arm]=r
    # Retain exactly acquired observations and camera availability; unselected source images are never acquired.
    for i,a in sorted(cache.items()):
        o.save_obs(out,f"acquired-{i}",a);Image.fromarray(a["known"].astype(np.uint8)*255).save(out/f"acquired-{i}-known.png")
    write(out/"frozen.json",frozen);digest=sha((out/"frozen.json").read_bytes())
    # Evaluation only after every acquisition decision and selected recipe is frozen.
    held=m.render(v,f,HELD);(out/"reference.glb").write_bytes(ref);write(out/"reference-oracle.json",truth)
    full={i:int(o.render(v,f,meta[i]["camera"])["mask"].sum()) for i in cache}
    rows=[]
    for budget in FACTORS["view_budget"]:
        scores={};panels={}
        for arm in ARMS:
            used,obs=traces[arm];r=frozen["arms"][arm]["budgets"][str(budget)];fg=r["known_foreground"];total=sum(full[i] for i in used[:budget])
            assert fg<=total
            sc={"selected":r["selected"],"observed_foreground":fg,"potential_foreground":total,"visible_sample_fraction":float(fg/max(1,total)),"counts":r["counts"],"held_iou":None,"held_depth_mae":None,"joint_correct":False,"authored_count":"UNKNOWN"}
            if (arm,budget) in products:
                rec,q,g=products[(arm,budget)];metric,rr=m.metric(held,q,g);match=c.matches(rec["parts"],truth)
                sc.update({"held_iou":metric["mean_iou"],"held_depth_mae":metric["mean_depth_mae"],"geometric_center_match":match,"joint_correct":match["correct"] and metric["mean_iou"]>=.90});panels[arm]=rr
            scores[arm]=sc
        m.review(out,held,panels);(out/"review.png").rename(out/f"review-{budget}.png")
        rows.append({"factors":{"components":n,"sensor":sensor,"view_budget":budget},"scores":scores})
    report={"components":n,"sensor":sensor,"seed":seed,"reference_sha256":sha(ref),"freeze_sha256":digest,"rows":rows,"unique_acquired_cameras":len(cache),"seconds":time.monotonic()-start}
    write(out/"report.json",report);print(json.dumps({"components":n,"sensor":sensor,"rows":[{"factors":r["factors"],"scores":{k:{j:z[j] for j in ("selected","observed_foreground","visible_sample_fraction","held_iou","joint_correct")} for k,z in r["scores"].items()}} for r in rows]},sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=SEEDS,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(c.__file__).read_bytes())=="10b00ea1b8ac7e581e867963c5d1389555c92f09";o.control();ctrl=controls();assert not set(CAMERAS)&set(HELD)
    design=list(itertools.product(FACTORS["components"],FACTORS["sensor"]));order=np.random.default_rng(a.seed+7).permutation(len(design))
    write(a.out/"design.json",{"design":"3x2 whole plots; nested paired 3/5 camera budgets and three acquisition policies; randomized whole-plot order per seed block","seed":a.seed,"factors":FACTORS,"order":[list(design[i]) for i in order],"camera_catalog":CAMERAS,"held_cameras":HELD,"primary":"intention-to-treat held IoU (no proposal=0), proposal rate and known foreground fraction; compare within block","secondary":"depth, geometric center matching, actual downstream work; no authored structure inferred","scope":"simulated calibrated camera catalog and known sensor mask; no true occupancy guarantee or physical capture claim"})
    reports=[run_pair(a.out/f"cell-{i:02d}",a.seed,*design[i]) for i in order];assert len({r["reference_sha256"] for r in reports})==3
    rows=[row for r in reports for row in r["rows"]]
    report={"seed":a.seed,"source_sha256":sha(Path(__file__).read_bytes()),"cells":len(rows),"controls":ctrl,"rows":rows,"reference_hashes":sorted({r["reference_sha256"] for r in reports})}
    write(a.out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="rows"},sort_keys=True),flush=True)
if __name__=="__main__":main()
