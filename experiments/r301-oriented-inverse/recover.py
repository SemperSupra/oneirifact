"""Recover arbitrary-axis cylindrical side surfaces from original unlabeled synthetic samples.
Fit on spatial training blocks only; holdout rejects; cap and solid admission remain held.
"""
import argparse,hashlib,importlib.util,json,math,pathlib,random,sys
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from PIL import Image,ImageDraw,ImageFont
CASES=("tilt-original","oblique","short-wide","noise","two-separated","partial","sphere","torus","bridge")
POS={"tilt-original","oblique","short-wide","noise","two-separated"}
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def unit(v):
    n=np.linalg.norm(v);assert n>1e-12
    return v/n
def basis(a):
    s=np.eye(3)[np.argmin(np.abs(a))];u=unit(np.cross(a,s));v=np.cross(a,u)
    return u,v
def canonical(a):return a if a[np.argmax(np.abs(a))]>=0 else -a
def fixture(case,old,audit):
    if case=="tilt-original":
        p,t=audit.fixture("tilt",old)
        k,c,r,h=t[0];return p,[{"family":"cylinder","center":c,"radius":r,"height":h,"axis":[math.sin(math.radians(65)),0.,math.cos(math.radians(65))]}]
    if case in ("sphere","torus","bridge"):
        p,t=old.fixture("bridge" if case=="bridge" else "negative" if case=="torus" else "train")
        if case=="sphere":p=[v for v in p if v[0]<0]
        return p,[]
    specs={
        "oblique":[([.4,-.6,1.1],.31,1.18,[37,58,21])],
        "short-wide":[([-.7,.25,.3],.39,.72,[64,-38,47])],
        "noise":[([.3,.7,-.4],.34,1.15,[-44,51,17])],
        "two-separated":[([-1.9,.2,-.3],.29,1.1,[28,44,19]),([1.9,-.15,.5],.36,.88,[-47,-36,53])],
        "partial":[([0.,0.,0.],.32,1.1,[35,47,19])]
    }[case];pts=[];truth=[];rng=random.Random(301)
    for i,(center,r,h,angles) in enumerate(specs):
        R=Rotation.from_euler("xyz",angles,degrees=True)
        local=np.array(old.cloud("cylinder",[0.,0.,0.],r,h,3010+i))
        if case=="partial":local=local[local[:,0]>.01]
        p=R.apply(local)+np.array(center)
        if case=="noise":p+=np.array([[rng.uniform(-.002,.002) for _ in range(3)] for x in p])
        pts.extend([[round(float(x),7) for x in row] for row in p]);truth.append({"family":"cylinder","center":center,"radius":r,"height":h,"axis":canonical(R.apply([0.,0.,1.])).tolist()})
    rng.shuffle(pts);return pts,truth
def fit_axis(x,axis):
    # Five unknowns: two axis tangent parameters, two line anchor coordinates, radius.
    a=canonical(unit(axis));u,v=basis(a);mean=x.mean(0);local=x-mean
    xx,yy=local@u,local@v
    c=np.linalg.lstsq(np.column_stack([2*xx,2*yy,np.ones(len(x))]),xx*xx+yy*yy,rcond=None)[0]
    r=math.sqrt(max(float(c[2]+c[0]**2+c[1]**2),.001))
    x0=np.array([0.,0.,np.clip(c[0],-.9,.9),np.clip(c[1],-.9,.9),np.clip(r,.08,.8)])
    def unpack(z):
        direction=unit(a+z[0]*u+z[1]*v);anchor=mean+z[2]*u+z[3]*v
        return direction,anchor,z[4]
    def residual(z):
        d,p,r=unpack(z);delta=x-p
        return np.linalg.norm(np.cross(delta,d),axis=1)-r
    ans=least_squares(residual,x0,bounds=([-1.5,-1.5,-1.,-1.,.07],[1.5,1.5,1.,1.,.9]),max_nfev=140)
    if not ans.success:return None
    d,p,r=unpack(ans.x);d=canonical(d)
    zz=(x-p)@d;lo,hi=float(zz.min()),float(zz.max());h=hi-lo
    center=p+(hi+lo)/2*d
    f={"family":"cylinder","center":center.tolist(),"axis":d.tolist(),"radius":float(r),"height":h,"extent_policy":"observed_side_extent_only_caps_unknown"}
    errors=surface(x,f)
    # Choose only sufficiently sampled full circumference and axial side coverage.
    u,v=basis(d);delta=x-center;angles=np.sort(np.mod(np.arctan2(delta@v,delta@u),2*np.pi));gap=float(np.max(np.diff(np.r_[angles,angles[0]+2*np.pi])))
    abins=len(set(np.minimum(11,np.floor(angles/(2*np.pi)*12).astype(int))))
    z=(x-center)@d;zbins=len(set(np.clip(np.floor((z+h/2)/max(h,1e-12)*8).astype(int),0,7)))
    f["train"]={"mean_m":float(errors.mean()),"max_m":float(errors.max()),"max_angular_gap_deg":math.degrees(gap),"angular_bins":abins,"axial_bins":zbins}
    if not(.18<=r<=.62 and .3<=h<=1.8 and errors.mean()<=.003 and errors.max()<=.008 and gap<=math.radians(60) and abins>=11 and zbins>=7):
        return None
    return f
