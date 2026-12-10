"""Source-bound female CT geometric knee proxy. No claim of real knee kinematics."""
import hashlib,json,os,sys,math,zipfile,io,itertools,random
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares
import trimesh
sys.path.insert(0,str(Path(os.environ["DONOR_SCRIPT"]).parent))
import leg
P=Path("evidence");P.mkdir(exist_ok=True)
PIN="6ebcae2937da21450e7f536ceb92d91e96a422862e80320476e7c1d6ef08ee27"
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def load(z,r,name):
    x=next(v for v in r if v["id"].endswith("_"+name))
    return leg.load(z,x),dict(id=x["id"],sha256=x["sha256"],triangles=x["triangles"])
def capped_shift(R,center,train,tree,rest,axes,cap):
    # Two independent translations in plane orthogonal to the condylar axis.
    # Optimize training rest unsigned nearest-vertex distances; heldout never used.
    q=(train-center)@R.T+center
    def fun(t):
        return tree.query(q+axes@t)[0]-rest
    sol=least_squares(fun,[0.,0.],bounds=(-cap,cap),loss="soft_l1",f_scale=.001,max_nfev=40)
    return axes@sol.x,bool(sol.success),int(sol.nfev)
def main():
    src=Path(sys.argv[1]);assert sha(src.read_bytes())==PIN
    z=zipfile.ZipFile(src);r=json.loads(z.read("receipt.json"))["inventory"]
    # Fixed factors: two sides, +/- flexion, 10/20/30deg; same heldout points across candidates.
    design=dict(source_sha=os.environ["SOURCE_REVISION"],archive_sha256=PIN,donor_script_git_blob="8cbfed5e862305a33eddc3635822720dca3698b8",sides=["LEFT","RIGHT"],angles_deg=[-30,-20,-10,0,10,20,30],methods=["fixed_hinge","bounded_slide_2mm","bounded_slide_5mm"],seed=20261204,scope="same-donor unsigned sampled geometry preservation proxy only; not cartilage/contact/rolling or physiological flexion",holdout="contiguous lower Y quartile of each selected contact-proximity condylar patch; optimize only other 75%")
    (P/"design.json").write_text(canon(design));rows=[];sources=[];exported=[]
    for side in design["sides"]:
        fem,fi=load(z,r,"FEMUR_"+side);tib,ti=load(z,r,"TIBIA_"+side);sources.extend([fi,ti])
        v=np.asarray(fem.vertices);tv=np.asarray(tib.vertices);tree=cKDTree(tv)
        bot=v[v[:,2]<v[:,2].min()+.045];mid=np.median(bot[:,0]);dist=tree.query(bot)[0]
        patches=[bot[(bot[:,0]<mid-.004)&(dist<.008)],bot[(bot[:,0]>mid+.004)&(dist<.008)]]
        trains=[];tests=[];centers=[];cuts=[]
        for p in patches:
            cut=float(np.quantile(p[:,1],.25));a=p[p[:,1]>=cut];b=p[p[:,1]<cut]
            assert len(a)>100 and len(b)>100 and np.min(a[:,1])>=cut and np.max(b[:,1])<cut
            centers.append(leg.sphere(a)[:3]);cuts.append(cut)
            # Deterministic bounded sample, distinct train/test, same across candidates.
            trains.append(a[::max(1,math.ceil(len(a)/1000))]);tests.append(b[::max(1,math.ceil(len(b)/500))])
        train=np.concatenate(trains);test=np.concatenate(tests);c=(centers[0]+centers[1])/2;axis=centers[1]-centers[0];axis/=np.linalg.norm(axis)
        tmp=np.array([0.,0.,1.]) if abs(axis[2])<.9 else np.array([0.,1.,0.]);e=np.cross(axis,tmp);e/=np.linalg.norm(e);g=np.cross(axis,e);axes=np.column_stack([e,g])
        restTrain=tree.query(train)[0];restTest,restIdx=tree.query(test);restNear=tv[restIdx]
        sample=dict(side=side,source_femur=fi,source_tibia=ti,center_m=c.tolist(),axis=axis.tolist(),axes=axes.tolist(),cuts=cuts,train_count=len(train),test_count=len(test),train_points_sha256=sha(train.astype("<f8").tobytes()),test_points_sha256=sha(test.astype("<f8").tobytes()),test_points=test.tolist(),rest_nearest=restNear.tolist(),rest_dist_m=restTest.tolist())
        (P/(side.lower()+"-sample.json")).write_text(canon(sample))
        for deg in design["angles_deg"]:
            R=Rotation.from_rotvec(axis*np.radians(deg)).as_matrix()
            for method in design["methods"]:
                if method=="fixed_hinge":shift=np.zeros(3);success=True;nfev=0;cap=0.
                else:cap=.002 if method.endswith("2mm") else .005;shift,success,nfev=capped_shift(R,c,train,tree,restTrain,axes,cap)
                q=(test-c)@R.T+c+shift;dt,idx=tree.query(q);near=tv[idx];err=dt-restTest
                at=(train-c)@R.T+c+shift;trainerr=tree.query(at)[0]-restTrain
                row=dict(side=side,angle_deg=deg,method=method,rotation=R.tolist(),shift_m=shift.tolist(),shift_norm_mm=float(np.linalg.norm(shift)*1000),cap_per_axis_mm=cap*1000,optimizer_success=success,nfev=nfev,train_rms_mm=float(np.sqrt(np.mean(trainerr**2))*1000),heldout_rms_mm=float(np.sqrt(np.mean(err**2))*1000),heldout_p95_mm=float(np.quantile(abs(err),.95)*1000),heldout_moved=q.tolist(),heldout_nearest=near.tolist(),heldout_dist_m=dt.tolist(),anatomical_status="HELD_PROXY_ONLY")
                rows.append(row)
                if side=="LEFT" and deg==20 and method in ["fixed_hinge","bounded_slide_5mm"]:
                    posed=fem.copy();posed.vertices=(np.asarray(fem.vertices)-c)@R.T+c+shift
                    scene=trimesh.Scene();scene.add_geometry(posed,node_name="femur_"+method);scene.add_geometry(tib,node_name="tibia_static")
                    name=method+".glb";b=scene.export(file_type="glb");(P/name).write_bytes(b)
                    s=trimesh.load(io.BytesIO(b),file_type="glb",force="scene",process=False)
                    assert len(s.geometry)==2
                    exported.append(dict(name=name,sha256=sha(b),triangles=sum(len(m.faces) for m in s.geometry.values()),status="actual posed donor meshes; geometric proxy"))
        # Actual source-derived projection, no generative stand-in.
        if side=="LEFT":
            pick=[r for r in rows if r["side"]==side and r["angle_deg"]==20]
            allp=np.concatenate([test,restNear]+[np.array(r["heldout_moved"]) for r in pick])
            lo=allp[:,[1,2]].min(0);hi=allp[:,[1,2]].max(0);scale=300/max(hi-lo)
            svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420"><rect width="1000" height="420" fill="white"/><text x="15" y="25" font-size="16">Actual female CT source points — left knee, 20 degree geometric proxy</text>']
            for k,rw in enumerate(pick):
                x0=20+325*k;y0=360
                svg.append(f'<text x="{x0}" y="405" font-size="12">{rw["method"]} RMS {rw["heldout_rms_mm"]:.3f} mm</text>')
                for a,color in [(restNear,"#a3a3a3"),(test,"#2563eb"),(np.array(rw["heldout_moved"]),"#b45309")]:
                    for w in a[::2]:
                        x=x0+(w[1]-lo[0])*scale;y=y0-(w[2]-lo[1])*scale
                        svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="1.25" fill="{color}" opacity=".65"/>')
            svg.append('</svg>');(P/"knee-comparison.svg").write_text("\n".join(svg))
    (P/"observations.json").write_text(canon(rows));(P/"ATTRIBUTION.txt").write_bytes(z.read("ATTRIBUTION.txt")+b"\nR3 source-derived rigid motion geometry diagnostic only; no clinical joint model.\n")
    summary=[]
    for m in design["methods"]:
        rr=[r for r in rows if r["method"]==m and r["angle_deg"]!=0]
        summary.append(dict(method=m,nonneutral=len(rr),median_heldout_rms_mm=float(np.median([r["heldout_rms_mm"] for r in rr])),worst_heldout_rms_mm=max(r["heldout_rms_mm"] for r in rr),max_shift_mm=max(r["shift_norm_mm"] for r in rr),optimizer_success=sum(r["optimizer_success"] for r in rr)))
    receipt=dict(source_sha=os.environ["SOURCE_REVISION"],cell="ct",archive_sha256=PIN,sources=sources,rows=len(rows),summary=summary,exported=exported,scope=design["scope"],status="HOLD_ANATOMICAL_JOINT_ADMISSION")
    for f in ["design","observations","left-sample","right-sample"]:receipt[f+"_sha256"]=sha((P/(f+".json")).read_bytes())
    (P/"receipt.json").write_text(canon(receipt));print("RECEIPT",canon(receipt))
if __name__=="__main__":main()
