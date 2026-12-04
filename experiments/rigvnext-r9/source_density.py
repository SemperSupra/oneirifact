"""Frozen source-derived donor rotation sampling screen; no biological or continuous claim."""
import argparse, hashlib, io, json, math, subprocess, tempfile, time
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

NAMES=("male-athletic","female-athletic")
TIMES=[i/32 for i in range(1,64) if i!=32]
DENSITIES=(1,2,4,8,16)
GATE=20e-6
def canon(x): return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def mat(f):
    m=np.eye(4); m[:3,:3]=Rotation.from_quat(np.asarray(f["q_wxyz"])[[1,2,3,0]]).as_matrix()
    m[:3,3]=f["t_m"]; return m
def maximum(a,b): return float(np.max(np.linalg.norm(a-b,axis=-1)))
def trial_label(t): return "holdout" if round(t*32)%2 else "calibration"
class Model:
    def __init__(self,path,name):
        self.name=name
        self.doc=json.loads((path/name/"source.json").read_text())
        self.mesh=np.load(path/name/"mesh.npz")
        self.joints=self.doc["source"]["joints"]
        self.names=[j["id"] for j in self.joints]
        ix={x:i for i,x in enumerate(self.names)}
        self.parents=[ix[j["parent"]] if j["parent"] else -1 for j in self.joints]
        assert len(self.joints)==163 and all(p<i for i,p in enumerate(self.parents))
        self.animated=[i for i,j in enumerate(self.joints) if j["kind"]=="spherical"]
        assert len(self.animated)==7 and all(j["kind"] in ("fixed","spherical") for j in self.joints)
        self.rest=np.array([mat(j["rest"]) for j in self.joints])
        w=self.rest.copy()
        for i,p in enumerate(self.parents):
            if p>=0: w[i]=w[p]@self.rest[i]
        self.inv=np.linalg.inv(w)
        poses=self.doc["poses"]
        assert [p["time"] for p in poses]==[i/4 for i in range(9)]
        kp=[poses[i]["pose"]["coordinates"] for i in (0,4,8)]
        self.tracks=[Slerp([0,1,2],Rotation.from_quat(np.asarray([p[self.names[i]] for p in kp])[:,[1,2,3,0]])) for i in self.animated]
        self.v=self.mesh["vertices"]; self.w=self.mesh["weights"]; self.ids=self.mesh["ids"]
        assert self.v.shape==(13380,3) and np.count_nonzero(self.w>0)==40156 and np.max(np.sum(self.w>0,axis=1))==9
        self.hom=np.column_stack([self.v,np.ones(len(self.v))])
        self.nz=[np.where((self.ids==i)&(self.w>0)) for i in range(len(self.joints))]
        self.baseline=max(maximum(self.skin(self.exact(p["time"])),self.mesh["go_reference"][k]) for k,p in enumerate(poses))
        assert self.baseline<1e-8,self.baseline
    def exact(self,t):
        return np.array([s(t).as_quat() for s in self.tracks])
    def pose(self,t):
        return {"source_revision":self.doc["source_revision"],"coordinates":{self.names[i]:q[[3,0,1,2]].tolist() for i,q in zip(self.animated,self.exact(t))}}
    def skin(self,q):
        loc=self.rest.copy()
        loc[self.animated,:3,:3]=self.rest[self.animated,:3,:3]@Rotation.from_quat(q).as_matrix()
        wld=loc.copy()
        for i,p in enumerate(self.parents):
            if p>=0: wld[i]=wld[p]@loc[i]
        return self.skin_delta(wld@self.inv)
    def skin_delta(self,delta):
        out=np.zeros_like(self.v)
        for i,(vi,wi) in enumerate(self.nz):
            out[vi]+=((self.hom[vi]@delta[i].T)[:,:3])*self.w[vi,wi,None]
        return out
    def go(self,t,rig,bundle):
        p=self.pose(t); bundle.write_text(canon({"source":self.doc["source"],"pose":p}))
        ev=json.loads(subprocess.check_output([str(rig),"eval",str(bundle)],text=True,timeout=10))
        assert ev["accepted"] and ev["source_revision"]==self.doc["source_revision"]
        by={f["id"]:f for f in ev["frames"]}
        assert set(by)==set(self.names)
        v=self.skin_delta(np.array([mat(by[i]["delta"]) for i in self.names]))
        err=maximum(v,self.skin(self.exact(t)))
        assert err<1e-8,err
        return ev,v,err

