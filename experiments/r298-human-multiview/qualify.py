"""Two calibrated views of labeled synthetic observations from actual posed GLBs.
Freeze inverse result before reading held camera or source-truth validation.
No detector, anatomical acceptance or actual-human video reconstruction claim.
"""
import argparse, hashlib, importlib.util, json, math, pathlib, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PIN="b974383ffb0ebd5e9979c21b719f154aec09ed0d"
W,H=720,640
JOINTS=["spine01","spine04"]+[n+"."+s for s in ("L","R") for n in ("upperarm01","lowerarm01","wrist","finger3-1","upperleg01","lowerleg01","foot")]
LINKS=[("spine01","spine04")]+[(a+"."+s,b+"."+s) for s in ("L","R") for a,b in (("upperarm01","lowerarm01"),("lowerarm01","wrist"),("wrist","finger3-1"),("upperleg01","lowerleg01"),("lowerleg01","foot"))]
PHASES=[i/16 for i in range(1,16,2)]
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,d):p.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def norm(v):
    n=np.linalg.norm(v);assert n>1e-10
    return v/n
def camera(center,span,degrees):
    a=math.radians(degrees);C=center+np.array([math.sin(a),.14,math.cos(a)])*2.5*span
    forward=norm(center-C);right=norm(np.cross(forward,[0,1,0]));down=np.cross(forward,right)
    R=np.stack([right,down,forward]);K=np.array([[850.,0,W/2],[0,850.,H/2],[0,0,1.]])
    return K@np.column_stack([R,-R@C]),C,R
def project(P,xyz):
    p=np.column_stack([xyz,np.ones(len(xyz))])@P.T
    assert np.all(p[:,2]>0) and np.isfinite(p).all()
    return p[:,:2]/p[:,2:3],p[:,2]
def triangulate(P,Q,a,b):
    if a is None or b is None:return None
    a,b=np.asarray(a,float),np.asarray(b,float)
    if a.shape!=(2,) or b.shape!=(2,) or not np.isfinite([a,b]).all():return None
    # DLT, with explicit near-degenerate ray and camera checks.
    if np.linalg.norm(P-Q)<1e-9:return None
    M=np.array([a[0]*P[2]-P[0],a[1]*P[2]-P[1],b[0]*Q[2]-Q[0],b[1]*Q[2]-Q[1]])
    M=M/np.maximum(np.linalg.norm(M[:,:3],axis=1,keepdims=True),1e-12)
    _,s,V=np.linalg.svd(M)
    if s[-2]<.02 or abs(V[-1,3])<1e-8:return None
    xyz=V[-1,:3]/V[-1,3]
    if not np.isfinite(xyz).all():return None
    if (P@np.r_[xyz,1])[2]<=0 or (Q@np.r_[xyz,1])[2]<=0:return None
    return xyz
def angle(a,b):return float(np.degrees(np.arccos(np.clip(norm(a)@norm(b),-1,1))))
def metrics(j):
    D=dict(zip(JOINTS,j));ans={}
    for s in ("L","R"):
        x=lambda n:D[n+"."+s]
        ans["wrist_axis_"+s]=angle(x("wrist")-x("lowerarm01"),x("finger3-1")-x("wrist"))
        ans["elbow_axis_"+s]=angle(x("upperarm01")-x("lowerarm01"),x("wrist")-x("lowerarm01"))
        ans["upperarm_spine_"+s]=angle(x("lowerarm01")-x("upperarm01"),D["spine01"]-D["spine04"])
    return ans
def panel(model,xyz,joints,estimated,P,R,label):
    xy,z=project(P,xyz);j,_=project(P,joints);e,_=project(P,estimated)
    # Actual source triangles, depth-sorted diagnostic raster (not visibility truth).
    t=model.tri;tri=xyz[t];n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    n=n/np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-12)
    shade=np.clip(.62+.38*(n@norm(np.array([-.5,.8,1.]))),.28,1)
    im=Image.new("RGB",(W,H),"#15232f");d=ImageDraw.Draw(im)
    for i in np.argsort(-z[t].mean(1)):
        col=tuple((np.array([156,180,194])*shade[i]).astype(int))
        d.polygon([tuple(x) for x in xy[t[i]]],fill=col)
    ids={k:i for i,k in enumerate(JOINTS)}
    for a,b in LINKS:
        i,k=ids[a],ids[b]
        d.line([tuple(j[i]),tuple(j[k])],fill="#56e6b8",width=2)
        d.line([tuple(e[i]),tuple(e[k])],fill="#ffd166",width=1)
    for x,y in j:d.ellipse((x-3,y-3,x+3,y+3),outline="#56e6b8",width=2)
    for x,y in e:d.line((x-5,y,x+5,y),fill="#ffd166",width=2);d.line((x,y-5,x,y+5),fill="#ffd166",width=2)
    font=ImageFont.truetype("DejaVuSans.ttf",18);small=ImageFont.truetype("DejaVuSans.ttf",13)
    d.rectangle((0,0,W,58),fill="#15232f");d.text((12,8),label,font=font,fill="white");d.text((12,35),"Green source joint • amber reconstructed • X-ray overlay, not detector",font=small,fill="#dbe5ea")
    return im