def surface(x,f):
    d=np.asarray(f["axis"]);p=np.asarray(f["center"]);z=x-p
    return np.abs(np.linalg.norm(np.cross(z,d),axis=1)-f["radius"])
def solve(points,old,refine):
    refine.validate(points);byid={id(x):i for i,x in enumerate(points)}
    if len(byid)!=len(points):raise ValueError("aliased observations")
    unknown=[];instances=[];reasons=[]
    for group in old.segment(points):
        ids=sorted(byid[id(x)] for x in group)
        train=[i for i in ids if not refine.block(points[i])];held=[i for i in ids if refine.block(points[i])]
        if len(train)<100 or len(held)<20:
            unknown+=ids;reasons.append({"points":len(ids),"reason":"INSUFFICIENT_SPATIAL_BLOCKS"});continue
        X=np.array([points[i] for i in train])
        _,vectors=np.linalg.eigh(np.cov(X.T))
        trials=[f for a in vectors.T if (f:=fit_axis(X,a)) is not None]
        if not trials:
            unknown+=ids;reasons.append({"points":len(ids),"reason":"NO_TRAIN_CYLINDER_WITH_FULL_SIDE_COVERAGE"});continue
        f=min(trials,key=lambda f:(f["train"]["mean_m"],f["train"]["max_m"]))
        # Training-only selection; no held coordinates enter axis/circle/extent fitting.
        H=np.array([points[i] for i in held]);err=surface(H,f)
        z=(H-np.asarray(f["center"]))@np.asarray(f["axis"])
        excess=max(0.,float(np.max(np.abs(z))-f["height"]/2))
        if err.mean()>.003 or err.max()>.008 or excess>.012:
            unknown+=ids;reasons.append({"points":len(ids),"reason":"HELD_SIDE_RESIDUAL_OR_EXTENT"});continue
        f["held"]={"mean_m":float(err.mean()),"max_m":float(err.max()),"axial_excess_m":excess}
        instances.append({"id":"cylinder-"+str(len(instances)),"geometry":f,"fit_ids":train,"validation_ids":held,"reclaimed_ids":[]})
    result={"schema":"oneirifact.oriented-side-inverse/v1","source_sha256":old.digest(points),"instances":instances,"unknown_ids":sorted(unknown),"reasons":reasons,"solid_admission":False,"native":"NOT_RUN"}
    own=result["unknown_ids"][:]
    for c in instances:own+=c["fit_ids"]+c["validation_ids"]
    assert sorted(own)==list(range(len(points)))
    return result
def mesh(instances,path):
    vertices=[];faces=[];groups=[]
    for c in instances:
        f=c["geometry"];d=np.asarray(f["axis"]);u,v=basis(d);p=np.asarray(f["center"]);n=48;off=len(vertices)
        for z in (-f["height"]/2,f["height"]/2):
            for i in range(n):
                t=2*np.pi*i/n;vertices.append((p+z*d+f["radius"]*(math.cos(t)*u+math.sin(t)*v)).tolist())
        before=len(faces)
        for i in range(n):
            a=off+i;b=off+(i+1)%n;faces.extend([(a,b,b+n),(a,b+n,a+n)])
        groups.append((c["id"],before,len(faces)))
    lines=["# Recovered cylindrical side surface. OPEN ends: no observed caps or solid admission."]
    lines+=["v %.9f %.9f %.9f"%tuple(p) for p in vertices]
    for name,i,j in groups:
        lines.append("o "+name);lines+=["f %d %d %d"%(a+1,b+1,c+1) for a,b,c in faces[i:j]]
    path.write_text("\n".join(lines)+"\n")
    # Independent parse verifies exact face indices, radial vertices, open-end edge inventory.
    V=[];F=[]
    for line in path.read_text().splitlines():
        if line.startswith("v "):V.append([float(x) for x in line.split()[1:]])
        if line.startswith("f "):F.append([int(x)-1 for x in line.split()[1:]])
    from collections import Counter
    e=Counter(tuple(sorted((a,b))) for face in F for a,b in zip(face,face[1:]+face[:1]))
    assert len(V)==len(vertices) and F==[list(f) for f in faces]
    assert all(n in (1,2) for n in e.values()) and sum(n==1 for n in e.values())==96*len(instances)
    for i,c in enumerate(instances):
        assert np.max(surface(np.array(V[96*i:96*(i+1)]),c["geometry"]))<1e-8
    return vertices,faces,{"vertices":len(V),"triangles":len(F),"boundary_edges":sum(n==1 for n in e.values()),"cap_triangles":0,"open_side_only":True}
