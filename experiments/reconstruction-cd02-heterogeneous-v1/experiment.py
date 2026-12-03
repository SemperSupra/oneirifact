#!/usr/bin/env python3
"""DOE-CD-02: heterogeneous decomposition, missing rays, disjoint calibration/test."""
import argparse,hashlib,itertools,json,sys,time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-connected-decomposition-v1"))
import experiment as cd
m=cd.m;p=m.p;s=m.s;o=m.o
OBS=[(19,13),(79,-20),(139,17),(199,-12),(259,24),(319,-29)]
HELD=[(42,31),(131,-35),(223,38),(344,-22)]
FACTORS={"components":[1,3,6],"family":["ellipsoid","mixed"],"missing":["none","stripe"]}
BLOCKS={0:(15831,82463),1:(29177,97541)}
PENALTY=.008
LOSS_LIMITS=(.035,.06,.10,.16,.24)
GAP_LIMITS=(.005,.01,.025)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def encode(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def loft_mesh(part,sides=16,subdiv=4):
    st=np.asarray(part["stations"],float);R=np.asarray(part["basis"],float);origin=np.asarray(part["origin"],float)
    assert st.ndim==2 and st.shape[1]==5 and len(st)>=2 and np.isfinite(st).all() and (np.diff(st[:,0])>0).all() and (st[:,3:]>0).all()
    assert np.allclose(R.T@R,np.eye(3),atol=1e-6) and np.linalg.det(R)>.999
    ys=np.concatenate([np.linspace(st[i,0],st[i+1,0],subdiv,endpoint=False) for i in range(len(st)-1)]+[st[-1:,0]])
    theta=np.arange(sides)*2*np.pi/sides;v=[];f=[]
    for y in ys:
        x,z,rx,rz=[np.interp(y,st[:,0],st[:,j]) for j in range(1,5)]
        v.extend(np.column_stack((x+rx*np.cos(theta),np.full(sides,y),z+rz*np.sin(theta))).tolist())
    bot=len(v);v.append([st[0,1],st[0,0],st[0,2]]);top=len(v);v.append([st[-1,1],st[-1,0],st[-1,2]])
    for i in range(len(ys)-1):
        for j in range(sides):
            a=i*sides+j;b=i*sides+(j+1)%sides;c=a+sides;d=b+sides
            f.extend(((a,c,b),(b,c,d)))
    for j in range(sides):
        k=(j+1)%sides;off=(len(ys)-1)*sides;f.extend(((bot,j,k),(top,off+k,off+j)))
    return (np.asarray(v)@R.T+origin).astype("<f4").astype(float),np.asarray(f,np.int64)
def mesh(q):
    return loft_mesh(q) if q["kind"]=="loft" else p.indexed_part(q)
def center(q):return q["origin"] if q["kind"]=="loft" else q["center"]
def compile_parts(parts):
    return p.combine(*zip(*(mesh(x) for x in parts)))
def oracle(n,family,seed):
    # Independent reference, randomized frame and sizes; no reference count supplied to search.
    rng=np.random.default_rng(seed+1009*n+(911 if family=="mixed" else 0))
    R=m.rot(rng);off=rng.uniform(-.03,.03,3);parts=[];blocks=[]
    if n==1:locs=[(0,0,0)]
    elif n==3:locs=[(-.27,0,0),(0,0,0),(.27,.12,0)]
    else:locs=[(x,y,.025*((i%2)*2-1)) for i,(y,x) in enumerate(itertools.product((-.155,.155),(-.29,0,.29)))]
    for i,loc in enumerate(locs):
        r=np.array([.146,.10,.079])*rng.uniform(.90,1.10)
        C=np.asarray(loc)@R.T+off;Q=R@m.rot(rng)
        if family=="mixed" and i%3==0:
            # One curved, variable-profile solid, not a count of the tessellation sections.
            t=np.linspace(-1,1,13);st=np.column_stack((.18*t,.10*(t*t-.33),.03*np.sin(t*np.pi/2),.075*(1+.28*t),.067*(1-.18*t)))
            q={"kind":"loft","basis":Q.tolist(),"origin":C.tolist(),"stations":st.tolist()}
            v,f=loft_mesh(q,32,2)
        else:
            q=s.primitive(C,r,Q,4. if family=="mixed" and i%3==1 else 2.)
            old=(p.LAT,p.LON);p.LAT,p.LON=24,32
            try:v,f=p.indexed_part(q)
            finally:p.LAT,p.LON=old
        assert p.valid(p.audit(v,f));parts.append(q);blocks.append((v,f))
    v,f=p.combine(*zip(*blocks))
    return v,f,{"parts":parts,"centers":[center(q) for q in parts]}
def observation(v,f,missing):
    out=[]
    for i,ang in enumerate(OBS):
        a=o.render(v,f,o.camera(*ang));known=np.ones_like(a["mask"],bool)
        if missing=="stripe":
            # Missing sensor stripe, not background. Same mask rule on all arms.
            if i%2==0:known[:,61:105]=False
            else:known[58:102,:]=False
        a["known"]=known;a["mask"]=a["mask"]&known;a["depth"]=np.where(a["mask"],a["depth"],0)
        a["rgb"]=a["rgb"].copy();a["rgb"][~known]=[180,180,180]
        out.append(a)
    return out
def local_loft(q):
    R=s.pca(q)[:,[1,0,2]].copy()
    if np.linalg.det(R)<0:R[:,2]*=-1
    origin=q.mean(0);z=(q-origin)@R
    lo,hi=np.quantile(z[:,1],[.015,.985]);span=hi-lo
    if span<.03:return None
    st=[]
    for y in np.linspace(lo,hi,3):
        d=np.abs(z[:,1]-y);w=z[d<=.30*span]
        if len(w)<12:w=z[np.argsort(d)[:min(24,len(z))]]
        a,b=np.quantile(w[:,[0,2]],[.015,.985],axis=0);c=(a+b)/2;r=np.maximum((b-a)/2,.009)
        st.append([float(y),*c.tolist(),*r.tolist()])
    return {"kind":"loft","basis":R.tolist(),"origin":origin.tolist(),"stations":st}
def candidate_options(q):
    primary=m.fit(q)[0];out=[primary,s.fit_local(q,s.pca(q),4.,.95)]
    loft=local_loft(q)
    if loft is not None:out.append(loft)
    res=[]
    for part in out:
        try:
            v,f=mesh(part)
            if p.valid(p.audit(v,f)):res.append((part,v,f))
        except (ValueError,AssertionError,np.linalg.LinAlgError):continue
    # The first option is the pinned algebraic/PCA baseline, or no comparable partition.
    if not res or res[0][0]!=primary:return []
    return res
def search(obs,seed):
    known=np.concatenate([a["known"].ravel() for a in obs]);t=s.targets(obs)[known];fg=int(np.isfinite(t).sum())
    evidence={"known_rays":int(known.sum()),"unknown_rays":int((~known).sum()),"observed_foreground_samples":fg}
    # A hidden or barely visible object is a valid negative treatment, not a harness failure.
    if fg<80:
        return {},{},{},{},{"part_rasters":0,"loss_evaluations":0,"partitions_attempted":0,"status":"INSUFFICIENT_OBSERVED_FOREGROUND",**evidence}
    pts=np.concatenate([o.lift(x) for x in obs]);pts=pts[np.linspace(0,len(pts)-1,min(len(pts),12000),dtype=int)]
    partitions=[]
    try:groups,_=m.clusters(obs);partitions.append(("occupancy",groups))
    except (ValueError,AssertionError):pass
    for k in range(1,9):
        for j in range(1 if k==1 else 2):
            groups=cd.kmeans(pts,k,seed+101*k+j)
            if groups is not None:partitions.append((f"split-{k}-{j}",groups))
    assert len(partitions)<=16
    records={};meshes={};count={"part_rasters":0,"loss_evaluations":0,"partitions_attempted":len(partitions),"status":"SEARCH_EXECUTED",**evidence}
    def loss(arr):
        count["loss_evaluations"]+=1
        return float(s.total_loss(np.minimum.reduce(arr),t)/fg)
    def admit(tag,parts,score):
        v,f=compile_parts(parts)
        rec={"schema":"oneirifact.public-rdte.cd02/v1","parts":parts,"unknown_hidden_geometry":True,"not_native_graph":True}
        rb=encode(rec);b=p.glb(v,f);q,g=compile_parts(json.loads(rb)["parts"]);assert p.glb(q,g)==b
        records[tag]={"parts":len(parts),"lofts":sum(q["kind"]=="loft" for q in parts),"superellipsoids_p4":sum(q.get("power")==4 for q in parts),"observed_loss":score,"penalized":score+PENALTY*len(parts),"recipe_sha256":sha(rb),"glb_sha256":sha(b),"recipe_bytes":len(rb)}
        meshes[tag]=(rec,v,f,rb,b)
    for name,groups in partitions:
        if not 1<=len(groups)<=8:continue
        try:opts=[candidate_options(q) for q in groups]
        except (ValueError,np.linalg.LinAlgError):continue
        if any(not x for x in opts):continue
        cache=[]
        for options in opts:
            row=[]
            for _,v,f in options:row.append(s.render_depth(v,f,obs)[known]);count["part_rasters"]+=len(obs)
            cache.append(row)
        ids=[0]*len(opts);arr=[r[0] for r in cache];base=loss(arr)
        admit("ellipsoid-"+name,[q[0][0] for q in opts],base)
        current=base
        # One deterministic coordinate sweep on the same partition; exact known-ray loss.
        for i,row in enumerate(cache):
            best=(current,ids[i])
            for j,a in enumerate(row):
                if j==ids[i]:continue
                trial=arr.copy();trial[i]=a;v=loss(trial)
                if (v,j)<best:best=(v,j)
            current,ids[i]=best;arr[i]=row[ids[i]]
        assert current<=base+1e-9
        admit("mixed-"+name,[q[j][0] for q,j in zip(opts,ids)],current)
    choices={};features={}
    for arm in ("ellipsoid","mixed"):
        tags=[k for k in records if k.startswith(arm+"-")]
        if not tags:continue
        tag=min(tags,key=lambda k:(records[k]["penalized"],records[k]["parts"],k));r=records[tag]
        other=[records[k]["penalized"] for k in tags if records[k]["parts"]!=r["parts"]]
        gap=max(0.,min(other)-r["penalized"]) if other else None
        choices[arm]=tag;features[arm]={"loss":r["observed_loss"],"gap":gap,"count":r["parts"]}
    if not choices:count["status"]="NO_ADMISSIBLE_PROPOSAL"
    return records,meshes,choices,features,count
def matches(parts,truth):
    c=np.asarray([center(q) for q in parts]);t=np.asarray(truth["centers"]);d=np.linalg.norm(c[:,None,:]-t[None,:,:],axis=2);ii,jj=linear_sum_assignment(d)
    good=[float(d[i,j]) for i,j in zip(ii,jj) if d[i,j]<.10]
    return {"recovered":len(c),"reference":len(t),"matched":len(good),"correct":len(good)==len(c)==len(t),"mean_error":float(np.mean(good)) if good else None}
def run(out,seed,n,family,missing):
    out.mkdir();start=time.monotonic();v,f,truth=oracle(n,family,seed);ref=p.glb(v,f);obs=observation(v,f,missing)
    for i,a in enumerate(obs):
        o.save_obs(out,"observed-"+str(i),a);Image.fromarray(a["known"].astype(np.uint8)*255).save(out/("observed-"+str(i)+"-known.png"))
    records,meshes,choices,features,counts=search(obs,seed)
    assert len(records)<=32
    # Preserve all recipe bytes and hashes, retain actual meshes for chosen arms only.
    for tag,(rec,q,g,rb,b) in meshes.items():(out/(tag+"-recipe.json")).write_bytes(rb)
    for arm,tag in choices.items():(out/(arm+"-selected.glb")).write_bytes(meshes[tag][4])
    frozen={"factors":{"components":n,"family":family,"missing":missing},"records":records,"choices":choices,"features":features,"observed_cameras":OBS,"held_cameras":HELD,"counts":counts,"unknown_hidden_geometry":True,"known_ray_mask":"explicit; unknown rays excluded from loss and lift"}
    write(out/"frozen.json",frozen);digest=sha((out/"frozen.json").read_bytes())
    # No held images or source truth consulted in fitting or candidate selection.
    held=m.render(v,f,HELD);(out/"reference.glb").write_bytes(ref);write(out/"reference-oracle.json",truth)
    scores={};panels={}
    for arm,tag in choices.items():
        rec,q,g,_,_=meshes[tag];metric,rr=m.metric(held,q,g);match=matches(rec["parts"],truth)
        scores[arm]={"held_iou":metric["mean_iou"],"held_depth_mae":metric["mean_depth_mae"],"matched":match,"joint_correct":match["correct"] and metric["mean_iou"]>=.90,"fields":sum(27 if x["kind"]=="loft" else 16 for x in rec["parts"])};panels[arm]=rr
    m.review(out,held,panels)
    r={"factors":frozen["factors"],"seed":seed,"reference_sha256":sha(ref),"freeze_sha256":digest,"features":features,"scores":scores,"counts":counts,"seconds":time.monotonic()-start}
    write(out/"report.json",r);return r
def allows(f,policy):
    return policy is not None and f is not None and f["gap"] is not None and f["loss"]<=policy["max_loss"] and f["gap"]>=policy["min_gap"]
def calibrate(rows):
    policies={}
    for condition in FACTORS["missing"]:
        rr=[r for r in rows if r["factors"]["missing"]==condition];candidates=[]
        for loss,gap in itertools.product(LOSS_LIMITS,GAP_LIMITS):
            pol={"max_loss":loss,"min_gap":gap};accepted=[r for r in rr if allows(r["features"].get("mixed"),pol)]
            bad=sum(not r["scores"]["mixed"]["joint_correct"] for r in accepted)
            if len(accepted)>=2 and bad==0:candidates.append((len(accepted),-loss,gap,pol))
        policies[condition]=max(candidates,key=lambda x:x[:3])[3] if candidates else None
    return policies
def summarize(rows,policies):
    by={}
    for condition in FACTORS["missing"]:
        rr=[r for r in rows if r["factors"]["missing"]==condition]
        out={}
        for arm in ("ellipsoid","mixed"):
            scored=[r["scores"][arm] for r in rr if arm in r["scores"]]
            out[arm]={"proposals":len(scored),"correct_count":sum(x["matched"]["correct"] for x in scored),"joint_correct":sum(x["joint_correct"] for x in scored),"mean_held_iou":float(np.mean([x["held_iou"] for x in scored])) if scored else None}
        accepted=[r for r in rr if allows(r["features"].get("mixed"),policies[condition])]
        out["guard"]={"accepted":len(accepted),"incorrect":sum(not r["scores"]["mixed"]["joint_correct"] for r in accepted),"abstained":len(rr)-len(accepted),"insufficient_evidence":sum(r["counts"]["status"]=="INSUFFICIENT_OBSERVED_FOREGROUND" for r in rr),"no_proposal":sum("mixed" not in r["scores"] for r in rr)}
        by[condition]=out
    return by
def main():
    a=argparse.ArgumentParser();a.add_argument("--block",type=int,choices=(0,1),required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(cd.__file__).read_bytes())=="872670880da0aed314031d4e71802db9918bda7b";o.control();assert not set(OBS)&set(HELD)
    # Empty and fully unknown observations must abstain without proposal generation.
    for known in (np.ones((o.N,o.N),bool),np.zeros((o.N,o.N),bool)):
        blank={"known":known,"mask":np.zeros((o.N,o.N),bool),"depth":np.zeros((o.N,o.N),np.float32),"camera":o.camera(*OBS[0])}
        rr,mm,cc,ff,nn=search([blank],0)
        assert not rr and not mm and not cc and not ff and nn["status"]=="INSUFFICIENT_OBSERVED_FOREGROUND" and nn["loss_evaluations"]==0
    design=list(itertools.product(*FACTORS.values()));seeds=BLOCKS[a.block]
    write(a.out/"design.json",{"design":"3x2x2 full factorial; randomized order per seed; paired algorithm arms; separate calibration/test seeds","factors":FACTORS,"block":a.block,"seeds":seeds,"loss_limits":LOSS_LIMITS,"gap_limits":GAP_LIMITS,"complexity_penalty":PENALTY,"primary":"exact count and all centers within .10; joint endpoint also held IoU>=.90","risk_scope":"calibration selects zero observed failures with >=2 accepted per condition; exploratory, not population bound","budget":"at most16 common partitions; mixed extra coordinate evaluations counted, not equal compute"})
    groups=[]
    for stage,seed in zip(("calibration","test"),seeds):
        root=a.out/stage;root.mkdir();order=np.random.default_rng(seed+7).permutation(len(design));write(root/"order.json",order.tolist())
        rows=[run(root/("cell-%02d"%i),seed,*design[i]) for i in order]
        assert len(rows)==12 and len({r["reference_sha256"] for r in rows})==6
        groups.append(rows)
        if stage=="calibration":
            pol=calibrate(rows);write(a.out/"frozen-policy.json",pol);policy_hash=sha((a.out/"frozen-policy.json").read_bytes())
        else:assert sha((a.out/"frozen-policy.json").read_bytes())==policy_hash
    assert not {r["reference_sha256"] for r in groups[0]}&{r["reference_sha256"] for r in groups[1]}
    report={"block":a.block,"source_sha256":sha(Path(__file__).read_bytes()),"seeds":seeds,"frozen_policy_sha256":policy_hash,"policy":pol,"calibration":summarize(groups[0],pol),"test":summarize(groups[1],pol),"cells":[{"stage":stage,**r} for stage,rows in zip(("calibration","test"),groups) for r in rows]}
    write(a.out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="cells"},sort_keys=True),flush=True)
if __name__=="__main__":main()
