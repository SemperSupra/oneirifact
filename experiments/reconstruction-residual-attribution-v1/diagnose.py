#!/usr/bin/env python3
"""Independent observed/held residual attribution for frozen procedural candidates.
Diagnostic only: no fitting on held observations, semantic anatomy or native acceptance.
"""
import argparse,collections,hashlib,io,json,sys,time,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from scipy.ndimage import label
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-independent-ray-v1"))
import verify as v

PINS={
 "museum":((15701133304,1199151,"e1dc93958b4794a8484ee3396d28f24f674477d2130151056a4b82bc9b6e092d"),
           (15704131185,773924,"ea56f4d8b8487518f999d5307478568409500c52f05183071245f72d472aae36"),("mammoth","triceratops")),
 "character":((15700993548,1159873,"b733cf7b6f48ab3ca45dbfe2e811e0e7bf07996d3e0811aa5544bbea012ca431"),
              (15703393272,632146,"00885f1296d728c6e8eef11152453c7b5cc25b73cfae1288e0146da00c1b8532"),("r245-male185flat","r245-female155flat"))}
HEADS=("5d9ff3d1d5d145754180338531630cd11ef22dc1","d162e62cd70bea81af0fb0892babb1f2bc3de12a")
ARMS=("initial","restart","replace")
EPS=.025
STEP=.10
COLORS=np.array([[245,245,245],[91,145,112],[211,62,54],[239,166,45],[116,76,185],[49,122,196]],np.uint8)
CLASSES=("background","within_depth_tolerance","missing","excess","too_near","too_far")
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def archive(path,pin,head):
    data=path.read_bytes();assert (len(data),sha(data))==pin[1:]
    z=zipfile.ZipFile(io.BytesIO(data));names=z.namelist()
    assert len(names)<=500 and len(set(names))==len(names) and sum(x.file_size for x in z.infolist())<=64000000
    assert z.testzip() is None and z.read("source-commit.txt").decode().strip()==head
    return z
def classify(ref,pred,eps=EPS):
    a,b=ref["mask"],pred["mask"];both=a&b
    d=pred["depth"]-ref["depth"]
    c=np.zeros(a.shape,np.uint8)
    c[both]=1;c[a&~b]=2;c[b&~a]=3;c[both&(d < -eps)]=4;c[both&(d > eps)]=5
    assert int((c>0).sum())==int((a|b).sum())
    assert int(np.isin(c,[1,4,5]).sum())==int(both.sum())
    return c
def largest(mask):
    l,n=label(mask,structure=np.ones((3,3),int))
    sizes=np.bincount(l.ravel())[1:]
    return {"components":int(n),"largest_pixels":int(sizes.max()) if len(sizes) else 0}
def stats(ref,pred,c):
    a,b=ref["mask"],pred["mask"];both=a&b
    counts={name:int((c==i).sum()) for i,name in enumerate(CLASSES)}
    assert sum(counts.values())==a.size
    out={"counts":counts,"reference_pixels":int(a.sum()),"candidate_pixels":int(b.sum()),
      "iou":float(both.sum()/max(1,(a|b).sum())),
      "overlap_depth_mae":float(np.abs(ref["depth"][both]-pred["depth"][both]).mean()) if both.any() else None,
      "largest_missing":largest(c==2),"largest_excess":largest(c==3)}
    return out
def lift_cells(ref,c,cam,view,table):
    # Only actual observed first-surface samples for missing / too-far rays.
    # No extra occupancy or bone identity inferred from background/too-near rays.
    yy,xx=np.nonzero(np.isin(c,[2,5]))
    d=ref["depth"][yy,xx]
    xyz=np.column_stack(((xx+.5-v.N/2)/v.PIX,(v.N/2-yy-.5)/v.PIX,v.DIST-d))@cam
    keys=np.floor(xyz/STEP).astype(np.int64)
    for k,i,j in zip(keys,yy,xx):
        key=tuple(map(int,k));r=table.setdefault(key,{"views":set(),"missing":0,"too_far":0})
        r["views"].add(view);r["missing" if c[i,j]==2 else "too_far"]+=1
def panel(path,rows):
    n=v.N;canvas=Image.new("RGB",(n*4,52+n*len(rows)),"white");dr=ImageDraw.Draw(canvas)
    for i,t in enumerate(("Source view","Initial","Restart","Replacement")):dr.text((n*i+4,7),t,fill="black")
    dr.text((3,24),"Green: near depth fit; red: missing; amber: excess; purple: too near; blue: too far",fill="black")
    for j,(rgb,classes) in enumerate(rows):
        canvas.paste(Image.fromarray(rgb),(0,52+j*n))
        for i,c in enumerate(classes):canvas.paste(Image.fromarray(COLORS[c]),((i+1)*n,52+j*n))
    canvas.save(path)
def controls():
    r={"mask":np.array([[True,True,False],[True,True,False]]),"depth":np.array([[1.,1.,0.],[1.,1.,0.]])}
    p={"mask":np.array([[True,False,True],[True,True,False]]),"depth":np.array([[1.,0.,1.],[.9,1.1,0.]])}
    c=classify(r,p);assert np.array_equal(c,np.array([[1,2,3],[4,5,0]]))
    assert stats(r,p,c)["counts"]=={k:1 for k in CLASSES}
    return {**v.independent_controls(),"six_disjoint_classes":True,"pixel_count_conservation":True}
