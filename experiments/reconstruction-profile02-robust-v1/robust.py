#!/usr/bin/env python3
"""DOE-PROFILE02: robust observed cross-section refinement, matched source proposals."""
import argparse,hashlib,importlib.util,itertools,json,time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.optimize import least_squares
spec=importlib.util.spec_from_file_location("hier01",Path(__file__).resolve().parents[1]/"reconstruction-hier01-structural-v1/hier.py")
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
c=h.c;m=h.m;p=h.p;s=h.s;o=h.o
OBS=[(28,11),(89,-18),(151,27),(211,-22),(273,32),(333,-25)]
HELD=[(51,-37),(132,34),(238,-31),(351,40)]
FAMILIES=("curved_s","asymmetric_bulge","compound")
FACTORS={"family":FAMILIES,"missing":("none","shifted_stripe"),"field_cap":(96,192)}
SEEDS=(13763,68921);MAX_NFEV=18;POINT_CAP=1800
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def oracle(seed,family):
    rng=np.random.default_rng(seed+293*FAMILIES.index(family));Q=m.rot(rng);off=rng.uniform(-.025,.025,3)
    r=rng.uniform(.85,1.12,4);phase=rng.uniform(-.24,.24);t=np.linspace(-1,1,37)
    def profile(kind,origin,R,scale):
        if kind=="curved_s":
            x=.205*r[0]*np.sin(2.75*t+phase);z=.07*r[1]*np.sin(3.2*t);rx=.10*r[2]*(1+.30*np.cos(2.5*np.pi*t+phase));rz=.075*r[3]*(1+.21*t)
        else:
            x=.10*r[0]*np.sin(4*t+phase);z=.085*r[1]*(t*t-.4);rx=.13*r[2]*(.82+.31*np.sin(3.3*t+phase)+.12*t);rz=.09*r[3]*(1-.33*np.cos(2.3*np.pi*t+phase))
        st=np.column_stack((.44*t,x,z,rx,rz))*scale
        return {"kind":"loft","basis":R.tolist(),"origin":np.asarray(origin).tolist(),"stations":st.tolist()}
    if family!="compound":parts=[profile(family,off,Q,1.)]
    else:
        parts=[profile("curved_s",np.array([-.31,.02,0])@Q.T+off,Q,.59),profile("asymmetric_bulge",np.array([.30,.06,.02])@Q.T+off,Q@m.rot(rng),.58),s.primitive(np.array([0.,-.29,-.06])@Q.T+off,[.125,.105,.079],Q,4.)]
    vv=[];ff=[]
    for q in parts:
        if q["kind"]=="loft":v,f=c.loft_mesh(q,32,1)
        else:
            old=(p.LAT,p.LON);p.LAT,p.LON=24,32
            try:v,f=p.indexed_part(q)
            finally:p.LAT,p.LON=old
        assert p.valid(p.audit(v,f));vv.append(v);ff.append(f)
    return (*p.combine(vv,ff),{"parts":parts,"authored_structure":"source oracle only"})
def observations(v,f,missing):
    ans=[]
    for i,angle in enumerate(OBS):
        a=o.render(v,f,o.camera(*angle));known=np.ones_like(a["mask"],bool)
        if missing=="shifted_stripe":
            k=(48,94,67,108,42,87)[i]
            if i%2:known[k-14:k+14,:]=False
            else:known[:,k-14:k+14]=False
        a["known"]=known;a["mask"]&=known;a["depth"]=np.where(a["mask"],a["depth"],0)
        a["rgb"]=a["rgb"].copy();a["rgb"][~known]=[180,180,180];ans.append(a)
    return ans
