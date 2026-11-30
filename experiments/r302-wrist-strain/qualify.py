"""Local anchored strain projection, not a physical tissue solver.
Exact source poses, rigid joint frames and all original inputs immutable.
"""
import argparse,hashlib,importlib.util,json,math,pathlib,sys
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from PIL import Image,ImageDraw,ImageFont
TRAIN=(0.,.25,.5,.75,1.)
HELD=tuple(i/16 for i in range(1,16,2))
CONFIGS=((0,0.),(16,.006),(32,.012))
SIDES=("L","R")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def project_edges(p,edges,rest,mobility,iterations,cap):
    if not iterations:return p.copy()
    x=p.copy();i,j=edges.T;w=mobility[i]+mobility[j]
    active=(w>1e-12)&(rest>1e-6);i,j=i[active],j[active];w=w[active];r=rest[active]
    n=np.zeros(len(p));np.add.at(n,i,mobility[i]>0);np.add.at(n,j,mobility[j]>0)
    for _ in range(iterations):
        d=x[j]-x[i];length=np.linalg.norm(d,axis=1)
        desired=np.clip(length,.85*r,1.15*r)
        delta=(d/np.maximum(length[:,None],1e-12))*(length-desired)[:,None]
        sums=np.zeros_like(x)
        np.add.at(sums,i,delta*(mobility[i]/w)[:,None])
        np.add.at(sums,j,-delta*(mobility[j]/w)[:,None])
        x+=.7*sums/np.maximum(n[:,None],1)+.035*(p-x)*mobility[:,None]
        dist=np.linalg.norm(x-p,axis=1);limit=cap*mobility
        x=p+(x-p)*np.minimum(1.,limit/np.maximum(dist,1e-15))[:,None]
    assert np.array_equal(x[mobility==0],p[mobility==0])
    assert np.all(np.linalg.norm(x-p,axis=1)<=cap*mobility+1e-12)
    return x
def selftest():
    p=np.array([[0.,0.,0.],[2.,0.,0.],[4.,0.,0.]])
    e=np.array([[0,1],[1,2]]);r=np.array([1.,1.]);w=np.array([0.,1.,0.])
    # Incompatible anchored constraints must remain bounded, not change anchors.
    x=project_edges(p,e,r,w,32,.5);assert np.array_equal(x[[0,2]],p[[0,2]])
    q=project_edges(p,np.array([[0,1]]),np.array([1.]),w,16,.5)
    assert np.linalg.norm(q[0]-q[1])<2 and np.array_equal(q[[0,2]],p[[0,2]])
    assert np.array_equal(project_edges(p,e,r,w,0,0),p)
    return {"anchored_incompatible":"PASS","bounded_stretched_edge":"PASS","identity":"PASS"}
