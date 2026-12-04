#!/usr/bin/env python3
"""DOE RES03: prospective camera-block validation on previously admitted actual source meshes."""
import argparse,hashlib,json,sys,time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-residual02-targeted-v1"))
import refine as r
d=r.d;v=d.v;h=r.h;p=r.p;s=r.s;o=r.o
FIT=[(14,22),(108,-29),(196,18),(302,-24)]
VAL=[(62,-39),(246,43)]
HELD=[(37,36),(153,-38),(216,33),(328,-17)]
CAPS=(2048,4096);ARMS=("uniform","residual","mixed")
def sha(b):return hashlib.sha256(b).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def regions(obs,initial):
    q,f=h.compile_parts(initial);table={};all_cells={};pts=[]
    for i,a in enumerate(obs):
        pred=v.ray(q,f,a["camera"]);cl=d.classify(a,pred);d.lift_cells(a,cl,a["camera"],i,table)
        xyz=o.lift(a);pts.append(xyz)
        for k in np.floor(xyz/d.STEP).astype(int):
            k=tuple(map(int,k));all_cells[k]=all_cells.get(k,0)+1
    keys=sorted(all_cells);assert len(keys)>=32
    centers=(np.asarray(keys)+.5)*d.STEP;start=max(range(len(keys)),key=lambda i:(all_cells[keys[i]],-i));indices=[start]
    dist=np.sum((centers-centers[start])**2,axis=1);dist[start]=-1
    while len(indices)<32:
        j=int(np.argmax(dist));indices.append(j);dist=np.minimum(dist,np.sum((centers-centers[j])**2,axis=1));dist[indices]=-1
    uniform=[keys[i] for i in indices]
    residual=sorted(table,key=lambda k:(-len(table[k]["views"]),-(table[k]["missing"]+table[k]["too_far"]),k))
    # Fill insufficient residual support with distinct spatial cells, explicitly counted.
    pure=(residual+[k for k in uniform if k not in residual])[:32];assert len(pure)==32
    mix=uniform[:16]+[k for k in residual if k not in uniform[:16]][:16]
    mix+=( [k for k in uniform if k not in mix][:32-len(mix)] )
    assert len(set(mix))==len(mix)==32
    cells={"uniform":uniform,"residual":pure,"mixed":mix}
    return np.concatenate(pts),{k:((np.asarray(z)+.5)*d.STEP).tolist() for k,z in cells.items()},{"residual_cells":len(residual),"residual_fallbacks":max(0,32-len(residual)),"mixed_residual_cells":sum(k in table for k in mix[16:]),"cells":cells}
def save_views(out,tag,views):
    for i,a in enumerate(views):o.save_obs(out,f"{tag}-{i}",a)