def refine(part,points):
    """Bounded robust shell fit with fixed frame/station positions; no hidden sample labels."""
    st=np.asarray(part["stations"],float);R=np.asarray(part["basis"],float);origin=np.asarray(part["origin"],float)
    q=(points-origin)@R;ys=st[:,0];span=ys[-1]-ys[0]
    # Exclude endpoint caps from radial-shell residual, keep source fitting and observed-ray scoring separate.
    q=q[(q[:,1]>=ys[0]+.035*span)&(q[:,1]<=ys[-1]-.035*span)]
    if len(q)<80:return None,{"status":"insufficient_shell_points","points":len(q),"calls":0,"nfev":0}
    q=q[np.linspace(0,len(q)-1,min(len(q),POINT_CAP),dtype=int)];n=len(st)
    x0=np.column_stack((st[:,1:3],np.log(st[:,3:]))).ravel()
    lower=x0.copy().reshape(n,4);upper=lower.copy()
    lower[:,:2]-=.075;upper[:,:2]+=.075
    lower[:,2:]+=np.log(.60);upper[:,2:]+=np.log(1.55)
    lower=lower.ravel();upper=upper.ravel()
    ref=x0.reshape(n,4);calls=0
    # Radial error normalized by predicted ellipse, with modest prior and curvature regularization.
    def fun(z):
        nonlocal calls
        calls+=1;a=z.reshape(n,4);cx=np.interp(q[:,1],ys,a[:,0]);cz=np.interp(q[:,1],ys,a[:,1])
        rx=np.exp(np.interp(q[:,1],ys,a[:,2]));rz=np.exp(np.interp(q[:,1],ys,a[:,3]))
        radial=np.sqrt(((q[:,0]-cx)/rx)**2+((q[:,2]-cz)/rz)**2+1e-15)-1
        prior=(a-ref)*np.array([4.,4.,.20,.20])
        curvature=np.diff(a-ref,n=2,axis=0)*np.array([6.,6.,.25,.25]) if n>2 else np.empty((0,4))
        return np.concatenate((radial,prior.ravel(),curvature.ravel()))
    try:
        start=float(np.mean(fun(x0)**2));r=least_squares(fun,x0,bounds=(lower,upper),loss="soft_l1",f_scale=.08,max_nfev=MAX_NFEV,ftol=1e-5,xtol=1e-5,gtol=1e-5)
        end=float(np.mean(fun(r.x)**2));a=r.x.reshape(n,4)
        new=json.loads(json.dumps(part));new["stations"]=np.column_stack((ys,a[:,:2],np.exp(a[:,2:]))).tolist()
        v,f=c.mesh(new);assert p.valid(p.audit(v,f))
        return new,{"status":"produced","points":len(q),"calls":calls,"nfev":int(r.nfev),"termination":int(r.status),"shell_mse_before":start,"shell_mse_after":end}
    except (ValueError,AssertionError,np.linalg.LinAlgError) as e:
        return None,{"status":"fit_rejected","reason":type(e).__name__,"points":len(q),"calls":calls,"nfev":0}
