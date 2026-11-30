"""R300: conservative post-fit repair of compact antipodal sphere fragments.
No change to R291 fitting, library, validation blocks, source or native admission.
"""
import argparse,copy,hashlib,importlib.util,json,math,pathlib,random,statistics,sys
from PIL import Image,ImageDraw,ImageFont

PIN="ff839e5fc7aa78d56331091e2068caedd7683063"
CASES=("scale","scale-new","transfer","clutter","ambiguity","tilt","occlusion","single-pole")
def write(p,obj):p.write_text(json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+"\n")
def distance(a,b):return math.dist(a,b)
def centroid(pts):return [sum(p[i] for p in pts)/len(pts) for i in range(3)]
def repair(points,base,refine,old):
    result=copy.deepcopy(base);unknown=set(base["unknown_ids"])
    # Whole residual connected components only; original sample identity preserved.
    ids={id(points[i]):i for i in unknown}
    groups=[sorted(ids[id(p)] for p in g) for g in old.segment([points[i] for i in sorted(unknown)])] if unknown else []
    proposed={};records=[]
    for group in groups:
        if not 20<=len(group)<=32:continue
        xyz=[points[i] for i in group];center=centroid(xyz);spread=max(distance(x,center) for x in xyz)
        # A polar fragment here is a compact oversampled patch, not arbitrary missing geometry.
        if spread>.004:continue
        owners=[]
        for instance in result["instances"]:
            f=instance["geometry"]
            if max(refine.surface(x,f) for x in xyz)<=.003:owners.append(instance)
        if len(owners)!=1 or owners[0]["geometry"]["family"]!="sphere":continue
        c=owners[0];g=c["geometry"];r=g["radius"]
        support=[points[i] for i in c["fit_ids"]]
        if not .2<=r<=.6 or len(support)<100 or len(c["validation_ids"])<20:continue
        # Local observed sampling scale and bounded radius are independent constraints.
        near=[min(distance(x,y) for k,y in enumerate(support) if k!=j) for j,x in enumerate(support)]
        spacing=sorted(near)[math.floor(.90*(len(near)-1))]
        max_gap=max(min(distance(x,y) for y in support) for x in xyz)
        gap_limit=min(.35,.65*r,4.5*spacing)
        if max_gap>gap_limit:continue
        axis=[(center[k]-g["center"][k])/r for k in range(3)]
        length=math.sqrt(sum(x*x for x in axis))
        if not .99<=length<=1.01:continue
        axis=[x/length for x in axis]
        proposed.setdefault(c["id"],[]).append((group,axis,{"count":len(group),"gap_m":max_gap,"gap_limit_m":gap_limit,"spacing_p90_m":spacing,"radius_m":r,"spread_m":spread,"max_surface_m":max(refine.surface(x,g) for x in xyz)}))
    for c in result["instances"]:
        choices=proposed.get(c["id"],[])
        # Both poles must independently qualify; no isolated or competing fragment.
        if len(choices)!=2:continue
        (a,v,ra),(b,w,rb)=choices
        if abs(len(a)-len(b))>2 or sum(x*y for x,y in zip(v,w))>-.995:continue
        c["reclaimed_ids"].extend(a+b);unknown.difference_update(a+b)
        records.append({"instance":c["id"],"fragments":[ra,rb],"antipodal_dot":sum(x*y for x,y in zip(v,w)),"recovered_ids":sorted(a+b)})
    result["unknown_ids"]=sorted(unknown)
    # Recovered IDs are never fitting evidence, never validation evidence and never a shape refit.
    assert len(result["instances"])==len(base["instances"])
    for a,b in zip(result["instances"],base["instances"]):
        assert all(a[k]==b[k] for k in b if k!="reclaimed_ids")
        assert set(b["reclaimed_ids"])<=set(a["reclaimed_ids"])
    assert set(result["unknown_ids"])<=set(base["unknown_ids"])
    return result,records
