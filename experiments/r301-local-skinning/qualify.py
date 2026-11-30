"""Localized dual-quaternion skinning experiment on the exact R295 human rigs.
Same animated joint transforms, same rest geometry; no clinical or runtime acceptance.
"""
import argparse,hashlib,importlib.util,json,math,pathlib,sys
import numpy as np
from scipy.spatial.transform import Rotation
from PIL import Image,ImageDraw,ImageFont

TRAIN=(0.,.25,.5,.75,1.)
HELD=tuple(i/16 for i in range(1,16,2))
ALPHAS=(0.,.25,.5,.75,1.)
SIDES=("L","R")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def mul(a,b):
    v=a[...,:3];w=a[...,3:4];u=b[...,:3];s=b[...,3:4]
    return np.concatenate([w*u+s*v+np.cross(v,u),w*s-np.sum(v*u,axis=-1,keepdims=True)],axis=-1)
def conj(a):return a*np.array([-1.,-1.,-1.,1.])
def dqskin(points,indices,weights,transforms):
    A=transforms[:,:3,:3];t=transforms[:,:3,3]
    rigid=(np.max(np.abs(np.swapaxes(A,1,2)@A-np.eye(3)),axis=(1,2))<=2e-5)&(np.abs(np.linalg.det(A)-1)<=2e-5)
    safe=A.copy();safe[~rigid]=np.eye(3)
    r=Rotation.from_matrix(safe).as_quat()
    d=.5*mul(np.column_stack([t,np.zeros(len(t))]),r)
    ref=r[indices[np.arange(len(points)),np.argmax(weights,axis=1)]]
    q=r[indices];dual=d[indices]
    sign=np.where(np.sum(q*ref[:,None,:],axis=2)>=0,1.,-1.)
    w=weights*sign
    qr=np.sum(q*w[:,:,None],axis=1);qd=np.sum(dual*w[:,:,None],axis=1)
    n=np.linalg.norm(qr,axis=1)
    eligible=np.all(rigid[indices]|(weights<=1e-9),axis=1)&(n>1e-8)
    qr=qr/np.maximum(n[:,None],1e-12);qd=qd/np.maximum(n[:,None],1e-12)
    qd-=qr*np.sum(qr*qd,axis=1,keepdims=True)
    qr[~eligible]=[0.,0.,0.,1.];qd[~eligible]=0
    return Rotation.from_quat(qr).apply(points)+2*mul(qd,conj(qr))[:,:3],eligible
def selftest():
    v=np.array([[1.,2.,3.],[.4,.1,.2]])
    idx=np.array([[0,1],[0,1]]);w=np.array([[.5,.5],[1.,0.]])
    P=np.tile(np.eye(4),(2,1,1));P[:,:3,:3]=Rotation.from_euler("z",[45,45],degrees=True).as_matrix()
    P[:,:3,3]=[.3,-.4,.2]
    q,ok=dqskin(v,idx,w,P)
    assert np.all(ok) and np.allclose(q,Rotation.from_euler("z",45,degrees=True).apply(v)+P[0,:3,3])
    P[:,:3,:3]=Rotation.from_euler("z",[-75,75],degrees=True).as_matrix();P[:,:3,3]=0
    q,ok=dqskin(v,idx,w,P)
    assert np.all(ok) and abs(np.linalg.norm(q[0])-np.linalg.norm(v[0]))<1e-10
    P[1,:3,:3]*=1.2
    _,ok=dqskin(v,idx,w,P);assert ok.tolist()==[False,True]
    return {"single_rigid_transform":"PASS","rotation_blend_preserves_radius":"PASS","nonrigid_influence_abstains":"PASS"}
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
class Geometry:
    def __init__(self,m,critic):
        self.m=m;self.critic=critic(m);self.edges=np.unique(np.sort(np.concatenate([m.tri[:,[0,1]],m.tri[:,[1,2]],m.tri[:,[2,0]]]),axis=1),axis=0)
        self.rest=np.linalg.norm(m.p[self.edges[:,0]]-m.p[self.edges[:,1]],axis=1)
        mid=m.p[self.edges].mean(1);height=np.ptp(m.p[:,1]);self.regions={};self.radii={};self.mask=np.zeros(len(m.p))
        for side in SIDES:
            for n,f in (("wrist",.045),("upperarm01",.08)):
                key=n+"."+side;j=m.n[key];center=m.bind[j,:3,3];r=f*height
                self.radii[key]=r
                region=(np.linalg.norm(mid-center,axis=1)<r)&(self.rest>1e-6);assert region.sum()>30
                self.regions[key]=region
                u=np.clip((1.5*r-np.linalg.norm(m.p-center,axis=1))/(.75*r),0,1)
                self.mask=np.maximum(self.mask,u*u*(3-2*u))
        self.affected=self.mask>0
        self.transition=np.any(self.affected[self.edges],axis=1)&(self.rest>1e-6)
        assert np.any(self.transition)
    def pose(self,clip,f):
        p,W=self.m.pose(clip,f)
        q,eligible=dqskin(self.m.p,self.m.j,self.m.w,W@self.m.ib)
        mask=self.mask*eligible
        return p,q,W,mask
    def measure(self,p,contact=True):
        l=np.linalg.norm(p[self.edges[:,0]]-p[self.edges[:,1]],axis=1)
        ratio=np.ones_like(l);ok=self.rest>1e-6;ratio[ok]=l[ok]/self.rest[ok]
        def metrics(v):
            return {"edges":len(v),"p05":float(np.quantile(v,.05)),"p95":float(np.quantile(v,.95)),"abs_log_p95":float(np.quantile(np.abs(np.log(np.maximum(v,1e-9))),.95))}
        regions={k:metrics(ratio[v]) for k,v in self.regions.items()}
        regions["transition"]=metrics(ratio[self.transition])
        c=self.critic.inspect(p) if contact else {}
        return {"regions":regions,"contact":c},ratio
    def candidate(self,p,q,mask,a):
        x=p+(q-p)*(mask*a)[:,None]
        assert np.array_equal(x[~self.affected],p[~self.affected])
        return x
