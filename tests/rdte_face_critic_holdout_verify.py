#!/usr/bin/env python3
"""Independent offline geometry readback. No source mutation or model calls."""
import array, hashlib, json, math, pathlib, sys
from collections import defaultdict
root=pathlib.Path(sys.argv[1])
designpath=pathlib.Path("tests/rdte_face_critic_holdout_design.json")
design=json.loads(designpath.read_text())
r=json.loads((root/"receipt.json").read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
assert r["design_sha256"]==sha(designpath.read_bytes())
assert r["source_fixture"] in design["design"]["fixtures"] and r["source_unchanged"] is True
assert sys.byteorder=="little"
def read(desc,code):
    p=root/desc["file"]
    assert p.parent==root and p.is_file()
    b=p.read_bytes()
    assert len(b)==desc["bytes"] and sha(b)==desc["sha256"]
    a=array.array(code);a.frombytes(b)
    if code=="d":assert all(math.isfinite(x) for x in a)
    return a
catpath=pathlib.Path("site/motion/data/motion-r253-v2/catalog.json")
catalog=json.loads(catpath.read_text())
rec=next(p for p in catalog["packages"] if p["id"]==r["source_fixture"])
asset=rec["assets"]["model"]
source=catpath.parent/asset["path"]
assert source.is_file() and source.stat().st_size==asset["bytes"]
assert sha(source.read_bytes())==asset["sha256"]==r["source_sha256"]
base=read(r["topology"]["base"],"d")
ix=read(r["topology"]["indices"],"I")
n=r["vertices"]
assert len(base)==3*n and len(ix)%3==0 and max(ix)<n
assert sha(array.array("f",base).tobytes())==r["neutral_pose_sha256"]
def pts(a,i):return a[3*i:3*i+3]
def vec(a,b):return tuple(x-y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def area(a,t):
    p,q,s=(pts(a,i) for i in t)
    return .5*math.hypot(*cross(vec(q,p),vec(s,p)))
y=base[1::3];lo,hi=min(y),max(y)
region={i for i,v in enumerate(y) if v>=hi-.175*(hi-lo)}
assert len(region)==r["head_crop_vertices"]
edges={};triangles=[]
for j in range(0,len(ix),3):
    t=tuple(ix[j:j+3])
    if not any(i in region for i in t):continue
    if all(i in region for i in t):triangles.append(t)
    for a,b in ((t[0],t[1]),(t[1],t[2]),(t[2],t[0])):
        a,b=sorted((a,b))
        if a not in region and b not in region:continue
        k=f"{a}:{b}"
        if k not in edges:
            v=math.dist(pts(base,a),pts(base,b))
            if v>1e-8:edges[k]=(a,b,v)
areas=[(i,t,a) for i,t in enumerate(triangles) if (a:=area(base,t))>1e-12]
assert len(edges)==r["screen_edges"] and len(areas)==r["screen_areas"]
seams=defaultdict(list)
for i in range(n):seams[tuple(pts(base,i))].append(i)
seams=[v for v in seams.values() if len(v)>1]
def flags(a):
    e=[];f=[];ambiguous=0
    for k,(i,j,l) in edges.items():
        v=math.dist(pts(a,i),pts(a,j))/l
        if v<.5 or v>1.5:e.append(k)
        if min(abs(v-.5),abs(v-1.5))<1e-10:ambiguous+=1
    for k,t,l in areas:
        v=area(a,t)/l
        if v<.25 or v>4:f.append(k)
        if min(abs(v-.25),abs(v-4))<1e-10:ambiguous+=1
    return {"edge":sorted(e),"area":sorted(f)},ambiguous
def measure(a,b):
    # Recompute the fixed original gate with an independent implementation.
    target=[math.dist(pts(a,i),pts(base,i)) for i in range(n)]
    actual=[math.dist(pts(b,i),pts(base,i)) for i in range(n)]
    delta=[math.dist(pts(b,i),pts(a,i)) for i in range(n)]
    offsets=[vec(pts(b,i),pts(a,i)) for i in range(n)]
    ts=math.fsum(x*x for x in target);bs=math.fsum(x*x for x in actual)
    es=math.fsum(x*x for x in delta)
    top=sorted(x for x in target if x>1e-6)
    if top:
        cut=top[math.floor((len(top)-1)*.95)]
        ratios=sorted(actual[i]/target[i] for i in range(n) if target[i]>1e-6 and target[i]>=cut)
        top_ratio=ratios[(len(ratios)-1)//2]
    else:top_ratio=1
    return dict(displacement_l2_retention=math.sqrt(bs/ts) if ts else 1,
        peak_displacement_retention=max(actual)/max(target) if max(target) else 1,
        relative_target_error=math.sqrt(es/ts) if ts else 0,
        top5pct_median_amplitude_ratio=top_ratio,peak_correction_m=max(delta),
        max_outside_crop_correction_m=max((delta[i] for i in range(n) if i not in region),default=0),
        max_exact_rest_seam_delta_m=max((math.dist(offsets[g[0]],offsets[i]) for g in seams for i in g[1:]),default=0)),offsets
def gate(v):
    return (.90<=v["displacement_l2_retention"]<=1.10 and .85<=v["peak_displacement_retention"]<=1.15
      and .85<=v["top5pct_median_amplitude_ratio"]<=1.15 and v["relative_target_error"]<=.20
      and v["max_outside_crop_correction_m"]<=1e-12 and v["max_exact_rest_seam_delta_m"]<=1e-10)
totals=dict(frames=0,candidate_frames=0,keep_frames=0,hold_frames=0,step_exceedances=0,
            threshold_ambiguities=0,accepted_steps=0,original_edges=0,selected_edges=0,
            original_areas=0,selected_areas=0,repeat_checks=0)
summary=[]
assert [x["expression"] for x in r["results"]]==design["design"]["expressions"]
for series in r["results"]:
    prev=None;seen={};rows=[]
    for i,f in enumerate(series["frames"]):
        assert f["frame"]==i and f["strength"]==design["design"]["strength_sequence"][i] and f["time_s"]==design["design"]["sample_time_s"][i]
        a=read(f["original"],"d");b=read(f["selected"],"d")
        assert len(a)==len(b)==3*n
        assert sha(array.array("f",a).tobytes())==f["source_pose_sha256"]
        fa,aa=flags(a);fb,ab=flags(b)
        assert fa==f["original_flags"] and fb==f["selected_flags"],(series["expression"],i,"flag identity disagreement")
        assert set(fb["edge"])<=set(fa["edge"]) and set(fb["area"])<=set(fa["area"])
        v,offsets=measure(a,b)
        for k,x in v.items():assert math.isclose(x,f["selected_metrics"][k],rel_tol=1e-8,abs_tol=1e-10),(k,x,f["selected_metrics"][k])
        decision=f["decision"];assert decision in ("DIAGNOSTIC_CANDIDATE","KEEP_ORIGINAL","HOLD")
        if decision=="DIAGNOSTIC_CANDIDATE":
            assert gate(v) and len(fb["edge"])<len(fa["edge"]) and len(fb["area"])<=len(fa["area"])
            totals["candidate_frames"]+=1
        else:
            assert a==b
            assert (decision=="KEEP_ORIGINAL")== (not fa["edge"] and not fa["area"])
            totals["keep_frames" if decision=="KEEP_ORIGINAL" else "hold_frames"]+=1
        assert v["peak_correction_m"]<=design["design"]["cap_m"]+1e-10
        assert len(f["attempts"])<=48 and f["accepted_steps"]==sum(x["state"]=="ACCEPT_STEP" for x in f["attempts"])
        if f["strength"]==0:assert a==b==base and decision=="KEEP_ORIGINAL"
        h=(f["original"]["sha256"],f["selected"]["sha256"],decision)
        if f["strength"] in seen:assert seen[f["strength"]]==h;totals["repeat_checks"]+=1
        seen[f["strength"]]=h
        step=None if prev is None else max(math.dist(x,y) for x,y in zip(prev,offsets))
        if step is None:assert f["offset_step_m"] is None
        else:assert math.isclose(step,f["offset_step_m"],abs_tol=1e-10,rel_tol=1e-8)
        badstep=step is not None and step>design["design"]["thresholds"]["adjacent_offset_change_m"]
        totals["frames"]+=1;totals["step_exceedances"]+=badstep
        totals["threshold_ambiguities"]+=aa+ab;totals["accepted_steps"]+=f["accepted_steps"]
        for k in ("edge","area"):
            totals["original_"+k+"s"]+=len(fa[k]);totals["selected_"+k+"s"]+=len(fb[k])
        rows.append(dict(strength=f["strength"],time_s=f["time_s"],decision=decision,
            original_edges=len(fa["edge"]),selected_edges=len(fb["edge"]),original_areas=len(fa["area"]),selected_areas=len(fb["area"]),
            offset_step_m=step,step_exceeds=badstep,threshold_ambiguities=aa+ab))
        prev=offsets
    assert len(rows)==7
    held=any(x["decision"]=="HOLD" or x["step_exceeds"] or x["threshold_ambiguities"] for x in rows)
    summary.append({"expression":series["expression"],"frames":rows,
        "max_offset_step_m":max(x["offset_step_m"] or 0 for x in rows),
        "disposition":"HOLD" if held else "SAMPLED_SCREEN_NO_HOLD"})
assert totals["frames"]==14 and totals["repeat_checks"]==4
out={"fixture":r["source_fixture"],"source_sha256":r["source_sha256"],"totals":totals,"series":summary,
     "scope":"Independent same-source-family morphology and sampled amplitude transfer screen; no continuous contact or physiological approval"}
(root/"summary.json").write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
print("HOLDOUT_READBACK="+json.dumps(out,sort_keys=True,separators=(",",":")))
