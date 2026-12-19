"""Actual donor CT pose schedule holdout; no clinical/contact claim."""
import os,json,sys,math,hashlib,zipfile,io,urllib.request,urllib.parse
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares
import trimesh
sys.path.insert(0,str(Path(os.environ["DONOR_SCRIPT"]).parent));import leg
P=Path("evidence");P.mkdir(exist_ok=True)
PIN="6ebcae2937da21450e7f536ceb92d91e96a422862e80320476e7c1d6ef08ee27";REV="9cdfccfc74a42ea657c2adf055513e6371239f49";REPO="BoneHub/visible-human-3d-models"
TRAIN=[-30,-20,-10,10,20,30];TEST=[-25,-15,-5,0,5,15,25]
METHODS=["hinge","linear","linear_half","cubic","pose_fit_comparator"]
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def fetch(url,cap):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Oneirifact bounded public source qualification"}),timeout=90) as r:b=r.read(cap+1)
    if len(b)>cap:raise ValueError("source size cap")
    return b
def female(z,inventory):
    meshes={};ids=[]
    for n in ["FEMUR_LEFT","TIBIA_LEFT","FEMUR_RIGHT","TIBIA_RIGHT"]:
        rec=next(x for x in inventory if x["id"].endswith("_"+n));meshes[n]=leg.load(z,rec);ids.append(dict(name=n,id=rec["id"],sha256=rec["sha256"],triangles=rec["triangles"]))
    return meshes,ids
def male():
    info=json.loads(fetch(f"https://huggingface.co/api/datasets/{REPO}/revision/{REV}?blobs=true",12<<20))
    assert info["sha"]==REV and info.get("cardData",{}).get("license")=="cc-by-4.0","pinned license/revision unresolved"
    found={}
    for n in ["FEMUR_LEFT","TIBIA_LEFT","FEMUR_RIGHT","TIBIA_RIGHT"]:
        matches=[x for x in info["siblings"] if "/01_Male/" in x["rfilename"] and Path(x["rfilename"]).stem.upper()==n and "/CT/Mesh/" in x["rfilename"]]
        assert len(matches)==1,f"unique pinned male CT mesh absent {n}"
        row=matches[0];digest=(row.get("lfs") or {}).get("sha256")
        assert isinstance(digest,str) and len(digest)==64,f"missing exact LFS sha {n}"
        raw=fetch(f"https://huggingface.co/datasets/{REPO}/resolve/{REV}/"+urllib.parse.quote(row["rfilename"],safe="/"),48<<20);assert sha(raw)==digest
        mesh=trimesh.load(io.BytesIO(raw),file_type="stl",force="mesh",process=False);mesh.vertices*=.001;mesh.merge_vertices()
        assert len(mesh.faces)>100 and np.isfinite(mesh.vertices).all() and .15<max(mesh.extents)<.8,"unexpected male source extent"
        found[n]=(mesh,dict(name=n,path=row["rfilename"],sha256=digest,triangles=len(mesh.faces),bytes=len(raw)))
    return {n:m for n,(m,i) in found.items()},[i for m,i in found.values()]
def setup(meshes,side):
    f=meshes["FEMUR_"+side];t=meshes["TIBIA_"+side];v=np.array(f.vertices);tv=np.array(t.vertices);tree=cKDTree(tv)
    bot=v[v[:,2]<v[:,2].min()+.045];mid=np.median(bot[:,0]);dist=tree.query(bot)[0]
    patches=[bot[(bot[:,0]<mid-.004)&(dist<.008)],bot[(bot[:,0]>mid+.004)&(dist<.008)]]
    tr=[];te=[];cs=[];cuts=[]
    for p in patches:
        assert len(p)>200,"insufficient contact-proximity vertices";cut=float(np.quantile(p[:,1],.25));a=p[p[:,1]>=cut];b=p[p[:,1]<cut]
        assert len(a)>100 and len(b)>100 and a[:,1].min()>=cut and b[:,1].max()<cut
        cs.append(leg.sphere(a)[:3]);cuts.append(cut);tr.append(a[::max(1,math.ceil(len(a)/750))]);te.append(b[::max(1,math.ceil(len(b)/350))])
    c=(cs[0]+cs[1])/2;u=cs[1]-cs[0];u/=np.linalg.norm(u)
    e=np.cross(u,[0,0,1] if abs(u[2])<.9 else [0,1,0]);e/=np.linalg.norm(e);g=np.cross(u,e)
    return f,t,tree,tv,np.concatenate(tr),np.concatenate(te),c,u,np.column_stack([e,g]),cuts
