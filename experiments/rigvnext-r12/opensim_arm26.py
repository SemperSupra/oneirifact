"""Transient official OpenSim Arm26 native geometry-path and history witness."""
import argparse, hashlib, itertools, json, math, tempfile, time
from pathlib import Path
import xml.etree.ElementTree as ET
import importlib.metadata
import numpy as np
import opensim as osim
BLOB="2ff458149668bb2f0de24572f80658f8dd9db1d9"
REV="d9b05d470b1a481c222372c85b75772faf8f7792"
COORDS=("r_shoulder_elev","r_elbow_flex")
MUSCLES=("TRIlong","TRIlat","TRImed","BIClong","BICshort","BRA")
POSES=list(itertools.product((-30,0,45,90),(10,35,60,90,120)))
H=(.001,.0001)
L_GATE=1e-7
M_GATE=1e-4
def sha(x):return hashlib.sha256(x).hexdigest()
def blob(x):return hashlib.sha1(("blob "+str(len(x))+"\0").encode()+x).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def vector(v):
    try:return [float(v[i]) for i in range(3)]
    except (TypeError,AttributeError):return [float(v.get(i)) for i in range(3)]
def inventory(path):
    raw=path.read_bytes();assert blob(raw)==BLOB
    root=ET.fromstring(raw);model=root.find("Model");assert model is not None
    credits=model.findtext("credits");assert "Creative Commons (CCBY 3.0)" in credits
    muscles={m.attrib["name"]:m for m in model.findall("./ForceSet/objects/*") if m.find("GeometryPath") is not None}
    assert set(muscles)==set(MUSCLES)
    attach={};wr=[]
    for name,m in muscles.items():
        pts=m.findall("./GeometryPath/PathPointSet/objects/*")
        assert pts and all(p.tag=="PathPoint" for p in pts)
        attach[name]=[dict(name=p.attrib["name"],frame=p.findtext("socket_parent_frame"),local_m=list(map(float,p.findtext("location").split()))) for p in pts]
        wr.extend(dict(muscle=name,name=w.attrib["name"],object=w.findtext("wrap_object"),method=w.findtext("method"),range=w.findtext("range")) for w in m.findall("./GeometryPath/PathWrapSet/objects/PathWrap"))
    objects=[]
    for body in model.findall("./BodySet/objects/Body"):
        for w in body.findall("./WrapObjectSet/objects/*"):
            objects.append(dict(body=body.attrib["name"],type=w.tag,name=w.attrib["name"],active=w.findtext("active"),quadrant=w.findtext("quadrant"),radius=w.findtext("radius"),length=w.findtext("length"),dimensions=w.findtext("dimensions"),translation=w.findtext("translation"),rotation=w.findtext("xyz_body_rotation")))
    assert len(objects)==4 and all(o["active"].lower()=="true" for o in objects)
    assert sum(map(len,attach.values()))==32
    inv=dict(source_revision=REV,git_blob=BLOB,sha256=sha(raw),credits=credits,publications=model.findtext("publications"),model=model.attrib["name"],attachment_points=attach,wrap_objects=objects,wrap_references=wr,coordinates=[dict(name=x.attrib["name"],range_rad=x.findtext("range")) for x in model.findall(".//Coordinate")],mesh_policy="No display mesh files fetched or exported. Native geometry-path calculation only.")
    return raw,root,inv
def make_disabled(root,path):
    n=0
    for p in root.findall(".//WrapObjectSet/objects/*/active"):
        assert p.text.lower()=="true";p.text="false";n+=1
    assert n==4;ET.ElementTree(root).write(path,encoding="utf-8",xml_declaration=True)
