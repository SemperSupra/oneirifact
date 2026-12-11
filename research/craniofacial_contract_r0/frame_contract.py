#!/usr/bin/env python3
"""Original synthetic craniofacial source-frame identity falsifiers, no donor content."""
import copy
import hashlib
import itertools
import json
import math

POINTS=[
 {"id":"synthetic:condyle.L","side":"L","xyz":[-.05,-.02,0.]},
 {"id":"synthetic:condyle.R","side":"R","xyz":[.05,-.02,0.]},
 {"id":"synthetic:incisor","side":"M","xyz":[0.,.06,-.01]},
 {"id":"synthetic:menton","side":"M","xyz":[0.,-.03,-.06]}
]
ROT=[[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]]
TR=[.25,-.1,.4]
TOL=1e-10

def sha(items):
 return hashlib.sha256(json.dumps(items,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def det(r):
 return (r[0][0]*(r[1][1]*r[2][2]-r[1][2]*r[2][1])
         -r[0][1]*(r[1][0]*r[2][2]-r[1][2]*r[2][0])
         +r[0][2]*(r[1][0]*r[2][1]-r[1][1]*r[2][0]))

def mapped(r,xyz,unit):
 return [sum(r[i][j]*xyz[j]*unit for j in range(3))+TR[i] for i in range(3)]

BASE={"source_sha256":sha(POINTS),"unit_scale_m":1.0,"rotation":ROT,"landmarks":POINTS}
EXPECTED={p["id"]:mapped(ROT,p["xyz"],1.) for p in POINTS}

def validate(doc):
 if set(doc)!={"source_sha256","unit_scale_m","rotation","landmarks"}:
  raise ValueError("schema")
 if doc["source_sha256"]!=BASE["source_sha256"] or sha(doc["landmarks"])!=BASE["source_sha256"]:
  raise ValueError("source identity")
 unit=doc["unit_scale_m"]
 if type(unit) not in (int,float) or not math.isfinite(unit) or unit<=0:
  raise ValueError("unit")
 r=doc["rotation"]
 if len(r)!=3 or any(len(row)!=3 for row in r):
  raise ValueError("shape")
 if any(type(x) not in (int,float) or not math.isfinite(x) for row in r for x in row):
  raise ValueError("finite frame")
 for i,j in itertools.product(range(3),repeat=2):
  value=sum(r[k][i]*r[k][j] for k in range(3))
  if abs(value-(1 if i==j else 0))>TOL:
   raise ValueError("nonrigid")
 if abs(det(r)-1)>TOL:
  raise ValueError("reflection")
 parts=doc["landmarks"]
 if len(parts)!=len(EXPECTED) or len({p["id"] for p in parts})!=len(parts):
  raise ValueError("identity count")
 errors=[]
 for p in parts:
  if p["id"] not in EXPECTED or len(p["xyz"])!=3 or p["side"] not in ("L","R","M"):
   raise ValueError("landmark")
  errors.extend(abs(a-b) for a,b in zip(mapped(r,p["xyz"],unit),EXPECTED[p["id"]]))
 if max(errors)>TOL:
  raise ValueError("independent landmark witness")
 return max(errors)

rows=[]
for reflect,unit_alias,swap in itertools.product((False,True),repeat=3):
 doc=copy.deepcopy(BASE)
 if reflect: doc["rotation"][0]=[-v for v in doc["rotation"][0]]
 if unit_alias: doc["unit_scale_m"]=.01
 if swap:
  doc["landmarks"][0]["id"],doc["landmarks"][1]["id"]=doc["landmarks"][1]["id"],doc["landmarks"][0]["id"]
  doc["landmarks"][0]["side"],doc["landmarks"][1]["side"]=doc["landmarks"][1]["side"],doc["landmarks"][0]["side"]
  doc["source_sha256"]=sha(doc["landmarks"])
 try: validate(doc); actual="PASS"
 except ValueError: actual="REJECT"
 assert (actual=="REJECT")==bool(reflect or unit_alias or swap)
 rows.append({"reflect":reflect,"unit_alias":unit_alias,"swap":swap,"decision":actual})

negatives={}
for name,modify in (
 ("stale_hash",lambda d:d.update(source_sha256="0"*64)),
 ("duplicate_id",lambda d:d["landmarks"][1].update(id=d["landmarks"][0]["id"])),
 ("nonrigid",lambda d:d["rotation"][0].__setitem__(1,-1.1))
):
 doc=copy.deepcopy(BASE); modify(doc)
 try: validate(doc); raise AssertionError("false pass: "+name)
 except ValueError: negatives[name]="REJECT"

mirror=copy.deepcopy(BASE)
mirror["rotation"][0]=[-x for x in mirror["rotation"][0]]
shadow={p["id"]:mapped(mirror["rotation"],p["xyz"],1.) for p in POINTS}
rms=math.sqrt(sum((a-b)**2 for p in POINTS for a,b in
 zip(mapped(mirror["rotation"],p["xyz"],1.),shadow[p["id"]]))/(3*len(POINTS)))
assert rms==0 and det(mirror["rotation"])==-1
assert len(rows)==8 and sum(x["decision"]=="PASS" for x in rows)==1 and len(negatives)==3
print(json.dumps({
 "schema":"oneirifact.rdte.craniofacial-frame/v1",
 "source":"ORIGINAL_SYNTHETIC","scope":"FIXED_FRAME_NUMERIC_AND_PROVENANCE_ONLY",
 "factorial":rows,"negative_controls":negatives,
 "mirrored_target_rms_m":rms,"mirrored_transform_determinant":det(mirror["rotation"]),
 "source_sha256":BASE["source_sha256"],"real_anatomy":"NOT_TESTED"
},sort_keys=True,separators=(',',':'),allow_nan=False))