def image(points,before,after,path,case):
    W,H=1200,600;im=Image.new("RGB",(W,H),"#14212d");draw=ImageDraw.Draw(im)
    f=ImageFont.truetype("DejaVuSans.ttf",20);s=ImageFont.truetype("DejaVuSans.ttf",14)
    xs=[p[0] for p in points];zs=[p[2] for p in points]
    lo,hi=min(xs),max(xs);zlo,zhi=min(zs),max(zs)
    scale=min(540/max(hi-lo,.1),460/max(zhi-zlo,.1))
    for j,data in enumerate((before,after)):
        off=600*j;unk=set(data["unknown_ids"]);recovered=set(i for c in data["instances"] for i in c["reclaimed_ids"])
        xy=lambda p:(off+300+(p[0]-(lo+hi)/2)*scale,310-(p[2]-(zlo+zhi)/2)*scale)
        draw.text((off+18,12),("R291 frozen baseline" if j==0 else "R300 paired-fragment repair")+" | "+case,font=f,fill="white")
        draw.text((off+18,40),f"{len(unk)} unresolved / {len(points)} observations",font=s,fill="#d2e2ed")
        for i,p in enumerate(points):
            x,y=xy(p);color="#ed6f83" if i in unk else "#46d9a0" if i in recovered else "#90bdd2"
            draw.ellipse((x-2,y-2,x+2,y+2),fill=color)
        for c in data["instances"]:
            g=c["geometry"];x,y=xy(g["center"]);r=g["radius"]*scale;h=g["height"]*scale/2
            if g["family"]=="sphere":draw.ellipse((x-r,y-r,x+r,y+r),outline="white",width=1)
            else:draw.rectangle((x-r,y-h,x+r,y+h),outline="white",width=1)
        draw.text((off+18,565),"Red unknown · green reclaimed · blue observed support",font=s,fill="#d2e2ed")
    im.save(path)
def main(case,donor,out,head):
    out.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(donor/"experiments/inverse-discovery"))
    import refine
    old=refine.old
    spec=importlib.util.spec_from_file_location("holdout",donor/"experiments/inverse-holdout/audit.py")
    audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)
    lib=refine.library_from(old.fixture("train")[0])
    if case in ("scale","ambiguity","tilt","occlusion"):points,truth=audit.fixture(case,old)
    elif case=="scale-new":
        _,truth=old.fixture("transfer")
        truth=[(k,[1.32*x for x in c],1.32*r,1.32*h) for k,c,r,h in truth]
        points=[p for i,(k,c,r,h) in enumerate(truth) for p in old.cloud(k,c,r,h,603+i)]
        random.Random(300).shuffle(points)
    elif case=="single-pole":
        points,truth=audit.fixture("scale",old)
        # Drop the lower dense polar component, retain upper isolated observations.
        points=[p for p in points if not(abs(p[0])<.005 and abs(p[1]-1.4)<.005 and p[2]<-.44)]
    else:points,truth=refine.fixture(case)
    original=old.digest(points)
    write(out/"observations.json",points);write(out/"library.json",lib)
    baseline=refine.discover(points,lib);audit.custody(baseline,len(points))
    write(out/"baseline.json",baseline)
    candidate,records=repair(points,baseline,refine,old);audit.custody(candidate,len(points))
    assert old.digest(points)==original and candidate["source_sha256"]==original
    write(out/"frozen.json",candidate)
    assert old.digest(json.loads((out/"frozen.json").read_text()))==old.digest(candidate)
    # Truth and case expectations are evaluated only after frozen readback.
    before,after=len(baseline["unknown_ids"]),len(candidate["unknown_ids"])
    if case=="scale":assert before==48 and after==0 and len(records)==1,(before,after,records)
    if case in ("transfer","clutter","ambiguity","tilt","occlusion","single-pole"):assert before==after and not records,(case,before,after)
    if case in ("ambiguity","tilt","occlusion"):assert not candidate["instances"]
    if case=="scale-new":assert after<=before
    if candidate["instances"]:
        obj,mesh=refine.mesh(candidate["instances"]);(out/"reconstructed-proxy.obj").write_text(obj)
    else:mesh=None
    (out/"comparison.svg").write_text(refine.preview(points,candidate))
    image(points,baseline,candidate,out/"before-after.png",case)
    report={"status":"PASS_BOUNDED_REPAIR","case":case,"source_commit":head,"pinned_donor":PIN,"source_sha256":original,"input_points":len(points),"instances":len(candidate["instances"]),"baseline_unknown":before,"candidate_unknown":after,"new_recovered":before-after,"records":records,"max_held_surface_m":max((c["chosen_validation"]["max_m"] for c in candidate["instances"]),default=None),"mesh":mesh,"unchanged_fit_and_validation":True,"native":"NOT_RUN","solid_admission":False,"limits":["Paired compact sphere-pole repair only","Dense adversarial fragments that imitate sampling are not identifiable from geometry alone","No real observations, arbitrary orientation, occlusion recovery or solid acceptance"]}
    write(out/"receipt.json",report);print(json.dumps(report,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("case",choices=CASES);p.add_argument("donor",type=pathlib.Path);p.add_argument("out",type=pathlib.Path);p.add_argument("head");a=p.parse_args();main(a.case,a.donor.resolve(),a.out,a.head)