def guards(b,c):
    flags=[]
    for key in b["regions"]:
        x,y=b["regions"][key],c["regions"][key]
        if y["p05"]<x["p05"]-.015:flags.append(key+":compression")
        if y["p95"]>x["p95"]+.02:flags.append(key+":stretch")
        if y["abs_log_p95"]>x["abs_log_p95"]+.02:flags.append(key+":strain")
    for s in SIDES:
        for k in ("transverse_pairs","thumb_transverse_pairs"):
            if c["contact"][s][k]>b["contact"][s][k]:flags.append(s+":"+k)
    return flags
def score(rows,which):
    values=[v["abs_log_p95"] for row in rows for k,v in row[which]["regions"].items() if k!="transition"]
    return float(np.mean(values))
def rows(g,poses,a):
    out=[]
    for f,p,q,W,mask,b in poses:
        x=g.candidate(p,q,mask,a)
        c,_=g.measure(x)
        out.append({"phase":f,"baseline":b,"candidate":c,"guards":guards(b,c),"eligible_region_vertices":int(np.count_nonzero(mask))})
    return out
def obj(path,p,tri):
    with path.open("w") as f:
        f.write("# Actual sampled exterior surface; no animated/clinical acceptance\n")
        for a,b,c in p:f.write(f"v {a:.9f} {b:.9f} {c:.9f}\n")
        for a,b,c in tri:f.write(f"f {a+1} {b+1} {c+1}\n")
    # Independent parse of saved mesh, not a producer-only assertion.
    vv=[];tt=[]
    for line in path.read_text().splitlines():
        if line.startswith("v "):vv.append([float(x) for x in line.split()[1:]])
        if line.startswith("f "):tt.append([int(x)-1 for x in line.split()[1:]])
    assert np.array_equal(np.asarray(tt),tri) and np.max(np.abs(np.asarray(vv)-p))<1e-8
def panel(g,p,W,key,label,metric):
    m=g.m;tri=m.tri;R=Rotation.from_euler("y",20,degrees=True).as_matrix()
    joint=W[m.n[key],:3,3]@R.T;xyz=p@R.T;radius=g.radii[key]
    scale=210/(radius*1.6);xy=np.stack([320+(xyz[:,0]-joint[0])*scale,292-(xyz[:,1]-joint[1])*scale],1)
    points=xyz[tri];normal=np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0])
    normal/=np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-12)
    shade=np.clip(.55+.45*(normal@np.array([-.28,.48,.82])),.3,1)
    _,ratio=g.measure(p,False)
    local=np.zeros(len(m.p));active=g.regions[key]
    vals=np.abs(np.log(np.maximum(ratio[active],1e-9)))
    np.maximum.at(local,g.edges[active,0],vals);np.maximum.at(local,g.edges[active,1],vals)
    s=np.clip(local[tri].max(1)/.8,0,1)
    color=np.stack([155+80*s,179-100*s,195-125*s],1)*shade[:,None]
    im=Image.new("RGB",(640,600),"#15232f");d=ImageDraw.Draw(im)
    for i in np.argsort(points[:,:,2].mean(1)):
        t=xy[tri[i]]
        if t[:,0].max()<0 or t[:,0].min()>640 or t[:,1].max()<70 or t[:,1].min()>555:continue
        d.polygon([tuple(v) for v in t],fill=tuple(color[i].astype(int)))
    font=ImageFont.truetype("DejaVuSans.ttf",20);small=ImageFont.truetype("DejaVuSans.ttf",14)
    d.rectangle((0,0,640,68),fill="#15232f");d.text((12,8),label,font=font,fill="white")
    d.text((12,38),f"{key} | edge p05={metric['p05']:.3f} p95={metric['p95']:.3f} | strain p95={metric['abs_log_p95']:.3f}",font=small,fill="#d8e6ee")
    d.rectangle((0,558,640,600),fill="#15232f");d.text((12,570),"Orange: larger local absolute log edge strain; same camera and joint pose",font=small,fill="#d8e6ee")
    d.ellipse((315,287,325,297),outline="#54e3b1",width=2)
    return im
