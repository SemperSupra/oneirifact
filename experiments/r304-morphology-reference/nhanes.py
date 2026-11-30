"""NCHS statistical reporting only. No subject rows/IDs retained in outputs."""
import argparse,hashlib,json,pathlib,subprocess
import numpy as np,pandas as pd
from PIL import Image,ImageDraw,ImageFont
p=argparse.ArgumentParser();p.add_argument("work",type=pathlib.Path);p.add_argument("out",type=pathlib.Path);p.add_argument("head");a=p.parse_args()
a.work.mkdir(parents=True,exist_ok=True);a.out.mkdir(parents=True,exist_ok=False)
base="https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/"
sources={}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name in ["BMX_J","DEMO_J"]:
    url=base+name+".xpt";paths=[a.work/(name+s+".xpt") for s in ("-a","-b")]
    for path in paths:
        subprocess.run(["curl","--fail","--silent","--show-error","--location","--retry","2","--proto","=https","--proto-redir","=https","--tlsv1.2","--connect-timeout","15","--max-time","120","--max-filesize","10000000","-o",str(path),url],check=True)
        assert path.stat().st_size>100000 and path.read_bytes().startswith(b"HEADER RECORD")
    assert sha(paths[0])==sha(paths[1])
    sources[name]={"url":url,"sha256":sha(paths[0]),"bytes":paths[0].stat().st_size,"pin_scope":"two acquisitions agree; not a pre-published digest"}
bmx=pd.read_sas(a.work/"BMX_J-a.xpt",format="xport");demo=pd.read_sas(a.work/"DEMO_J-a.xpt",format="xport")
keys=["BMXHT","BMXWT","BMXARML","BMXLEG","BMXWAIST","BMXHIP","BMXARMC"]
assert {"SEQN",*keys}<=set(bmx) and {"SEQN","RIDAGEYR","RIAGENDR","WTMEC2YR"}<=set(demo)
# Link only official survey components by their designated public-use key for statistical analysis.
m=bmx[["SEQN",*keys]].merge(demo[["SEQN","RIDAGEYR","RIAGENDR","WTMEC2YR"]],on="SEQN",how="inner",validate="one_to_one").drop(columns="SEQN")
m=m[m.WTMEC2YR>0]
bins=[(2,3,"2"),(3,6,"3–5"),(6,10,"6–9"),(10,20,"10–19"),(20,40,"20–39"),(40,65,"40–64"),(65,80,"65–79"),(80,81,"80+")]
def qtile(v,w,q):
    ix=np.argsort(v,kind="stable");v=v[ix];w=w[ix];cdf=np.cumsum(w)/sum(w)
    return float(v[min(np.searchsorted(cdf,q,side="left"),len(v)-1)])
assert qtile(np.array([1.,2.,3.]),np.array([1.,6.,1.]),.5)==2.
records=[]
for code,sex in ((1,"male"),(2,"female")):
    for lo,hi,label in bins:
        x=m[(m.RIAGENDR==code)&(m.RIDAGEYR>=lo)&(m.RIDAGEYR<hi)]
        measures={}
        for name in keys:
            valid=x[x[name].notna()&(x[name]>0)]
            if len(valid)<30:measures[name]={"n":len(valid),"status":"SUPPRESSED_SMALL_CELL"};continue
            v=valid[name].to_numpy(float);w=valid.WTMEC2YR.to_numpy(float)
            assert np.isfinite(v).all() and np.isfinite(w).all() and (w>0).all()
            q=[qtile(v,w,k) for k in (.05,.5,.95)]
            assert q[0]<=q[1]<=q[2]
            measures[name]={"n":len(v),"p05":q[0],"p50":q[1],"p95":q[2],"unit":"kg" if name=="BMXWT" else "cm"}
        records.append({"sex":sex,"age_bin":label,"age_min":lo,"age_max_exclusive":hi,"measures":measures})
assert len(records)==16
# Aggregate reference tables only; not embedded into product defaults or training data.
receipt={"schema":"oneirifact.nhanes.aggregate-morphology-diagnostic/v1","source_commit":a.head,"source":sources,"cycle":"2017–2018","terms":"https://www.cdc.gov/nchs/policy/data-user-agreement.html","purpose":"statistical reporting only","joined_exam_weight_positive_records":len(m),"statistics":"MEC-weighted empirical quantiles, descriptive only; no complex-survey variance or confidence intervals","age_scope":"screening age integer; 80 topcoded; under age 2 standing height unavailable; no individual ages 80–90 inferred","records":records,"limitations":["Aggregate public-use data only. No identity attempt, external linkage, individual records, or product-fit embedding.","Cohort-specific US survey, not universal developmental/clinical bounds.","Body measurements have different landmarks from joint-center proxies."]}
(a.out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
W,H=1300,600;im=Image.new("RGB",(W,H),"#172630");d=ImageDraw.Draw(im);font=ImageFont.truetype("DejaVuSans.ttf",20);small=ImageFont.truetype("DejaVuSans.ttf",14)
d.text((30,18),"NHANES 2017–18: observed weighted stature ranges by age and sex",font=font,fill="white")
for j,sex in enumerate(("male","female")):
    xoff=j*650;d.text((xoff+30,57),sex.title(),font=font,fill="white")
    for i,r in enumerate(x for x in records if x["sex"]==sex):
        v=r["measures"]["BMXHT"];y=110+i*51;d.text((xoff+30,y-9),r["age_bin"],font=small,fill="#d9e7ee")
        if "p50" not in v:continue
        pos=lambda x:xoff+115+(x-75)/135*470
        d.line((pos(v["p05"]),y,pos(v["p95"]),y),fill="#709bae",width=7);d.ellipse((pos(v["p50"])-5,y-5,pos(v["p50"])+5,y+5),fill="#efc775")
        d.text((xoff+115,y+8),f"{v['p05']:.0f}–{v['p95']:.0f} cm; median {v['p50']:.0f}; n={v['n']}",font=small,fill="#d9e7ee")
d.text((30,548),"Weighted descriptive P5–P95; age 80+ top-coded. Not clinical limits or individual growth trajectories.",font=small,fill="#d9e7ee")
im.save(a.out/"aggregate-stature.png")
receipt["chart_sha256"]=sha(a.out/"aggregate-stature.png");(a.out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
print("R304_NHANES_AGGREGATE",len(m),len(records),flush=True)
