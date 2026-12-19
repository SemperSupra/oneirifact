#!/usr/bin/env python3
"""Original synthetic local facial surface binding controls, not physical skin."""
import hashlib
import itertools
import json
import math

VERTICES=[(0.,0.,0.),(.03,0.,0.),(0.,.03,0.)]
WEIGHTS=(.2,.3,.5)
HOST="synthetic:cheek.L:triangle:0"
SHA=hashlib.sha256(json.dumps(VERTICES,sort_keys=True,separators=(',',':')).encode()).hexdigest()
EPS=1e-12

def anchor(verts,weights):
 return tuple(sum(verts[i][k]*weights[i] for i in range(3)) for k in range(3))

def deform(p,compression,shear,opening):
 x,y,z=p
 return (x+shear*y,compression*y+opening,z)

def area2(verts):
 a,b,c=verts
 return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def admit(verts,weights,host,sha):
 if host!=HOST or sha!=SHA: raise ValueError("host/source")
 if len(verts)!=3 or any(len(v)!=3 for v in verts): raise ValueError("triangle")
 if len(weights)!=3 or any(not math.isfinite(w) or w<0 or w>1 for w in weights):
  raise ValueError("weights")
 if abs(sum(weights)-1)>EPS: raise ValueError("weight sum")
 if any(not math.isfinite(x) for v in verts for x in v): raise ValueError("vertices")
 if area2(verts)<=0: raise ValueError("winding/degenerate")
 return anchor(verts,weights)

rows=[]
rest=anchor(VERTICES,WEIGHTS)
for high_compression,high_shear,high_open in itertools.product((False,True),repeat=3):
 c=1.2 if high_compression else .8
 s=.2 if high_shear else 0.
 o=.005 if high_open else 0.
 v=[deform(p,c,s,o) for p in VERTICES]
 bound=admit(v,WEIGHTS,HOST,SHA)
 independent=deform(rest,c,s,o)
 err=max(abs(a-b) for a,b in zip(bound,independent))
 rigid=tuple(rest[i]+v[0][i]-VERTICES[0][i] for i in range(3))
 rigiderr=math.sqrt(sum((a-b)**2 for a,b in zip(rigid,independent)))
 assert err<=EPS and area2(v)>0
 rows.append({"compression":c,"shear":s,"opening_m":o,
              "surface_anchor_error_m":round(err,15),
              "rigid_proxy_error_m":round(rigiderr,15),
              "oriented_area_ratio":round(area2(v)/area2(VERTICES),15)})

good=[deform(v,1.,0.,0.) for v in VERTICES]
negative={}
for label,args in (
 ("inversion",([deform(v,-.1,0.,0.) for v in VERTICES],WEIGHTS,HOST,SHA)),
 ("collapse",([deform(v,0.,0.,0.) for v in VERTICES],WEIGHTS,HOST,SHA)),
 ("invalid_weights",(good,(1.1,-.1,0.),HOST,SHA)),
 ("wrong_host",(good,WEIGHTS,"synthetic:cheek.R:triangle:0",SHA)),
 ("stale_source",(good,WEIGHTS,HOST,"0"*64)),
 ("reverse_winding",([good[0],good[2],good[1]],WEIGHTS,HOST,SHA))
):
 try: admit(*args); raise AssertionError("false pass: "+label)
 except ValueError: negative[label]="REJECT"

assert len(rows)==8 and len(negative)==6
assert max(r["surface_anchor_error_m"] for r in rows)<=EPS
assert max(r["rigid_proxy_error_m"] for r in rows)>0
print(json.dumps({
 "schema":"oneirifact.rdte.craniofacial-surface-binding/v1",
 "source":"ORIGINAL_SYNTHETIC","scope":"LOCAL_AFFINE_BINDING_ONLY",
 "factorial":rows,"negative_controls":negative,
 "max_anchor_error_m":max(r["surface_anchor_error_m"] for r in rows),
 "max_rigid_proxy_error_m":max(r["rigid_proxy_error_m"] for r in rows),
 "volumetric_contact_anatomical_fit":"NOT_TESTED"
},sort_keys=True,separators=(',',':'),allow_nan=False))
