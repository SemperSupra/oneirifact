#!/usr/bin/env python3
"""Frozen historical objective ablation; not a prospective confirmation."""
import argparse,hashlib,io,json,sys,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
PINS={"museum":(1949679,"e000df9825c12c3480b8ee443956b4c98487cddf98dabf5f4353bb5ef05b7fda",("mammoth","triceratops")),"character":(1821264,"20e152bfecf7da3515d703077424ba5c51cbd985b9add3505834374c7591f5ae",("r245-male185flat","r245-female155flat"))}
HEAD="5fa35a9d57ceab90bef15db9afb55059c086c5d3"
# Weights are fixed engineering hypotheses, not optimized on historical final views.
WEIGHTS={"silhouette_only":(1.,1.,0.),"balanced_depth":(1.,1.,4.),"excess_guard":(1.,2.,4.),"missing_guard":(2.,1.,4.),"depth_heavy":(1.,1.,20.)}
CAPS=(2048,4096)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def metrics(ref,pred):
    a,b=ref["mask"],pred["mask"];both=a&b
    fg=int(a.sum());assert fg>0
    miss=int((a&~b).sum());excess=int((b&~a).sum())
    depth=float(np.abs(ref["depth"][both]-pred["depth"][both]).sum())
    overlap=int(both.sum())
    return {"foreground":fg,"missing":miss,"excess":excess,"overlap":overlap,"depth_sum":depth,"iou":overlap/(fg+excess),"depth_mae":depth/overlap if overlap else None}
def score(rows,weights):
    n=sum(r["foreground"] for r in rows)
    return sum(weights[0]*r["missing"]+weights[1]*r["excess"]+weights[2]*r["depth_sum"] for r in rows)/n
def controls():
    a={"mask":np.array([[True,True],[False,False]]),"depth":np.array([[2.,2.],[0.,0.]])}
    same=metrics(a,a);assert score([same],(1,1,1))==0
    b={"mask":np.array([[True,False],[True,False]]),"depth":np.array([[2.5,0.],[1.,0.]])}
    r=metrics(a,b);assert r["missing"]==r["excess"]==r["overlap"]==1 and r["iou"]==1/3 and r["depth_sum"]==.5
    assert score([r],(1,2,4))==2.5
def main():
    p=argparse.ArgumentParser();p.add_argument("--group",choices=PINS,required=True);p.add_argument("--archive",type=Path,required=True);p.add_argument("--donor",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False);controls()
    sys.path.insert(0,str(a.donor.resolve()/"experiments/reconstruction-independent-ray-v1"))
    import verify as v
    v.independent_controls()
    b=a.archive.read_bytes();size,digest,subjects=PINS[a.group];assert len(b)==size and sha(b)==digest
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        names=z.namelist();assert len(names)==len(set(names)) and z.testzip() is None
        assert z.read("source-commit.txt").decode().strip()==HEAD
        all_reports={}
        for name in subjects:
            out=a.out/name;out.mkdir()
            fit=json.loads(z.read(name+"/fit-freeze.json"));val=json.loads(z.read(name+"/selection-freeze.json"));assert sha(z.read(name+"/fit-freeze.json"))==val["fit_freeze_sha256"]
            records=fit["records"];assert set(records)=={"initial",*[f"{arm}-{cap}" for arm in ("uniform","residual","mixed") for cap in CAPS]}
            meshes={}
            for tag,r in records.items():
                glb=z.read(f"{name}/{tag}-candidate.glb");rec=z.read(f"{name}/{tag}-recipe.json")
                assert sha(glb)==r["glb_sha256"] and sha(rec)==r["recipe_sha256"]
                meshes[tag]=v.parse_glb(glb)
            def block(kind,angles):
                obs=[v.read_ref(z,name,kind,i) for i in range(len(angles))]
                return {tag:[metrics(x,v.ray(*mesh,v.camera(*ang))) for x,ang in zip(obs,angles)] for tag,mesh in meshes.items()}
            observed={"fit":block("fit",fit["fit_cameras"]),"validation":block("validation",fit["validation_cameras"])}
            choices={}
            for cap in CAPS:
                eligible=[k for k in records if k=="initial" or int(k.rsplit("-",1)[1])<=cap]
                choices[str(cap)]={}
                for kind,rows in observed.items():
                    base={k:(records[k]["fit"]["objective"] if kind=="fit" else val["validation"][k]["objective"]) for k in eligible}
                    ranked={"original":min(eligible,key=lambda k:(base[k],records[k]["fit"]["objective"],records[k]["fields"],k))}
                    assert ranked["original"]==val["selected"][str(cap)]["fit_only" if kind=="fit" else "camera_block"]
                    for label,w in WEIGHTS.items():
                        ranked[label]=min(eligible,key=lambda k:(score(rows[k],w),records[k]["fields"],k))
                    choices[str(cap)][kind]=ranked
            freeze={"archive_sha256":digest,"candidate_identities":{k:r["glb_sha256"] for k,r in records.items()},"weights":WEIGHTS,"observed":observed,"choices":choices}
            write(out/"selection-freeze.json",freeze);freeze_hash=sha((out/"selection-freeze.json").read_bytes())
            # Historical held data is opened only after all choices have been serialized.
            held=block("held",fit["final_cameras"]);prior=json.loads(z.read(name+"/report.json"))
            final={}
            for tag,rows in held.items():
                iou=float(np.mean([x["iou"] for x in rows]));mae=float(np.mean([x["depth_mae"] for x in rows if x["depth_mae"] is not None]))
                assert abs(iou-prior["summary"][tag]["held_iou"])<1e-8 and abs(mae-prior["summary"][tag]["held_depth_mae"])<1e-6
                final[tag]={"iou":iou,"depth_mae":mae,"missing_per_fg":score(rows,(1,0,0)),"excess_per_fg":score(rows,(0,1,0))}
            selected={cap:{kind:{label:{"tag":tag,**final[tag]} for label,tag in rows.items()} for kind,rows in blocks.items()} for cap,blocks in choices.items()}
            # Visual QA maps: green match, red missing, orange excess, blue near/far depth discrepancy.
            tags=list(dict.fromkeys(["initial",*choices["4096"]["validation"].values()]))
            panel=Image.new("RGB",(v.N*len(tags),v.N*len(fit["final_cameras"])+24),"white");draw=ImageDraw.Draw(panel)
            for col,tag in enumerate(tags):
                draw.text((col*v.N+2,3),tag,fill="black")
                for i,ang in enumerate(fit["final_cameras"]):
                    r=v.read_ref(z,name,"held",i);pred=v.ray(*meshes[tag],v.camera(*ang));x,y=r["mask"],pred["mask"]
                    rgb=np.full((v.N,v.N,3),245,np.uint8);rgb[x&y]=(91,145,112);rgb[x&~y]=(211,62,54);rgb[y&~x]=(239,166,45);rgb[x&y&(np.abs(r["depth"]-pred["depth"])>.025)]=(82,105,181)
                    panel.paste(Image.fromarray(rgb),(col*v.N,24+i*v.N))
            panel.save(out/"residual-review.png")
            all_reports[name]={"freeze_sha256":freeze_hash,"selected":selected,"all_final":final,"held_rows":held}
        result={"scope":"Historical four-source replay; no new search, prospective data, anatomy, or native acceptance","archive_sha256":digest,"controls":"PASS","reports":all_reports}
        write(a.out/"report.json",result);print(json.dumps({n:r["selected"]["4096"] for n,r in all_reports.items()},sort_keys=True),flush=True)
if __name__=="__main__":main()