class Runner:
    def __init__(self,path,inventory):
        self.model=osim.Model(str(path));self.model.setUseVisualizer(False)
        self.state=self.model.initSystem()
        self.coordinates=[self.model.getCoordinateSet().get(n) for n in COORDS]
        self.muscles=[self.model.getMuscles().get(n) for n in MUSCLES]
        self.paths=[m.getGeometryPath() for m in self.muscles]
        self.inv=inventory
    def pose(self,q):
        for c,x in zip(self.coordinates,q):
            assert c.getRangeMin()<=x<=c.getRangeMax()
            c.setValue(self.state,float(x),False)
        self.model.realizePosition(self.state)
        assert max(abs(c.getValue(self.state)-x) for c,x in zip(self.coordinates,q))<1e-10
    def lengths(self):
        a=np.array([p.getLength(self.state) for p in self.paths])
        assert np.isfinite(a).all() and (a>0).all()
        return a
    def moment(self):
        a=np.array([[m.computeMomentArm(self.state,c) for c in self.coordinates] for m in self.muscles])
        assert np.isfinite(a).all()
        return a
    def geometry(self):
        result=[]
        for name,path in zip(MUSCLES,self.paths):
            points=[]
            for p in self.inv["attachment_points"][name]:
                # All 32 authored points are fixed to named body frames.
                frame=p["frame"];assert frame.startswith("/bodyset/")
                b=self.model.getBodySet().get(frame.rsplit("/",1)[1])
                v=osim.Vec3(*p["local_m"])
                world=vector(b.findStationLocationInGround(self.state,v))
                assert all(map(math.isfinite,world))
                points.append(dict(name=p["name"],frame=frame,world_m=world))
            poly=sum(math.dist(a["world_m"],b["world_m"]) for a,b in zip(points,points[1:]))
            try:
                cur=path.getCurrentPath(self.state)
                count=int(cur.getSize())
                # SWIG may expose only the count; preserve unsupported point access.
                try:
                    pathpoints=[]
                    for i in range(count):
                        v=cur.get(i);pathpoints.append(dict(name=v.getName(),type=v.getConcreteClassName(),world_m=vector(v.getLocationInGround(self.state))))
                    if not all(math.isfinite(x) for v in pathpoints for x in v["world_m"]):raise ValueError("nonfinite path")
                    current=dict(status="POINTS",count=count,points=pathpoints)
                except Exception as e:current=dict(status="COUNT_ONLY",count=count,reason=type(e).__name__)
            except Exception as e:current=dict(status="UNSUPPORTED",reason=type(e).__name__)
            result.append(dict(muscle=name,authored_points=points,authored_polyline_m=poly,current=current))
        return result
    def capture(self,q):
        self.pose(q)
        lengths=self.lengths();mom=self.moment();geom=self.geometry()
        # The moment-arm API may update internal wrapping cache; record any change.
        after=self.lengths()
        return lengths,mom,geom,float(np.max(abs(after-lengths)))