def case(refzip,modelzip,name,out):
    out.mkdir()
    original=json.loads(refzip.read(name+"/frozen-candidates.json"));prior=json.loads(modelzip.read(name+"/report.json"))
    fr=modelzip.read(name+"/frozen-candidates.json");assert sha(fr)==prior["freeze_sha256"];frozen=json.loads(fr)
    assert frozen["selected_observed_only"]==prior["selected_observed_only"] in ARMS
    selected=prior["selected_observed_only"];models={}
    for arm in ARMS:
        b=modelzip.read(f"{name}/{arm}-candidate.glb")
        assert sha(b)==frozen["rows"][arm]["glb_sha256"]
        assert sha(modelzip.read(f"{name}/{arm}-recipe.json"))==frozen["rows"][arm]["recipe_sha256"]
        models[arm]=v.parse_glb(b)
    rows={a:{"observed":[],"held":[]} for a in ARMS}
    cells={};panels={"observed":[],"held":[]}
    for kind in ("observed","held"):
        angles=original[kind+"_cameras"]
        assert len(angles)==(6 if kind=="observed" else 4)
        for i,angle in enumerate(angles):
            cam=v.camera(*angle);ref=v.read_ref(refzip,name,kind,i)
            rgb=np.asarray(Image.open(io.BytesIO(refzip.read(f"{name}/{kind}-{i}-rgb.png"))).convert("RGB"))
            masks=[]
            for arm in ARMS:
                pred=v.ray(*models[arm],cam);c=classify(ref,pred);masks.append(c)
                row=stats(ref,pred,c);row["camera"]=angle
                previous=prior["scores"][arm][kind]["views"][i]
                assert abs(row["iou"]-previous["silhouette_iou"])<1e-9
                assert abs(row["overlap_depth_mae"]-previous["overlap_depth_mae_normalized_units"])<2e-6
                rows[arm][kind].append(row)
                if kind=="observed" and arm==selected:lift_cells(ref,c,cam,i,cells)
            panels[kind].append((rgb,masks))
        panel(out/(kind+"-residuals.png"),panels[kind])
        if kind=="observed":
            ranked=[{"cell":list(k),"center_normalized":((np.array(k)+.5)*STEP).tolist(),"view_indices":sorted(r["views"]),
                "missing_samples":r["missing"],"too_far_samples":r["too_far"]} for k,r in cells.items()]
            ranked.sort(key=lambda r:(-len(r["view_indices"]),-(r["missing_samples"]+r["too_far_samples"]),r["cell"]))
            write(out/"observed-residual-targets.json",{"selected":selected,"cell_width_normalized":STEP,
               "total_cells":len(ranked),"multiview_cells":sum(len(r["view_indices"])>=2 for r in ranked),
               "ranked_targets":ranked[:64],"scope":"proposed search regions from observed missing/too-far surface samples, not occupied volume or anatomical labels; no held observations used"})
            target_sha=sha((out/"observed-residual-targets.json").read_bytes())
    summary={}
    for arm in ARMS:
        summary[arm]={}
        for kind in ("observed","held"):
            rr=rows[arm][kind];tot=collections.Counter()
            for r in rr:tot.update(r["counts"])
            summary[arm][kind]={"counts":dict(tot),"reference_pixels":sum(r["reference_pixels"] for r in rr),
                "mean_iou":float(np.mean([r["iou"] for r in rr])),
                "mean_depth_mae":float(np.mean([r["overlap_depth_mae"] for r in rr])),
                "views":len(rr)}
    report={"subject":name,"selected_observed_only":selected,"depth_tolerance_normalized":EPS,"summary":summary,"rows":rows,
        "observed_targets_sha256":target_sha,"gates":{"independent_ray_matches_recorded_scores":True,"observed_targets_frozen_before_held":True,"pixel_partition_complete":True},
        "scope":"Actual exact candidate geometry, archived controlled synthetic cameras/depth. Held data are historical regression; no new fit, anatomical or native acceptance."}
    write(out/"report.json",report);print(json.dumps({"subject":name,"selected":selected,"summary":summary[selected],"cells":len(cells)},sort_keys=True),flush=True)
def main():
    a=argparse.ArgumentParser();a.add_argument("--group",choices=list(PINS),required=True);a.add_argument("--reference",type=Path,required=True);a.add_argument("--candidates",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args()
    assert v.p.blob(Path(v.__file__).read_bytes())=="2b59054a5798f28e5300707cd0d086f012b8819d"
    a.out.mkdir(parents=True,exist_ok=False);start=time.monotonic();ctrl=controls();p,q,names=PINS[a.group]
    with archive(a.reference,p,HEADS[0]) as ref,archive(a.candidates,q,HEADS[1]) as candidates:
        for name in names:case(ref,candidates,name,a.out/name)
    write(a.out/"receipt.json",{"group":a.group,"archive_ids":[p[0],q[0]],"archive_sha256":[p[2],q[2]],"controls":ctrl,"subjects":list(names),"seconds":time.monotonic()-start,"source_sha256":sha(Path(__file__).read_bytes())})
if __name__=="__main__":main()