class Region:
    def __init__(self,m,classify,critic):
        self.m=m;self.classify=classify;self.critic=critic(m);self.height=np.ptp(m.p[:,1])
        self.edges=np.unique(np.sort(np.concatenate([m.tri[:,[0,1]],m.tri[:,[1,2]],m.tri[:,[2,0]]]),axis=1),axis=0)
        self.rest=np.linalg.norm(m.p[self.edges[:,0]]-m.p[self.edges[:,1]],axis=1);mid=m.p[self.edges].mean(1)
        self.regions={};self.mob=np.zeros(len(m.p))
        for s in SIDES:
            name="wrist."+s;center=m.bind[m.n[name],:3,3];r=.045*self.height
            d=np.linalg.norm(mid-center,axis=1)
            self.regions[s]=(d<r)&(self.rest>1e-6);assert self.regions[s].sum()>30
            v=m.p-center;u=np.clip((1.65*r-np.linalg.norm(v,axis=1))/(.85*r),0,1)
            v1=m.bind[m.n["finger3-1."+s],:3,3]-center
            forward=v1/np.linalg.norm(v1)
            distal=v@forward>.018*self.height
            digits=m.reg(lambda name:name.endswith("."+s) and name.startswith(("finger","metacarpal")))>.5
            w=u*u*(3-2*u);w[distal|digits]=0;self.mob=np.maximum(self.mob,w)
        assert np.count_nonzero(self.mob)>30
        self.local=np.flatnonzero(np.any(self.mob[m.tri]>0,axis=1))
        self.hand=np.unique(np.concatenate([m.hand[s] for s in SIDES]))
        self.transition=np.any(self.mob[self.edges]>0,axis=1)&(self.rest>1e-6)
    def candidate(self,p,config):
        mobility=self.mob.copy();mobility[p[:,1]<=.004*self.height]=0 # Preserve original low/support vertices.
        return project_edges(p,self.edges,self.rest,mobility,config[0],config[1]*self.height)
    def strain(self,p):
        length=np.linalg.norm(p[self.edges[:,0]]-p[self.edges[:,1]],axis=1)
        ratio=np.ones_like(length);ok=self.rest>1e-6;ratio[ok]=length[ok]/self.rest[ok]
        def summarize(v):
            return {"edges":len(v),"min":float(v.min()),"p05":float(np.quantile(v,.05)),"p95":float(np.quantile(v,.95)),"p99":float(np.quantile(v,.99)),"max":float(v.max())}
        return {k:summarize(ratio[v]) for k,v in {**self.regions,"transition":self.transition}.items()},ratio
    def pairs(self,p):
        tri=self.m.tri;T=p[tri];C=T.mean(1);r=np.max(np.linalg.norm(T-C[:,None,:],axis=2),axis=1)
        lower=T.min(1);upper=T.max(1);tree=cKDTree(C)
        groups=tree.query_ball_point(C[self.local],r[self.local]+r.max()+1e-7)
        total=sum(map(len,groups))
        if total>1000000:return None,{"status":"UNKNOWN_BUDGET","broadphase":total}
        i=np.repeat(self.local,[len(g) for g in groups]);j=np.array([k for g in groups for k in g],dtype=int)
        pairs=np.unique(np.sort(np.column_stack([i,j]),axis=1),axis=0);i,j=pairs.T
        ok=(i!=j)&np.all(lower[i]<=upper[j]+1e-7,axis=1)&np.all(lower[j]<=upper[i]+1e-7,axis=1)
        i,j=i[ok],j[ok];adj=np.any(tri[i,:,None]==tri[j,None,:],axis=(1,2));i,j=i[~adj],j[~adj]
        hits=np.concatenate([self.classify(T[i[k:k+20000]],T[j[k:k+20000]]) for k in range(0,len(i),20000)]) if len(i) else np.array([],dtype=np.uint8)
        cross=set(zip(i[hits==1].tolist(),j[hits==1].tolist()))
        return cross,{"status":"SAMPLED_LOCAL","transverse":len(cross),"ambiguous":int((hits==2).sum()),"degenerate":int((hits==3).sum()),"broadphase":total}
    def inspect(self,p):
        r,_=self.strain(p);pairs,info=self.pairs(p)
        try:
            contact=self.critic.inspect(p);core={s:contact[s]["transverse_pairs"] for s in SIDES}
        except AssertionError:core=None
        return {"strain":r,"local":info,"core":core,"hand_min_y_m":float(p[self.hand,1].min())},pairs
    def compare(self,p,x,b,bpairs):
        c,cpairs=self.inspect(x);flags=[]
        for k,r in b["strain"].items():
            v=c["strain"][k]
            for j in ("p95","p99","max"):
                if v[j]>r[j]+.005:flags.append(k+":"+j)
            for j in ("min","p05"):
                if v[j]<r[j]-.005:flags.append(k+":"+j)
        if bpairs is None or cpairs is None:flags.append("UNKNOWN_LOCAL_PAIR_BUDGET")
        elif cpairs-bpairs:flags.append("new_local_transverse")
        if b["core"] is None or c["core"] is None:flags.append("UNKNOWN_CORE_BUDGET")
        elif any(c["core"][s]>b["core"][s] for s in SIDES):flags.append("new_core_crossing")
        if c["hand_min_y_m"]<b["hand_min_y_m"]-.0002:flags.append("floor_regression")
        a=p[self.m.tri[self.local]];z=x[self.m.tri[self.local]]
        n=np.cross(a[:,1]-a[:,0],a[:,2]-a[:,0]);v=np.cross(z[:,1]-z[:,0],z[:,2]-z[:,0])
        base=np.linalg.norm(n,axis=1);area=np.linalg.norm(v,axis=1)
        flips=int(np.sum((base>1e-10)&(np.sum(n*v,axis=1)<=0)))
        collapsed=int(np.sum((base>1e-10)&(area<.15*base)))
        if flips or collapsed:flags.append("face_orientation_or_area_proxy")
        return {"baseline":b,"candidate":c,"flags":flags,"new_local_pairs":len(cpairs-bpairs) if bpairs is not None and cpairs is not None else None,"normal_reversal_proxy":flips,"area_collapse_proxy":collapsed,"max_displacement_m":float(np.max(np.linalg.norm(x-p,axis=1)))}