def density(path,out):
    summary=[]; all_rows=[]
    for name in NAMES:
        m=Model(path,name)
        refs={t:m.skin(m.exact(t)) for t in TIMES}
        rows=[]
        for k in DENSITIES:
            t0=time.perf_counter()
            keys=np.array([m.exact(t) for t in np.linspace(0,2,2*k+1)])
            for i in range(1,len(keys)):
                neg=np.einsum("ij,ij->i",keys[i-1],keys[i])<0; keys[i,neg]*=-1
            r=[]
            for t in TIMES:
                i=min(int(t*k),2*k-1); u=t*k-i
                q=(1-u)*keys[i]+u*keys[i+1]; q/=np.linalg.norm(q,axis=1)[:,None]
                error=np.linalg.norm(m.skin(q)-refs[t],axis=1)
                r.append({"donor":name,"keys":len(keys),"time":t,"split":trial_label(t),"max_error_m":float(error.max()),"rms_error_m":float(np.sqrt(np.mean(error**2)))})
            all_rows.extend(r)
            rows.append({"keys":len(keys),"intervals_per_second":k,"calibration_max_m":max(x["max_error_m"] for x in r if x["split"]=="calibration"),"holdout_max_m":max(x["max_error_m"] for x in r if x["split"]=="holdout"),"wall_s":time.perf_counter()-t0})
        selected=next((x for x in rows if x["calibration_max_m"]<=GATE),None)
        summary.append({"donor":name,"baseline_go_max_m":m.baseline,"rows":rows,"selected_keys":selected["keys"] if selected else None,"selected_holdout_pass":selected["holdout_max_m"]<=GATE if selected else False})
    assert len(all_rows)==620 and len({(r["donor"],r["keys"],r["time"]) for r in all_rows})==620
    receipt={"scope":"actual archived geometry, all weights, local rotations and independent FK; numerical model, not Blender or general continuous certificate","gate_m":GATE,"times":TIMES,"prior_times_included":[t for t in TIMES if t in [i/4 for i in range(9)]],"holdout_count_each":32,"calibration_count_each":30,"vertex_comparisons":620*13380,"summary":summary}
    (out/"observations.json").write_text(canon(all_rows));(out/"receipt.json").write_text(canon(receipt))
    print("SOURCE DENSITY",canon(receipt))

def references(path,out,rig):
    for name in NAMES:
        m=Model(path,name); dst=out/name;dst.mkdir(exist_ok=True,parents=True)
        frames=[]; arrays=[]; maxerr=0.
        with tempfile.TemporaryDirectory() as tmp:
            bundle=Path(tmp)/"bundle.json"
            for t in TIMES:
                ev,v,err=m.go(t,rig,bundle); maxerr=max(maxerr,err)
                frames.append({"time":t,"manifest":ev});arrays.append(v)
        np.savez_compressed(dst/"reference.npz",times=TIMES,vertices=np.array(arrays))
        (dst/"frames.json").write_text(canon(frames))
        (dst/"reference-receipt.json").write_text(canon({"donor":name,"max_go_vs_independent_fk_m":maxerr,"prior_go_replay_max_m":m.baseline,"source_revision":m.doc["source_revision"],"interior_times":62,"novel_times":56,"holdout_times":32}))
        print("GO REFERENCE",name,maxerr,m.baseline)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("density","reference"));p.add_argument("source",type=Path);p.add_argument("output",type=Path);p.add_argument("--rig",type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    if a.mode=="density": density(a.source,a.output)
    else:
        assert a.rig is not None
        references(a.source,a.output,a.rig)
if __name__=="__main__": main()
