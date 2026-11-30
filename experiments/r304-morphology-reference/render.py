"""Actual source triangle images of lifespan, morphology and selected adult-reference organs."""
import json,sys,pathlib,hashlib
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from scipy.spatial.transform import Rotation
out=pathlib.Path(sys.argv[1]);report=json.loads((out/"receipt.json").read_bytes());rows=report["records"]
faces=np.fromfile(out/"faces.u32",dtype="<u4").reshape(-1,3)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def get(id,suffix):return np.fromfile(out/(id+suffix+".f32"),dtype="<f4").reshape(-1,3)
W,H=240,355
font=ImageFont.truetype("DejaVuSans.ttf",15);small=ImageFont.truetype("DejaVuSans.ttf",12)
def panel(p,tri,label,description,colors=None,extent=None):
    R=Rotation.from_euler("y",20,degrees=True).as_matrix();q=p@R.T
    lo=q.min(0);hi=q.max(0);center=(lo+hi)/2
    scale=min(205/max(hi[0]-lo[0],.1),265/max(hi[1]-lo[1],.1)) if extent is None else min(205/max(extent[0],.1),265/max(extent[1],.1))
    xy=np.stack([W/2+(q[:,0]-center[0])*scale,177-(q[:,1]-center[1])*scale],1)
    t=q[tri];normal=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);normal/=np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-12)
    light=np.clip(.6+.4*(normal@np.array([-.28,.48,.82])),.3,1)
    if colors is None:cols=np.tile([168,189,200],(len(tri),1))
    else:cols=np.array([[168,189,200],[221,93,105],[101,159,216],[218,172,99],[174,154,200]])[colors]
    cols=(cols*light[:,None]).astype(int)
    im=Image.new("RGB",(W,H),"#172630");d=ImageDraw.Draw(im)
    for i in np.argsort(t[:,:,2].mean(1)):d.polygon([tuple(x) for x in xy[tri[i]]],fill=tuple(cols[i]))
    d.rectangle((0,0,W,39),fill="#172630");d.text((8,5),label,font=font,fill="white")
    d.rectangle((0,H-40,W,H),fill="#172630");d.text((8,H-32),description,font=small,fill="#d9e7ee")
    return im
# Shared scale, not each model scaled to same height: show actual relative stature.
stage=[r for r in rows if r["id"] in ("toddlerhood","early_childhood","middle_childhood","adolescence","early_adulthood","middle_adulthood","late_adulthood")]
assert len(stage)==7
im=Image.new("RGB",(W*7,H*2),"#172630")
for i,r in enumerate(stage):
    p=get(r["id"],"-neutral");q=get(r["id"],"-squat");assert p.shape==q.shape==(13380,3)
    for k,a in enumerate((p,q)):
        im.paste(panel(a,faces,f"{r['age_years']} yr | "+("rest" if k==0 else "squat"),f"{r['neutral_height_m']:.3f}m source stature",extent=(1.9,2.2)),(i*W,k*H))
im.save(out/"lifespan-review.png")
variants=[r for r in rows if r["id"] in ("early_adulthood","mass-low","mass-high","height-high","torso-wide")]
im=Image.new("RGB",(W*len(variants),H*2),"#172630")
for i,r in enumerate(variants):
    for k,s in enumerate(("-neutral","-squat")):
        p=get(r["id"],s);im.paste(panel(p,faces,r["id"],f"mass morph {r['shape']['mass_morph']:.2f}",extent=(1.9,2.2)),(i*W,k*H))
im.save(out/"parameter-review.png")
org=[r for r in rows if r["internal_status"]=="ADULT_REFERENCE_PROXY_ONLY"]
im=Image.new("RGB",(W*len(org),H*2),"#172630")
for i,r in enumerate(org):
    p=get(r["id"],"-squat");q=get(r["id"],"-organ-pos")
    tri=np.fromfile(out/(r["id"]+"-organ-tri.u32"),dtype="<u4").reshape(-1,3);c=np.fromfile(out/(r["id"]+"-organ-system.u8"),dtype="u1")
    assert len(tri)==len(c) and tri.max()<len(q)
    im.paste(panel(p,faces,r["id"],"Actual posed exterior",extent=(1.9,2.2)),(i*W,0))
    im.paste(panel(q,tri,r["id"],f"{r['structure_count']} adult proxy structures",c,extent=(1.2,1.3)),(i*W,H))
im.save(out/"adult-reference-organ-review.png")
report["visuals"]={p.name:sha(p) for p in (out/"lifespan-review.png",out/"parameter-review.png",out/"adult-reference-organ-review.png")}
(out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
# Keep source-pinned GLBs, reports and actual renders. Remove disposable intermediate organ arrays; no raw external subject media.
for p in out.glob("*-organ-*"):
    if p.suffix in (".f32",".u32",".u8"):p.unlink()