def score(rows,which):
    # Minimize worst observed upper-tail deformation, not average by sacrificing a maximum.
    return (max(r[which]["strain"][s]["max"] for r in rows for s in SIDES),
            max(r[which]["strain"][s]["p99"] for r in rows for s in SIDES),
            max(r[which]["strain"][s]["p95"] for r in rows for s in SIDES))
def run(g,m,clip,phases,config,cache=None):
    if cache is None:
        cache=[]
        for f in phases:
            p,W=m.pose(clip,f);b,pairs=g.inspect(p);cache.append((f,p,W,b,pairs))
    rows=[]
    for f,p,W,b,pairs in cache:
        x=g.candidate(p,config);q=g.compare(p,x,b,pairs);q["phase"]=f;rows.append(q)
    return rows,cache
def obj(path,p,tri):
    with path.open("w") as f:
        f.write("# Actual sampled posed exterior surface; no physiology acceptance\n")
        for a,b,c in p:f.write(f"v {a:.9f} {b:.9f} {c:.9f}\n")
        for a,b,c in tri:f.write(f"f {a+1} {b+1} {c+1}\n")
    lines=path.read_text().splitlines();vv=np.array([[float(v) for v in x.split()[1:]] for x in lines if x.startswith("v ")]);tt=np.array([[int(v)-1 for v in x.split()[1:]] for x in lines if x.startswith("f ")])
    assert np.array_equal(tt,tri) and np.max(np.abs(vv-p))<1e-8
def panel(g,p,W,s,label):
    m=g.m;R=Rotation.from_euler("y",80 if s=="L" else -80,degrees=True).as_matrix()
    q=p@R.T;w=W[m.n["wrist."+s],:3,3]@R.T;scale=245/(.09*g.height)
    xy=np.stack([320+(q[:,0]-w[0])*scale,300-(q[:,1]-w[1])*scale],1);tri=m.tri;xyz=q[tri]
    n=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]);n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-12)
    light=np.clip(.6+.4*(n@np.array([-.28,.48,.82])),.3,1)
    metrics,ratio=g.strain(p);v=np.zeros(len(p));mask=g.regions[s]
    l=np.abs(np.log(np.maximum(ratio[mask],1e-9)));np.maximum.at(v,g.edges[mask,0],l);np.maximum.at(v,g.edges[mask,1],l)
    a=np.clip(v[tri].max(1)/.9,0,1);cols=np.stack([155+82*a,179-100*a,195-125*a],1)*light[:,None]
    im=Image.new("RGB",(640,600),"#172630");d=ImageDraw.Draw(im)
    for i in np.argsort(xyz[:,:,2].mean(1)):
        t=xy[tri[i]]
        if t[:,0].max()<0 or t[:,0].min()>640 or t[:,1].max()<70 or t[:,1].min()>555:continue
        d.polygon([tuple(x) for x in t],fill=tuple(cols[i].astype(int)))
    f=ImageFont.truetype("DejaVuSans.ttf",18);small=ImageFont.truetype("DejaVuSans.ttf",14);r=metrics[s]
    d.rectangle((0,0,640,68),fill="#172630");d.text((12,8),label,font=f,fill="white")
    d.text((12,38),f"{s} wrist | p99 {r['p99']:.3f}x max {r['max']:.3f}x | p05 {r['p05']:.3f}x",font=small,fill="#d8e6ee")
    d.rectangle((0,558,640,600),fill="#172630");d.text((12,570),"Orange: larger local edge strain; source pose fixed; same camera",font=small,fill="#d8e6ee")
    return im