def main(donor,inputs,sex,out,head):
    out.mkdir(parents=True,exist_ok=False)
    spec=importlib.util.spec_from_file_location("r295",donor/"gallery/build_current_review.py")
    b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
    from audit import Model
    from triangle_holdout import FIXTURES
    from solve import patch
    catalog=json.loads((donor/"site/review/catalog.json").read_bytes())
    reports=[];panels=[]
    for entry in catalog["entries"]:
        if entry["sex"]!=sex:continue
        name=entry["id"];key=sex+"-"+entry["stage"]
        original_path=inputs/(key+"-adult-reference-organs.glb");original=Model(original_path.read_bytes())
        src,frozen_sha,offsets=FIXTURES[key];assert original.hash==src
        m=Model(original.derive(offsets)[0]);assert m.hash==frozen_sha
        if name=="female25":m=Model(patch(m,"squatting",2,0)[0])
        if name=="female75":
            prior=Model(patch(Model(patch(m,"walking",2,3)[0]),"jogging",2,3)[0])
            assert prior.hash==b.r294.r293.R291_SHA;m=Model(b.r294.r293.derive(prior,2,3,1)[0])
        assert m.hash==entry["sha256"] and len(m.raw)==entry["bytes"] and np.array_equal(m.p,original.p) and np.array_equal(m.tri,original.tri)
        model_path=out/(name+".glb");model_path.write_bytes(m.raw)
        assert all(k in m.n for k in JOINTS),set(JOINTS)-set(m.n)
        clip=entry["default_clip"];xyz0,_=m.pose(clip,0)
        lo,hi=xyz0.min(0),xyz0.max(0);center=(lo+hi)/2;span=max(hi-lo)
        cams=[camera(center,span,a) for a in (-38,42,95)]
        P,Q,T=[x[0] for x in cams]
        fit_observations=[];held=[];truth=[];poses=[]
        rng=np.random.default_rng(298)
        for phase in PHASES:
            posed,world=m.pose(clip,phase);j=world[[m.n[k] for k in JOINTS],:3,3]
            a,_=project(P,j);c,_=project(Q,j);t,_=project(T,j)
            # Calibrated labeled point observations with quarter-pixel quantization.
            aa=np.round(a*4)/4;cc=np.round(c*4)/4
            fit_observations.append({"phase":phase,"view_a":aa.tolist(),"view_b":cc.tolist(),
                "noisy_a":(aa+rng.uniform(-1,1,aa.shape)).tolist(),"noisy_b":(cc+rng.uniform(-1,1,cc.shape)).tolist()})
            held.append(t.tolist());truth.append(j.tolist());poses.append(posed)
        obs={"source_sha256":m.hash,"clip":clip,"joint_names":JOINTS,"phases":PHASES,"camera_fit":[P.tolist(),Q.tolist()],"observations":fit_observations}
        write(out/(name+"-observed.json"),obs)
        # Reload observed inputs; no held-view or truth values participate in inverse solve.
        obs=json.loads((out/(name+"-observed.json")).read_bytes());p,q=map(np.asarray,obs["camera_fit"])
        reconstructed=[]
        for row in obs["observations"]:
            modes={}
            for tag,keys in (("clean",("view_a","view_b")),("noisy",("noisy_a","noisy_b"))):
                pts=[triangulate(p,q,a,c) for a,c in zip(row[keys[0]],row[keys[1]])]
                assert all(v is not None for v in pts)
                modes[tag]=np.stack(pts).tolist()
            # Inference must abstain on missing and degenerate views.
            assert triangulate(p,q,row["view_a"][0],None) is None
            assert triangulate(p,p,row["view_a"][0],row["view_a"][0]) is None
            reconstructed.append({"phase":row["phase"],**modes})
        path=out/(name+"-reconstructed.json");write(path,{"source_sha256":m.hash,"fit_source_sha256":sha((out/(name+"-observed.json")).read_bytes()),"positions":reconstructed})
        frozen=sha(path.read_bytes());rec=json.loads(path.read_bytes());assert sha(path.read_bytes())==frozen
        # Only after immutable candidate readback expose the held third view and original joints.
        write(out/(name+"-held-reference.json"),{"camera":T.tolist(),"views":held,"source_joint_positions":truth})
        mode_metrics={};angle_source=[];angle_error=[]
        for tag in ("clean","noisy"):
            spatial=[];reproj=[]
            for i,row in enumerate(rec["positions"]):
                est=np.array(row[tag]);ref=np.array(truth[i])
                uv,_=project(T,est);spatial.extend(np.linalg.norm(est-ref,axis=1));reproj.extend(np.linalg.norm(uv-np.array(held[i]),axis=1))
                if tag=="clean":
                    a=metrics(ref);c=metrics(est);angle_source.append(a);angle_error.append(max(abs(a[k]-c[k]) for k in a))
            mode_metrics[tag]={"max_3d_mm":float(max(spatial)*1000),"mean_3d_mm":float(np.mean(spatial)*1000),"held_camera_max_px":float(max(reproj)),"held_camera_mean_px":float(np.mean(reproj))}
        assert mode_metrics["clean"]["max_3d_mm"]<6 and mode_metrics["clean"]["held_camera_max_px"]<1.5,mode_metrics
        assert mode_metrics["noisy"]["max_3d_mm"]<35 and mode_metrics["noisy"]["held_camera_max_px"]<6,mode_metrics
        # Mismatched wrist correspondences: use the held camera as a validation gate, not a fitter.
        r=obs["observations"][0];a=np.asarray(r["view_a"]);c=np.asarray(r["view_b"]);i,j=JOINTS.index("wrist.L"),JOINTS.index("wrist.R")
        c[[i,j]]=c[[j,i]]
        wrong=triangulate(P,Q,a[i],c[i])
        rejected=wrong is None or np.linalg.norm(project(T,wrong[None,:])[0][0]-np.array(held[0][i]))>6
        assert rejected,"mismatched left/right wrist passed held camera"
        k=3;est=np.array(rec["positions"][k]["clean"]);ref=np.array(truth[k])
        panels.append([panel(m,poses[k],ref,est,camera_data[0],camera_data[2],name+" | "+clip+" | "+label) for camera_data,label in zip(cams,("Fit A","Fit B","Held C"))])
        row={"model":name,"clip":clip,"source_sha256":m.hash,"vertices":len(m.p),"triangles":len(m.tri),"frames":len(PHASES),"labeled_joints":len(JOINTS),"fit_views":2,"held_views":1,"measurements":mode_metrics,"max_sampled_source_axis_angles_deg":{k:max(x[k] for x in angle_source) for k in angle_source[0]},"max_clean_axis_recovery_error_deg":max(angle_error),"reconstructed_sha256":frozen,"controls":{"missing_view":"ABSTAIN","coincident_view":"ABSTAIN","left_right_mismatch":"REJECTED_BY_HELD_VIEW"},"anatomical_acceptance":"HELD"}
        reports.append(row);print("R298_HUMAN_INVERSE",json.dumps(row,sort_keys=True),flush=True)
    assert len(reports)==2
    sheet=Image.new("RGB",(W*3,H*2))
    for i,row in enumerate(panels):
        for j,img in enumerate(row):sheet.paste(img,(W*j,H*i))
    sheet.save(out/"multiview-review.png")
    write(out/"receipt.json",{"schema":"oneirifact.human-multiview-inverse/v1","source_commit":head,"pinned_donor":PIN,"status":"PASS_CALIBRATED_SYNTHETIC_LABELED_RIG_ONLY","models":reports,"review_png_sha256":sha((out/"multiview-review.png").read_bytes()),"limits":["2D observations are generated from known source joint centers, not detected from human imagery.","Calibrated held-camera and post-freeze source comparison; all views share source geometry.","X-ray overlay does not prove visible landmark tracking.","Sampled axis proxies not clinical ROM, anatomy, motion correction, or real camera generalization."]})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("donor",type=pathlib.Path);p.add_argument("inputs",type=pathlib.Path);p.add_argument("sex",choices=["male","female"]);p.add_argument("out",type=pathlib.Path);p.add_argument("head");a=p.parse_args();main(a.donor.resolve(),a.inputs,a.sex,a.out,a.head)