def experiment(donor,meshes,ids):
    rows=[];samples=[];exports=[]
    for side in ["LEFT","RIGHT"]:
        fem,tib,tree,tv,tr,te,c,u,A,cuts=setup(meshes,side);rt=tree.query(tr)[0];re=tree.query(te)[0]
        def rot(deg):return Rotation.from_rotvec(u*np.radians(deg)).as_matrix()
        def opt(deg):
            q=(tr-c)@rot(deg).T+c
            f=lambda p:tree.query(q+A@p)[0]-rt
            x=least_squares(f,[0.,0.],bounds=(-.005,.005),loss="soft_l1",f_scale=.001,max_nfev=40)
            return x.x,bool(x.success)
        fitted=[opt(a) for a in TRAIN];x=np.array(TRAIN)/30.;y=np.array([a for a,ok in fitted])
        lin=np.linalg.lstsq(x[:,None],y,rcond=None)[0];cub=np.linalg.lstsq(np.column_stack([x,x*x,x*x*x]),y,rcond=None)[0]
        sample=dict(donor=donor,side=side,source_ids=ids,center=c.tolist(),axis=u.tolist(),plane=A.tolist(),cuts=cuts,train_points=len(tr),test_points=te.tolist(),test_rest_distance=re.tolist(),train_sha256=sha(tr.astype("<f8").tobytes()),training_shifts=y.tolist(),training_success=[ok for a,ok in fitted],linear=lin.tolist(),cubic=cub.tolist())
        samples.append(sample)
        for deg in TEST:
            R=rot(deg);q0=deg/30.;poses={"hinge":np.zeros(2),"linear":np.clip(np.array([q0])@lin,-.005,.005),"linear_half":.5*np.clip(np.array([q0])@lin,-.005,.005),"cubic":np.clip(np.array([q0,q0*q0,q0*q0*q0])@cub,-.005,.005)}
            poses["pose_fit_comparator"]=opt(deg)[0] if deg else np.zeros(2)
            for m,p in poses.items():
                shift=A@p;q=(te-c)@R.T+c+shift;dt,idx=tree.query(q);err=dt-re
                rows.append(dict(donor=donor,side=side,angle=deg,method=m,rotation=R.tolist(),shift=shift.tolist(),plane_coeff=p.tolist(),moved=q.tolist(),nearest=tv[idx].tolist(),distance=dt.tolist(),rms_mm=float(np.sqrt(np.mean(err*err))*1000),p95_mm=float(np.quantile(abs(err),.95)*1000),status="HELD_PROXY_ONLY",angle_is_holdout=m!="pose_fit_comparator"))
                if donor=="female" and side=="LEFT" and deg==25 and m in ["hinge","linear","cubic"]:
                    f=fem.copy();f.vertices=(np.array(fem.vertices)-c)@R.T+c+shift
                    sc=trimesh.Scene();sc.add_geometry(f,node_name="femur_"+m);sc.add_geometry(tib,node_name="tibia_static");name=f"{m}-25deg.glb";raw=sc.export(file_type="glb");(P/name).write_bytes(raw)
                    exports.append(dict(name=name,sha256=sha(raw),triangles=len(f.faces)+len(tib.faces)))
    return rows,samples,exports
