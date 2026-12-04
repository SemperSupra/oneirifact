"""R11 frozen R10 donor profiles: compare existing interpolation primitives."""
import argparse, sys, time, json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation, Slerp, RotationSpline
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"rigvnext-r10"))
from adaptive import source, hidden_pulse, Model, NAMES, canon, CAL, HOLD
BUDGETS=(9,17,33,65,129,257,513)
METHODS=("nlerp","slerp","rotation_spline")
PROFILES=("smooth","burst")
GATE=20e-6
# Independent offset is irrational relative to all dyadic key grids.
NEW=(np.arange(128)+np.sqrt(2)/5)/16
SPLITS={"calibration":CAL,"r10_holdout":HOLD,"new_holdout":NEW}
TIMES=np.concatenate(list(SPLITS.values()))

def aligned(q):
    q=q.copy()
    for i in range(1,len(q)):
        d=np.einsum("ij,ij->i",q[i-1],q[i])
        if np.any(np.abs(d)<1e-12):
            raise ValueError("ambiguous pi endpoint interval")
        q[i,d<0]*=-1
    return q

def evaluate(m,profile):
    exact=np.array([source(m,profile,float(t)) for t in TIMES])
    reference=np.array([m.skin(q) for q in exact])
    allrows=[];summaries=[]
    for n in BUDGETS:
        keys=np.linspace(0,8,n)
        q=aligned(np.array([source(m,profile,float(t)) for t in keys]))
        ix=np.clip(np.searchsorted(keys,TIMES,side="right")-1,0,n-2)
        u=((TIMES-keys[ix])/(keys[ix+1]-keys[ix]))[:,None,None]
        for method in METHODS:
            start=time.perf_counter()
            rate=None
            if method=="nlerp":
                pred=(1-u)*q[ix]+u*q[ix+1]
                pred/=np.linalg.norm(pred,axis=2)[:,:,None]
                # Check source key identity independent of global sign.
                key_error=0.
            else:
                cls=Slerp if method=="slerp" else RotationSpline
                f=[cls(keys,Rotation.from_quat(q[:,j,:])) for j in range(q.shape[1])]
                key_error=max(float((g(keys).inv()*Rotation.from_quat(q[:,j,:])).magnitude().max()) for j,g in enumerate(f))
                pred=np.stack([g(TIMES).as_quat() for g in f],axis=1)
                if method=="rotation_spline":
                    rate=max(float(np.linalg.norm(g(NEW,1),axis=1).max()) for g in f)
            fit_eval=time.perf_counter()-start
            assert key_error<1e-10 and np.isfinite(pred).all()
            assert np.max(np.abs(np.linalg.norm(pred,axis=2)-1))<1e-10
            angle=(Rotation.from_quat(pred.reshape(-1,4)).inv()*Rotation.from_quat(exact.reshape(-1,4))).magnitude().reshape(-1,7)
            rows=[];start=time.perf_counter();off=0
            for split,ts in SPLITS.items():
                for j,t in enumerate(ts):
                    i=off+j
                    e=np.linalg.norm(m.skin(pred[i])-reference[i],axis=1)
                    assert np.isfinite(e).all()
                    rows.append({"donor":m.name,"profile":profile,"method":method,"keys":n,"split":split,"time":float(t),"is_key":bool(np.min(np.abs(keys-t))<1e-12),"max_error_m":float(e.max()),"rms_error_m":float(np.sqrt(np.mean(e**2))),"max_rotation_error_rad":float(angle[i].max())})
                off+=len(ts)
            skin_time=time.perf_counter()-start
            assert all(x["max_error_m"]<1e-9 for x in rows if x["is_key"])
            assert not any(x["is_key"] for x in rows if x["split"]=="new_holdout")
            ss={}
            for s in SPLITS:
                a=[x for x in rows if x["split"]==s];offkey=[x for x in a if not x["is_key"]]
                ss[s]={"count":len(a),"key_overlap":len(a)-len(offkey),"max_m":max(x["max_error_m"] for x in a),"offkey_max_m":max((x["max_error_m"] for x in offkey),default=None),"rotation_max_rad":max(x["max_rotation_error_rad"] for x in a)}
            allrows.extend(rows)
            summaries.append({"donor":m.name,"profile":profile,"method":method,"keys":n,"splits":ss,"fit_eval_seconds":fit_eval,"skin_seconds":skin_time,"max_spline_rate_observed_rad_s":rate,"key_identity_rad":key_error})
    return allrows,summaries

def main():
    p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    rows=[];summaries=[];controls=[]
    for name in NAMES:
        m=Model(a.source,name)
        for profile in PROFILES:
            r,s=evaluate(m,profile);rows+=r;summaries+=s
        controls.append({"donor":name,"prior_go_replay_max_m":m.baseline,"hidden_pulse":hidden_pulse(m)})
    assert len(summaries)==84 and len(rows)==84*385
    assert len({(r["donor"],r["profile"],r["method"],r["keys"],r["split"],r["time"]) for r in rows})==len(rows)
    selected=[]
    for name in NAMES:
        for profile in PROFILES:
            for method in METHODS:
                s=[r for r in summaries if (r["donor"],r["profile"],r["method"])==(name,profile,method)]
                sel=next((x for x in s if x["splits"]["calibration"]["max_m"]<=GATE),None)
                # Retrospective minimum on new holdout is reported separately, not selection evidence.
                retro=next((x for x in s if x["splits"]["new_holdout"]["max_m"]<=GATE),None)
                selected.append({"donor":name,"profile":profile,"method":method,"calibration_selected_keys":sel["keys"] if sel else None,"selected_new_holdout_pass":sel["splits"]["new_holdout"]["max_m"]<=GATE if sel else False,"selected_new_holdout_max_m":sel["splits"]["new_holdout"]["max_m"] if sel else None,"retrospective_min_passing_keys":retro["keys"] if retro else None})
    # Explicit invalid endpoint-only pi and unobservable full-turn controls.
    ambiguous=0
    try: aligned(np.array([[[0.,0.,0.,1.]],[[1.,0.,0.,0.]]]))
    except ValueError: ambiguous=1
    assert ambiguous==1
    # q and -q represent the same orientation; no endpoint-only winding inference.
    assert (Rotation.from_quat([0,0,0,1]).inv()*Rotation.from_quat([0,0,0,-1])).magnitude()==0
    receipt={"scope":"actual archived geometry/weights, original R10 authored 8s motions, sampled numerical interpolation only; no Blender, measured anatomy or continuous certificate","gate_m":GATE,"budgets":BUDGETS,"methods":METHODS,"calibration_count":len(CAL),"r10_grid_count":len(HOLD),"new_offset_holdout_count":len(NEW),"rows":len(rows),"full_vertex_comparisons":len(rows)*13380,"summary":summaries,"selections":selected,"controls":controls,"ambiguous_pi_rejected":ambiguous,"winding_policy":"endpoint-only full turn unidentifiable, require source trajectory","scipy_version":__import__("scipy").__version__}
    (a.output/"observations.json").write_text(canon(rows));(a.output/"receipt.json").write_text(canon(receipt))
    print("R11 SPLINES",canon({"rows":len(rows),"full_vertex_comparisons":receipt["full_vertex_comparisons"],"selections":selected,"summary":[{"donor":x["donor"],"profile":x["profile"],"method":x["method"],"keys":x["keys"],"new_max_m":x["splits"]["new_holdout"]["max_m"],"r10_overlap":x["splits"]["r10_holdout"]["key_overlap"],"calibration_max_m":x["splits"]["calibration"]["max_m"]} for x in summaries]}))
if __name__=="__main__":main()