def main(donor,inputs,sex,out,head):
    controls=selftest();assert not set(TRAIN)&set(HELD)
    load("r295",donor/"gallery/build_current_review.py")
    from audit import Model
    from triangle_holdout import Critic
    catalog=json.loads((donor/"site/review/catalog.json").read_bytes());reports=[]
    for entry in catalog["entries"]:
        if entry["sex"]!=sex:continue
        name=entry["id"];path=inputs/(name+".glb")
        assert sha(path)==entry["sha256"] and path.stat().st_size==entry["bytes"]
        m=Model(path.read_bytes());g=Geometry(m,Critic);clip=entry["default_clip"]
        def prepare(phases):
            result=[]
            for f in phases:
                p,q,W,mask=g.pose(clip,f);b,_=g.measure(p)
                result.append((f,p,q,W,mask,b))
            return result
        train=prepare(TRAIN);candidates=[]
        for a in ALPHAS:
            r=rows(g,train,a);candidates.append({"alpha":a,"score":score(r,"candidate"),"guards":sum(len(x["guards"]) for x in r),"rows":r})
        safe=[x for x in candidates if not x["guards"]]
        assert safe and candidates[0]["guards"]==0
        best=min(safe,key=lambda x:(x["score"],x["alpha"]))
        if candidates[0]["score"]-best["score"]<1e-4:best=candidates[0]
        # Commit training selection to a file before even evaluating held poses.
        selection=out/(name+"-selection.json")
        write(selection,{"source":m.hash,"clip":clip,"train_phases":TRAIN,"chosen_alpha":best["alpha"],"candidates":candidates})
        frozen=sha(selection);a=json.loads(selection.read_bytes())["chosen_alpha"]
        hold=prepare(HELD);r=rows(g,hold,a);assert sha(selection)==frozen
        bscore=score(r,"baseline");cscore=score(r,"candidate");nfail=sum(len(x["guards"]) for x in r)
        verdict="SAMPLED_COMPARATIVE_IMPROVEMENT" if a>0 and nfail==0 and cscore<bscore-1e-4 else "HELD_NO_QUALIFIED_IMPROVEMENT"
        # Review one worst held frame per region family, independent of candidate tuning.
        witnesses=[]
        for family in ("wrist","upperarm01"):
            _,k,key=max((row["baseline"]["regions"][key]["abs_log_p95"],i,key) for i,row in enumerate(r) for key in g.regions if key.startswith(family+"."))
            phase,p,q,W,mask,_=hold[k];x=g.candidate(p,q,mask,a)
            sheet=Image.new("RGB",(1280,600));sheet.paste(panel(g,p,W,key,"Source linear-blend skinning",r[k]["baseline"]["regions"][key]),(0,0))
            sheet.paste(panel(g,x,W,key,f"Localized dual quaternion alpha={a:.2f}",r[k]["candidate"]["regions"][key]),(640,0))
            stem=name+"-"+family
            png=out/(stem+".png");sheet.save(png)
            bp=out/(stem+"-baseline.obj");cp=out/(stem+"-candidate.obj")
            obj(bp,p,m.tri);obj(cp,x,m.tri)
            witnesses.append({"family":family,"region":key,"phase":phase,"png_sha256":sha(png),"baseline_obj_sha256":sha(bp),"candidate_obj_sha256":sha(cp),"baseline_metrics":r[k]["baseline"]["regions"][key],"candidate_metrics":r[k]["candidate"]["regions"][key]})
        assert sha(path)==m.hash
        row={"model":name,"clip":clip,"source_glb_sha256":m.hash,"vertices":len(m.p),"triangles":len(m.tri),"region_vertices":int(np.count_nonzero(g.affected)),"chosen_alpha":a,"selection_sha256":frozen,"held_phases":HELD,"held_baseline_score":bscore,"held_candidate_score":cscore,"held_guard_failures":nfail,"held_rows":r,"verdict":verdict,"witnesses":witnesses}
        reports.append(row);print("R301_LOCAL_SKINNING",json.dumps({k:v for k,v in row.items() if k!="held_rows"},sort_keys=True),flush=True)
    assert len(reports)==2
    write(out/"receipt.json",{"schema":"oneirifact.localized-dq-skinning/v1","source_commit":head,"status":"EXECUTED_COMPARATIVE_GEOMETRIC_QUALIFICATION","controls":controls,"models":reports,"limits":["No rotation/channel or source weight changes; sampled posed OBJ only, not a new animated GLB.","Comparative edge distortion and sampled hand/core intersection are not anatomical or clinical validation.","Dual-quaternion blend is applied only at vertices with rigid influencing transforms, and may be rejected.","Held failures are retained; no optimization on held phases."]})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("donor",type=pathlib.Path);p.add_argument("inputs",type=pathlib.Path);p.add_argument("sex",choices=["male","female"]);p.add_argument("out",type=pathlib.Path);p.add_argument("head");a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);main(a.donor.resolve(),a.inputs,a.sex,a.out,a.head)