def main():
    d=dict(schema="ct-pose-schedule/v1",source_sha=os.environ["SOURCE_REVISION"],female_archive_sha256=PIN,male_revision=REV,train_angles=TRAIN,holdout_angles=TEST,methods=METHODS,scope="two spatial patch sets and unseen angles of same-donor geometry; separate male acquisition if rights/hash verified; no physiological contact or population claim")
    (P/"design.json").write_text(canon(d));src=Path(sys.argv[1]);assert sha(src.read_bytes())==PIN
    z=zipfile.ZipFile(src);inventory=json.loads(z.read("receipt.json"))["inventory"];fm,fi=female(z,inventory);rows,samples,exports=experiment("female",fm,fi);donors=[dict(donor="female",state="EXECUTED",ids=fi)]
    try:
        mm,mi=male();a,b,c=experiment("male",mm,mi);rows+=a;samples+=b;exports+=c;donors.append(dict(donor="male",state="EXECUTED",ids=mi))
    except Exception as e:donors.append(dict(donor="male",state="HELD_SOURCE_OR_GEOMETRY",reason=str(e)[:350],error=type(e).__name__))
    summary=[]
    for donor in sorted(set(x["donor"] for x in rows)):
        for m in METHODS:
            a=[x for x in rows if x["donor"]==donor and x["method"]==m and x["angle"]!=0]
            summary.append(dict(donor=donor,method=m,n=len(a),median_mm=float(np.median([x["rms_mm"] for x in a])),worst_mm=max(x["rms_mm"] for x in a),max_slide_mm=max(float(np.linalg.norm(x["shift"])*1000) for x in a)))
    (P/"observations.json").write_text(canon(rows));(P/"samples.json").write_text(canon(samples));(P/"donors.json").write_text(canon(donors))
    (P/"ATTRIBUTION.txt").write_bytes(z.read("ATTRIBUTION.txt")+f"\nR4 source-bound geometry proxy, male candidate separate pinned BoneHub revision {REV}; no donor fusion or clinical claim.\n".encode())
    # Actual source-point projection, explicit legend and shared scale for holdout pose.
    pick=[x for x in rows if x["donor"]=="female" and x["side"]=="LEFT" and x["angle"]==25 and x["method"] in ["hinge","linear","cubic"]]
    s=next(x for x in samples if x["donor"]=="female" and x["side"]=="LEFT");p=np.array(s["test_points"]);a=np.concatenate([p]+[np.array(x["moved"]) for x in pick]+[np.array(x["nearest"]) for x in pick]);lo=a[:,[1,2]].min(0);hi=a[:,[1,2]].max(0);sc=285/max(hi-lo)
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="450" viewBox="0 0 1000 450"><rect width="1000" height="450" fill="white"/><text x="15" y="24" font-size="16">Actual female CT source points — unseen 25 degree pose (not physiological)</text><text x="15" y="45" font-size="12" fill="#334155">Blue: rest femur samples; orange: moved samples; gray: nearest tibial vertices; same scale, no depth</text>']
    for k,x in enumerate(pick):
        for data,color in [(np.array(x["nearest"]),"#9ca3af"),(p,"#2563eb"),(np.array(x["moved"]),"#c2410c")]:
            for z0 in data[::2]:svg.append(f'<circle cx="{25+325*k+(z0[1]-lo[0])*sc:.2f}" cy="{380-(z0[2]-lo[1])*sc:.2f}" r="1.3" fill="{color}" opacity=".65"/>')
        svg.append(f'<text x="{25+325*k}" y="412" font-size="13">{x["method"]}: RMS {x["rms_mm"]:.3f} mm</text>')
    svg.append("</svg>");(P/"review.svg").write_text("\n".join(svg))
    receipt=dict(source_sha=os.environ["SOURCE_REVISION"],cell="ct",rows=len(rows),donors=donors,summary=summary,exports=exports,scope=d["scope"],status="HOLD_ANATOMICAL_JOINT_ADMISSION")
    for n in ["design","observations","samples","donors"]:receipt[n+"_sha256"]=sha((P/(n+".json")).read_bytes())
    (P/"receipt.json").write_text(canon(receipt));print("RECEIPT",canon(receipt))
if __name__=="__main__":main()