def run_pair(out,seed,family,missing):
    out.mkdir();start=time.monotonic();v,f,truth=oracle(seed,family);ref=p.glb(v,f);obs=observations(v,f,missing)
    for i,a in enumerate(obs):
        o.save_obs(out,"observed-"+str(i),a);Image.fromarray(a["known"].astype(np.uint8)*255).save(out/f"observed-{i}-known.png")
    records,products,counts,profile_work=h.search(obs,seed);baseline=set(records)
    known=np.concatenate([a["known"].ravel() for a in obs]);t=s.targets(obs)[known];fg=int(np.isfinite(t).sum())
    fits={};extra={"fit_calls":0,"function_evaluations":0,"part_camera_rasters":0,"loss_evaluations":0}
    if fg>=80:
        pts=np.concatenate([o.lift(x) for x in obs]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),12000),dtype=int)]
        try:groups,_=m.clusters(obs)
        except (ValueError,AssertionError):groups=[]
        for tag in sorted(baseline):
            if not tag.startswith("profile-") or records[tag]["fields"]>192:continue
            rec=products[tag][0];parts=[x["primitive"] for x in rec["geometry_nodes"]]
            groups_for_fit=[pts] if tag.startswith("profile-global-") else groups
            if len(groups_for_fit)!=len(parts):raise AssertionError("profile partition drift")
            new=[];rr=[]
            for part,q in zip(parts,groups_for_fit):
                z,stats=refine(part,q);rr.append(stats);extra["fit_calls"]+=1;extra["function_evaluations"]+=stats["calls"]
                if z is None:break
                new.append(z)
            fits[tag]=rr
            if len(new)!=len(parts):continue
            rec=h.geometry_recipe(new);q,g=h.compile_recipe(rec);rb=h.encode(rec);b=p.glb(q,g);q2,g2=h.compile_recipe(json.loads(rb));assert p.glb(q2,g2)==b
            loss=float(s.total_loss(s.render_depth(q,g,obs)[known],t)/fg);extra["part_camera_rasters"]+=len(obs)*len(new);extra["loss_evaluations"]+=1
            fields=sum(h.fields(x) for x in new);assert fields==records[tag]["fields"]
            k="robust-"+tag;records[k]={"fields":fields,"parts":len(new),"lofts":len(new),"observed_loss":loss,"penalized":loss+h.PENALTY*fields,"recipe_sha256":sha(rb),"glb_sha256":sha(b),"recipe_bytes":len(rb),"paired_baseline":tag};products[k]=(rec,q,g,rb,b)
    for tag,(_,_,_,rb,_) in products.items():(out/(tag+"-recipe.json")).write_bytes(rb)
    choices={}
    for budget in FACTORS["field_cap"]:
        choices[str(budget)]={}
        for arm in ("baseline","robust_extended"):
            keys=[k for k,r in records.items() if r["fields"]<=budget and (arm!="baseline" or k in baseline)]
            if keys:choices[str(budget)][arm]=min(keys,key=lambda k:(records[k]["penalized"],records[k]["fields"],k))
    frozen={"family":family,"missing":missing,"records":records,"choices":choices,"fits":fits,"baseline_work":counts,"profile_work":profile_work,"extra":extra,"observed_cameras":OBS,"held_cameras":HELD,"authored_structure":"UNKNOWN"}
    write(out/"frozen.json",frozen);digest=sha((out/"frozen.json").read_bytes())
    held=m.render(v,f,HELD);(out/"reference.glb").write_bytes(ref);write(out/"reference-oracle.json",truth)
    rows=[]
    for budget,arms in choices.items():
        scores={};panels={}
        for arm,tag in arms.items():
            rec,q,g,rb,b=products[tag];metric,rr=m.metric(held,q,g)
            scores[arm]={"tag":tag,**records[tag],"held_iou":metric["mean_iou"],"held_depth_mae":metric["mean_depth_mae"]};panels[arm]=rr
            (out/f"{budget}-{arm}-selected.glb").write_bytes(b)
        m.review(out,held,panels);(out/"review.png").rename(out/f"review-{budget}.png")
        rows.append({"factors":{"family":family,"missing":missing,"field_cap":int(budget)},"scores":scores})
    report={"family":family,"missing":missing,"seed":seed,"reference_sha256":sha(ref),"freeze_sha256":digest,"rows":rows,"extra":extra,"seconds":time.monotonic()-start}
    write(out/"report.json",report);print(json.dumps(report,sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=SEEDS,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(h.__file__).read_bytes())=="d2e5d7f47d1b8c166d2b26f698b01f065f6018d3";o.control();assert not set(OBS)&set(HELD)
    design=list(itertools.product(FAMILIES,FACTORS["missing"]));order=np.random.default_rng(a.seed+7).permutation(len(design))
    write(a.out/"design.json",{"design":"randomized 3x2 whole plots; paired baseline and extended robust fitting; nested field caps","seed":a.seed,"factors":FACTORS,"order":[list(design[i]) for i in order],"max_nfev":MAX_NFEV,"point_cap":POINT_CAP,"primary":"held IoU/depth, observed-only selection, fields; no proposal counted separately","scope":"fresh synthetic profile family; no authored structure or population claim; extra refinement compute not matched"})
    reports=[run_pair(a.out/f"cell-{i:02d}",a.seed,*design[i]) for i in order];assert len({r["reference_sha256"] for r in reports})==3
    rows=[row for r in reports for row in r["rows"]]
    report={"seed":a.seed,"source_sha256":sha(Path(__file__).read_bytes()),"cells":len(rows),"rows":rows,"reference_hashes":sorted({r["reference_sha256"] for r in reports}),"candidate_recipes":sum(len(json.loads((a.out/f"cell-{i:02d}/frozen.json").read_text())["records"]) for i in order)}
    write(a.out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="rows"},sort_keys=True),flush=True)
if __name__=="__main__":main()