def picture(points,legacy,new,verts,faces,out,case):
    p=np.asarray(points);W,H=1320,800;im=Image.new("RGB",(W,H),"#16232e");d=ImageDraw.Draw(im)
    font=ImageFont.truetype("DejaVuSans.ttf",21);small=ImageFont.truetype("DejaVuSans.ttf",14)
    allp=np.vstack([p,np.array(verts)]) if verts else p
    for row,(i,j) in enumerate(((0,2),(1,2))):
        x=allp[:,i];y=allp[:,j];cx=(x.min()+x.max())/2;cy=(y.min()+y.max())/2
        scale=min(610/max(np.ptp(x),.15),300/max(np.ptp(y),.15))
        for col,data in enumerate((legacy,new)):
            xx=col*660;yy=row*400
            pos=lambda z:(xx+330+(z[i]-cx)*scale,yy+210-(z[j]-cy)*scale)
            unknown=set(data["unknown_ids"])
            d.text((xx+15,yy+10),("Legacy inverse" if col==0 else "Arbitrary-axis inverse")+" | "+case,font=font,fill="white")
            d.text((xx+15,yy+39),f"{len(data['instances'])} candidates; {len(unknown)}/{len(points)} unknown | {'XZ' if i==0 else 'YZ'}",font=small,fill="#d7e5ed")
            for k,v in enumerate(p):
                a,b=pos(v);d.ellipse((a-1.6,b-1.6,a+1.6,b+1.6),fill="#ed7484" if k in unknown else "#95bfd3")
            if col==1:
                for k in range(len(verts)//96):
                    o=k*96
                    for a in range(48):
                        b=(a+1)%48
                        for z in (0,48):d.line([pos(verts[o+z+a]),pos(verts[o+z+b])],fill="#54d6ad",width=1)
                        if a%6==0:d.line([pos(verts[o+a]),pos(verts[o+48+a])],fill="#54d6ad",width=1)
            d.text((xx+15,yy+373),"Green open-side proxy; red unresolved; no inferred caps",font=small,fill="#d7e5ed")
    im.save(out)
def main(case,root,out,head):
    out.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(root/"experiments/inverse-discovery"));import refine
    old=refine.old;spec=importlib.util.spec_from_file_location("holdout",root/"experiments/inverse-holdout/audit.py");audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)
    points,truth=fixture(case,old,audit);source=old.digest(points);lib=refine.library_from(old.fixture("train")[0])
    write(out/"observations.json",points)
    legacy=refine.discover(points,lib);write(out/"legacy.json",legacy)
    result=solve(points,old,refine);audit.custody(result,len(points))
    frozen=out/"frozen.json";write(frozen,result);fhash=hashlib.sha256(frozen.read_bytes()).hexdigest()
    result=json.loads(frozen.read_bytes());assert hashlib.sha256(frozen.read_bytes()).hexdigest()==fhash and old.digest(points)==source
    write(out/"reference-after-freeze.json",truth)
    errors=[];matches=set()
    if case in POS:
        assert len(result["instances"])==len(truth) and not result["unknown_ids"],(case,result["reasons"],len(result["unknown_ids"]))
        for c in result["instances"]:
            f=c["geometry"];idx=min(range(len(truth)),key=lambda i:math.dist(truth[i]["center"],f["center"]));assert idx not in matches;matches.add(idx);t=truth[idx]
            axis=math.degrees(math.acos(np.clip(abs(np.dot(f["axis"],t["axis"])),0,1)))
            er={"axis_deg":axis,"center_m":math.dist(f["center"],t["center"]),"radius_m":abs(f["radius"]-t["radius"]),"extent_m":abs(f["height"]-t["height"])}
            assert axis<1.5 and er["center_m"]<.012 and er["radius_m"]<.008 and er["extent_m"]<.015,er
            errors.append(er)
    else:assert not result["instances"] and len(result["unknown_ids"])==len(points),(case,result)
    verts=[];faces=[];mr=None
    if result["instances"]:verts,faces,mr=mesh(result["instances"],out/"recovered-open-side.obj")
    picture(points,legacy,result,verts,faces,out/"comparison.png",case)
    report={"schema":"oneirifact.oriented-inverse-qualification/v1","status":"SYNTHETIC_SIDE_RECOVERY_PASS" if case in POS else "EXPECTED_ABSTENTION_PASS","source_commit":head,"case":case,"source_sha256":source,"input_points":len(points),"legacy_unknown":len(legacy["unknown_ids"]),"candidate_unknown":len(result["unknown_ids"]),"candidate_instances":len(result["instances"]),"held_points":sum(len(c["validation_ids"]) for c in result["instances"]),"max_held_surface_m":max((c["geometry"]["held"]["max_m"] for c in result["instances"]),default=None),"truth_errors":errors,"mesh":mr,"frozen_sha256":fhash,"scope":"Original synthetic unlabeled cylinder side recovery, no native/real/observed caps or solid acceptance."}
    write(out/"receipt.json",report);print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("case",choices=CASES);p.add_argument("root",type=pathlib.Path);p.add_argument("out",type=pathlib.Path);p.add_argument("head");a=p.parse_args();main(a.case,a.root.resolve(),a.out,a.head)