def main():
    a=argparse.ArgumentParser();a.add_argument("model",type=Path);a.add_argument("output",type=Path);args=a.parse_args();out=args.output;out.mkdir(parents=True,exist_ok=True)
    raw,root,inv=inventory(args.model)
    scans=[];fds=[]
    with tempfile.TemporaryDirectory() as tmp:
        disabled=Path(tmp)/"arm26-disabled.osim";make_disabled(root,disabled)
        inv["disabled_variant_sha256"]=sha(disabled.read_bytes())
        for variant,path in (("native_active",args.model),("wrap_disabled",disabled)):
            for mode in ("forward","reverse","fresh"):
                runner=None if mode=="fresh" else Runner(path,inv)
                seq=POSES if mode!="reverse" else list(reversed(POSES))
                for pair in seq:
                    r=Runner(path,inv) if runner is None else runner
                    q=np.radians(pair);lens,moms,geo,cache=r.capture(q)
                    for i,name in enumerate(MUSCLES):
                        g=geo[i];delta=float(lens[i]-g["authored_polyline_m"])
                        if variant=="wrap_disabled":assert abs(delta)<1e-8,(name,pair,delta)
                        scans.append(dict(variant=variant,history=mode,pose_deg=pair,muscle=name,length_m=float(lens[i]),moment_arms_m_per_rad=moms[i].tolist(),authored_polyline_delta_m=delta,post_moment_length_delta_max_m=cache,**{k:v for k,v in g.items() if k!="muscle"}))
            # Separate model instance per central pose; fixed perturbation order.
            for pair in POSES:
                r=Runner(path,inv);q=np.radians(pair);r.pose(q)
                center=r.lengths();moment=r.moment()
                for j,coord in enumerate(COORDS):
                    for h in H:
                        plus=q.copy();minus=q.copy();plus[j]+=h;minus[j]-=h
                        r.pose(q);r.lengths();r.pose(plus);lp=r.lengths()
                        r.pose(q);r.lengths();r.pose(minus);lm=r.lengths()
                        fd=-(lp-lm)/(2*h)
                        r.pose(q);reset=r.lengths()
                        for i,name in enumerate(MUSCLES):
                            fds.append(dict(variant=variant,pose_deg=pair,muscle=name,coordinate=coord,h_rad=h,length_plus_m=float(lp[i]),length_minus_m=float(lm[i]),native_moment_arm_m_per_rad=float(moment[i,j]),fd_m_per_rad=float(fd[i]),abs_error_m_per_rad=float(abs(fd[i]-moment[i,j])),reset_length_error_m=float(abs(reset[i]-center[i]))))
    assert args.model.read_bytes()==raw
    assert len(scans)==2*3*20*6 and len(fds)==2*20*6*2*2
    lookup={(r["variant"],r["history"],tuple(r["pose_deg"]),r["muscle"]):r for r in scans};assert len(lookup)==len(scans)
    history=[];wrap=[]
    for variant,pair,name in itertools.product(("native_active","wrap_disabled"),POSES,MUSCLES):
        f=lookup[variant,"fresh",pair,name]
        for mode in ("forward","reverse"):
            z=lookup[variant,mode,pair,name]
            history.append(dict(variant=variant,pose_deg=pair,muscle=name,history=mode,length_delta_m=abs(z["length_m"]-f["length_m"]),moment_delta_m_per_rad=max(abs(a-b) for a,b in zip(z["moment_arms_m_per_rad"],f["moment_arms_m_per_rad"]))))
    for pair,name in itertools.product(POSES,MUSCLES):
        ac=lookup["native_active","fresh",pair,name];off=lookup["wrap_disabled","fresh",pair,name]
        wrap.append(dict(pose_deg=pair,muscle=name,length_delta_m=ac["length_m"]-off["length_m"],moment_delta_m_per_rad=max(abs(a-b) for a,b in zip(ac["moment_arms_m_per_rad"],off["moment_arms_m_per_rad"])),active_count=ac["current"].get("count"),disabled_count=off["current"].get("count")))
    summary=[]
    for variant in ("native_active","wrap_disabled"):
        hist=[x for x in history if x["variant"]==variant];rr=[x for x in fds if x["variant"]==variant]
        sc=[x for x in scans if x["variant"]==variant]
        summary.append(dict(variant=variant,history_rows=len(hist),history_length_max_m=max(x["length_delta_m"] for x in hist),history_moment_max_m_per_rad=max(x["moment_delta_m_per_rad"] for x in hist),history_length_gate_fail=sum(x["length_delta_m"]>L_GATE for x in hist),history_moment_gate_fail=sum(x["moment_delta_m_per_rad"]>M_GATE for x in hist),derivative=[dict(h_rad=h,rows=sum(x["h_rad"]==h for x in rr),max_error_m_per_rad=max(x["abs_error_m_per_rad"] for x in rr if x["h_rad"]==h),fails=sum(x["h_rad"]==h and x["abs_error_m_per_rad"]>M_GATE for x in rr)) for h in H],reset_max_m=max(x["reset_length_error_m"] for x in rr),native_path_access={s:sum(x["current"]["status"]==s for x in sc) for s in sorted(set(x["current"]["status"] for x in sc))},max_post_moment_cache_delta_m=max(x["post_moment_length_delta_max_m"] for x in sc),max_authored_polyline_delta_m=max(abs(x["authored_polyline_delta_m"]) for x in sc)))
    rec=dict(scope="Actual public CC BY3 Arm26 musculoskeletal donor native OpenSim path and moment-arm calculation; transient wrap-disabled contrast. No meshes, dynamic integration, biological validation, force, collision clearance or clinical acceptance.",version=importlib.metadata.version("opensim"),source=inv,poses_deg=POSES,scan_rows=len(scans),history_rows=len(history),fd_rows=len(fds),history_length_gate_m=L_GATE,moment_gate_m_per_rad=M_GATE,summary=summary,wrap_delta_summary=dict(rows=len(wrap),nonzero_length_rows=sum(abs(x["length_delta_m"])>L_GATE for x in wrap),max_abs_length_delta_m=max(abs(x["length_delta_m"]) for x in wrap),max_moment_delta_m_per_rad=max(x["moment_delta_m_per_rad"] for x in wrap)))
    for n,obj in (("inventory",inv),("native-observations",scans),("derivatives",fds),("history",history),("wrap-comparison",wrap),("receipt",rec)):(out/(n+".json")).write_text(canon(obj))
    print("R12 OPENSIM",canon({k:v for k,v in rec.items() if k not in ("source","poses_deg")}))
if __name__=="__main__":main()