def main(root,inputs,out,head):
    controls=selftest();sys.path.insert(0,str(root/"experiments/r288-hand-contact"));from triangle_holdout import Critic,classify
    from audit import Model
    manifest=json.loads((inputs/"manifest.json").read_bytes());reports=[]
    for entry in manifest["rows"]:
        activity=entry["activity"];path=inputs/entry["filename"];assert sha(path)==entry["sha256"]
        m=Model(path.read_bytes());g=Region(m,classify,Critic);clip=entry["clip"]
        attempts=[];cache=None
        for config in CONFIGS:
            rows,cache=run(g,m,clip,TRAIN,config,cache)
            attempts.append({"config":config,"score":score(rows,"candidate"),"flags":sum(len(r["flags"]) for r in rows),"rows":rows})
        # Select nonidentity only on train; retain best attempted rejected correction if no safe improvement.
        safe=[x for x in attempts[1:] if not x["flags"] and x["score"]<attempts[0]["score"]]
        best=min(safe or attempts[1:],key=lambda x:(x["flags"],x["score"]))
        selection=out/(activity+"-selection.json");write(selection,{"source":m.hash,"train":TRAIN,"selection":best["config"],"train_safe":bool(safe),"attempts":attempts})
        pin=sha(selection);cfg=tuple(json.loads(selection.read_bytes())["selection"])
        held,poses=run(g,m,clip,HELD,cfg);assert sha(selection)==pin
        bscore=score(held,"baseline");cscore=score(held,"candidate");nf=sum(len(r["flags"]) for r in held)
        passed=bool(safe) and nf==0 and all(a<=b+.005 for a,b in zip(cscore,bscore)) and cscore<bscore
        phase,i,side=max((r["baseline"]["strain"][s]["max"],i,s) for i,r in enumerate(held) for s in SIDES)
        f,p,W,_,_=poses[i];x=g.candidate(p,cfg)
        im=Image.new("RGB",(1280,600));im.paste(panel(g,p,W,side,"Source "+activity),(0,0));im.paste(panel(g,x,W,side,"Anchored correction | "+("SCOPED IMPROVEMENT" if passed else "HELD")),(640,0))
        png=out/(activity+".png");im.save(png);bp=out/(activity+"-baseline.obj");cp=out/(activity+"-candidate.obj");obj(bp,p,m.tri);obj(cp,x,m.tri)
        assert sha(path)==entry["sha256"]
        r={"activity":activity,"clip":clip,"source_glb_sha256":m.hash,"source_fixture_sha256":entry["source_sha256"],"vertices":len(m.p),"triangles":len(m.tri),"held_baseline_max_p99_p95":bscore,"held_candidate_max_p99_p95":cscore,"held_guard_failures":nf,"train_safe":bool(safe),"verdict":"SAMPLED_COMPARATIVE_IMPROVEMENT" if passed else "HELD_NOT_QUALIFIED","config":cfg,"selection_sha256":pin,"held":held,"witness":{"phase":f,"side":side,"png_sha256":sha(png),"baseline_obj_sha256":sha(bp),"candidate_obj_sha256":sha(cp)}}
        reports.append(r);print("R302_WRIST",json.dumps({k:v for k,v in r.items() if k!="held"},sort_keys=True),flush=True)
    assert len(reports)==3
    write(out/"receipt.json",{"status":"EXECUTED_SOURCE_BOUND_STRAIN_EXPERIMENT","source_commit":head,"sex":manifest["sex"],"controls":controls,"models":reports,"limits":["Geometric rest-edge constraints, not validated biological elasticity or anatomy.","Same posed joints and original source; frozen training selection and held phases.","No new source skinning weights, animated GLB, production, clinical or continuous acceptance."]})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=pathlib.Path);p.add_argument("inputs",type=pathlib.Path);p.add_argument("out",type=pathlib.Path);p.add_argument("head");a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);main(a.root.resolve(),a.inputs,a.out,a.head)