def main():
    a=argparse.ArgumentParser();a.add_argument("--kind",choices=("museum","character"),required=True);a.add_argument("--input",type=Path,required=True);a.add_argument("--sha256");a.add_argument("--out",type=Path,required=True);a=a.parse_args()
    start=time.monotonic();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(r.__file__).read_bytes())=="914ce1f04570ce1b20815a9e3737d2f7b5f6d1b5"
    assert p.blob(Path(h.__file__).read_bytes())=="c323f16aa1df8003cc9ed16306cbf0ca80628fed"
    assert len(set(FIT+VAL+HELD+h.OBS+h.HELD))==len(FIT+VAL+HELD+h.OBS+h.HELD)
    d.controls();source_v,source_f,identity=o.source(a)
    if a.kind=="character":
        x=json.loads(a.input.read_text());assert x["prior_walking_delta"]>1e-4 and x["max_prior_pose_vertex_delta"]>1e-4
        identity.update({k:x[k] for k in ("prior_clip","prior_seconds","max_prior_pose_vertex_delta","prior_walking_seconds","prior_walking_delta")})
    fit=[o.render(source_v,source_f,o.camera(*ang)) for ang in FIT];assert all(x["mask"].sum()>100 for x in fit);save_views(a.out,"fit",fit)
    pts=np.concatenate([o.lift(x) for x in fit]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),24000),dtype=int)]
    nodes,_=s.hierarchy(pts);assert len(nodes)>=h.MAX_NODES
    h.BUDGETS=(512,);snaps,initial_stats=h.search(fit,nodes[:h.MAX_NODES],True);initial=snaps[512]
    points,centers,region_stats=regions(fit,initial);records={};products={};pool_hashes={};traces={}
    def admit(tag,parts,stats):
        rec={"schema":"oneirifact.public-rdte.res03/v1","parts":parts,"authored_structure":"UNKNOWN","unknown_hidden_geometry":True,"not_native_graph":True}
        rb=h.encode(rec);q,f=h.compile_parts(parts);b=p.glb(q,f);qq,ff=h.compile_parts(json.loads(rb)["parts"]);assert p.glb(qq,ff)==b
        for part in parts:vv,tt=h.mesh(part);assert p.valid(p.audit(vv,tt))
        score,_=h.metric(fit,q,f)
        records[tag]={"recipe_sha256":sha(rb),"glb_sha256":sha(b),"parts":len(parts),"fields":sum(map(h.cost,parts)),"fit":score,"search":stats}
        products[tag]=(rec,q,f);(a.out/(tag+"-recipe.json")).write_bytes(rb);(a.out/(tag+"-candidate.glb")).write_bytes(b)
    admit("initial",initial,initial_stats);r.CAPS=CAPS
    for arm in ARMS:
        pool=r.proposals(points,centers[arm]);assert len(pool)==128
        path=a.out/(arm+"-pool.json");write(path,{"centers":centers[arm],"parts":pool});pool_hashes[arm]=sha(path.read_bytes())
        engine=r.Search(fit,initial,pool);snap,trace=engine.run();traces[arm]=trace
        for cap,x in snap.items():
            assert x["stats"]["logical_scores"]==cap
            admit(f"{arm}-{cap}",[engine.parts[i] for i in x["ids"]],x["stats"])
    write(a.out/"fit-freeze.json",{"records":records,"pool_hashes":pool_hashes,"traces":traces,"regions":region_stats,"fit_cameras":FIT,"validation_cameras":VAL,"final_cameras":HELD})
    freeze=sha((a.out/"fit-freeze.json").read_bytes())
    # No validation reference pixels exposed until every candidate and fitting result is immutable.
    val=[o.render(source_v,source_f,o.camera(*ang)) for ang in VAL];save_views(a.out,"validation",val)
    validation={tag:h.metric(val,q,f)[0] for tag,(_,q,f) in products.items()}
    picks={}
    for cap in CAPS:
        eligible=["initial"]+[f"{arm}-{n}" for arm in ARMS for n in CAPS if n<=cap]
        picks[str(cap)]={"fit_only":min(eligible,key=lambda k:(records[k]["fit"]["objective"],records[k]["fields"],k)),
                          "camera_block":min(eligible,key=lambda k:(validation[k]["objective"],records[k]["fit"]["objective"],records[k]["fields"],k))}
    write(a.out/"selection-freeze.json",{"fit_freeze_sha256":freeze,"validation":validation,"selected":picks,"selection":"fixed validation objective, then fit loss, fields, tag; no final images"})
    selected_hash=sha((a.out/"selection-freeze.json").read_bytes())
    # Final prospective camera block, never fed to optimizer or selection.
    held=[o.render(source_v,source_f,o.camera(*ang)) for ang in HELD];save_views(a.out,"held",held)
    scores={};panels={}
    for tag,(rec,q,f) in products.items():
        metric,rr=h.metric(held,q,f);scores[tag]={"held":metric,"validation":validation[tag],**records[tag]}
        if tag=="initial" or tag.endswith("4096"):panels[tag]=rr
    h.review(a.out/"review.png",held,panels)
    rec=json.loads(json.dumps(products[picks["4096"]["camera_block"]][0]));part=rec["parts"][0]
    if part["kind"]=="loft":part["stations"][1][3]*=1.1
    else:part["radii"][0]*=1.1
    q,f=h.compile_parts(rec["parts"]);eb=p.glb(q,f);assert sha(eb)!=records[picks["4096"]["camera_block"]]["glb_sha256"]
    write(a.out/"edited-recipe.json",rec);(a.out/"edited-example.glb").write_bytes(eb)
    summary={tag:{"fit_loss":x["fit"]["objective"],"validation_loss":x["validation"]["objective"],"held_iou":x["held"]["mean_iou"],"held_depth_mae":x["held"]["mean_overlap_depth_mae"],"fields":x["fields"],"parts":x["parts"],"search":x["search"]} for tag,x in scores.items()}
    report={"identity":identity,"fit_freeze_sha256":freeze,"selection_freeze_sha256":selected_hash,"selected":picks,"scores":scores,"summary":summary,"seconds":time.monotonic()-start,"source_sha256":sha(Path(__file__).read_bytes()),"scope":"New controlled camera blocks on four previously admitted source subjects and new walking sample, not captured-media or independent new subjects; authored structure unknown."}
    write(a.out/"report.json",report);print(json.dumps({k:x for k,x in report.items() if k not in ("scores",)},sort_keys=True),flush=True)
if __name__=="__main__":main()
