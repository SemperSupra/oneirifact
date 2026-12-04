"""R10: frozen equal-budget adaptive motion DOE on exact R7 donor meshes.

Original authored 8-second rotation tracks; NOT measured anatomy or clinical motion.
Calibration and heldout time grids are independent. Retain all failed gates.
"""
import argparse, json, math, sys, tempfile, subprocess, time
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"rigvnext-r9"))
from source_density import Model, mat, maximum, canon, NAMES

CAL=np.linspace(0,8,129)
HOLD=(np.arange(128)+.5)/16
BUDGETS=(9,17,33,65,129)
METHODS=("uniform","greedy_error","worst_interval_midpoint")
PROFILES=("smooth","burst")
GATE=20e-6

def source(m,profile,t):
    i=np.arange(1,8,dtype=float)
    phase=1-math.cos(math.pi*t/4)
    base=Rotation.from_quat(m.exact(phase))
    a=.24*np.sin(2*math.pi*t/8*(1+i%3)+.29*i)
    b=.19*np.sin(2*math.pi*t/8*(1+i%2)-.17*i)
    c=.13*np.sin(2*math.pi*t/8*(2+i%3)+.21*i)
    if profile=="burst":
        a=.3*a+.72*np.exp(-((t-(1.4+.12*i))/.19)**2)-.48*np.exp(-((t-(5.1+.08*i))/.27)**2)
        b=.4*b+.48*np.exp(-((t-(1.7+.09*i))/.22)**2)
        c=.3*c+.35*np.exp(-((t-(5.2+.07*i))/.18)**2)
    return (base*Rotation.from_euler("XYZ",np.stack([a,b,c],axis=1))).as_quat()

def blend(a,b,u):
    d=np.einsum("ij,ij->i",a,b)
    # Explicit shortest-arc sign policy. Endpoint-only ambiguity is not resolved silently.
    if np.any(np.abs(d)<1e-12): raise ValueError("ambiguous pi interval")
    b=b.copy();b[d<0]*=-1
    q=(1-u)*a+u*b;n=np.linalg.norm(q,axis=1)
    if np.any(n<1e-12): raise ValueError("invalid interpolated norm")
    return q/n[:,None]

def eval_at(m,q,t,keys):
    j=min(max(int(np.searchsorted(CAL[keys],t,side="right"))-1,0),len(keys)-2)
    a,b=keys[j:j+2]
    u=(t-CAL[a])/(CAL[b]-CAL[a])
    return m.skin(blend(q[a],q[b],u))

def go_check(m,profile,rig):
    # Frozen novel subframe points spanning both halves, not used in key selection.
    times=[float(HOLD[i]) for i in (0,7,18,29,41,53,64,76,88,99,111,127)]
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        bundle=Path(tmp)/"bundle.json"
        for t in times:
            q=source(m,profile,t)
            p={"source_revision":m.doc["source_revision"],"coordinates":{m.names[i]:v[[3,0,1,2]].tolist() for i,v in zip(m.animated,q)}}
            bundle.write_text(canon({"source":m.doc["source"],"pose":p}))
            ev=json.loads(subprocess.check_output([str(rig),"eval",str(bundle)],text=True,timeout=10))
            assert ev["accepted"] and ev["source_revision"]==m.doc["source_revision"]
            fs={x["id"]:x for x in ev["frames"]}
            assert set(fs)==set(m.names)
            v=m.skin_delta(np.array([mat(fs[i]["delta"]) for i in m.names]))
            e=maximum(v,m.skin(q)); assert e<1e-8,e
            rows.append({"time":t,"max_error_m":e})
    return rows

def compare(m,profile):
    q=np.array([source(m,profile,float(t)) for t in CAL])
    vcal=np.array([m.skin(x) for x in q])
    vhold=np.array([m.skin(source(m,profile,float(t))) for t in HOLD])
    cache={}
    def interval(a,b):
        if (a,b) not in cache:
            vals=[(maximum(m.skin(blend(q[a],q[b],(i-a)/(b-a))),vcal[i]),i) for i in range(a+1,b)]
            cache[a,b]=max(vals,key=lambda z:(z[0],-z[1])) if vals else (-1.,-1)
        return cache[a,b]
    schedules={}
    search_counts={}
    for method in METHODS:
        keys=[0,128]
        for n in BUDGETS:
            if method=="uniform":
                ks=np.linspace(0,128,n,dtype=int).tolist()
            else:
                while len(keys)<n:
                    _,a,b,i=max(((interval(a,b)[0],a,b,interval(a,b)[1]) for a,b in zip(keys,keys[1:]) if b-a>1),key=lambda x:(x[0],-x[1]))
                    k=i if method=="greedy_error" else (a+b)//2
                    assert a<k<b
                    keys=sorted(keys+[k])
                ks=keys.copy()
            assert len(ks)==n and len(set(ks))==n and ks[0]==0 and ks[-1]==128
            schedules[method,n]=ks
        search_counts[method]=len(cache)
    rows=[]; summaries=[]
    # Only calibration maxima select density. Holdout results do not affect schedules.
    for method in METHODS:
        scores=[]
        for n in BUDGETS:
            ks=schedules[method,n];begin=time.perf_counter()
            cr=[];hr=[]
            for split,ts,ref,record in (("calibration",CAL,vcal,cr),("holdout",HOLD,vhold,hr)):
                for t,v in zip(ts,ref):
                    errors=np.linalg.norm(eval_at(m,q,float(t),ks)-v,axis=1)
                    assert np.isfinite(errors).all()
                    x={"donor":m.name,"profile":profile,"method":method,"keys":n,"split":split,"time":float(t),"max_error_m":float(errors.max()),"rms_error_m":float(np.sqrt(np.mean(errors**2)))}
                    rows.append(x);record.append(x["max_error_m"])
            scores.append({"keys":n,"indices":ks,"calibration_max_m":max(cr),"holdout_max_m":max(hr),"holdout_pass":max(hr)<=GATE,"eval_seconds":time.perf_counter()-begin})
        chosen=next((x for x in scores if x["calibration_max_m"]<=GATE),None)
        summaries.append({"donor":m.name,"profile":profile,"method":method,"budgets":scores,"selected_keys":chosen["keys"] if chosen else None,"selected_holdout_pass":chosen["holdout_pass"] if chosen else False})
    return rows,summaries,{"cached_intervals":len(cache),"search_counts_cumulative":search_counts}

def hidden_pulse(m):
    # Compactly supported pulse located strictly between calibration samples.
    # This is an intentional falsifier for a universal sampled-error guarantee.
    center=3+1/32;width=1/128
    def q(t):
        u=(t-center)/width
        a=.6*(1-u*u)**2 if abs(u)<1 else 0.
        v=np.tile([0.,0.,a],(7,1))
        return Rotation.from_rotvec(v).as_quat()
    rest=m.skin(q(0))
    c=max(maximum(m.skin(q(float(t))),rest) for t in CAL)
    h=max(maximum(m.skin(q(float(t))),rest) for t in HOLD)
    assert c<1e-10 and h>GATE,(c,h)
    return {"donor":m.name,"pulse_center_s":center,"support_halfwidth_s":width,"calibration_max_m":c,"holdout_max_m":h,"status":"CORRECTLY_FALSIFIED_CALIBRATION_ONLY_GUARANTEE"}

def main():
    p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("output",type=Path);p.add_argument("--rig",required=True,type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    rows=[];summaries=[];go=[];neg=[];cost=[]
    for name in NAMES:
        m=Model(a.source,name)
        for profile in PROFILES:
            r,s,c=compare(m,profile);rows+=r;summaries+=s
            go.append({"donor":name,"profile":profile,"prior_go_replay_max_m":m.baseline,"rows":go_check(m,profile,a.rig)})
            cost.append({"donor":name,"profile":profile,**c})
        neg.append(hidden_pulse(m))
    assert len(summaries)==12 and sum(len(s["budgets"]) for s in summaries)==60
    assert len(rows)==60*257 and len({(x["donor"],x["profile"],x["method"],x["keys"],x["split"],x["time"]) for x in rows})==len(rows)
    assert len(go)==4 and sum(len(x["rows"]) for x in go)==48
    (a.output/"observations.json").write_text(canon(rows))
    (a.output/"go-controls.json").write_text(canon(go))
    receipt={"scope":"actual archived donor geometry/weights, original authored multi-axis motion, numerical approximation and sampled direct Go reference only; no Blender, anatomical or continuous qualification","gate_m":GATE,"calibration_times":CAL.tolist(),"holdout_times":HOLD.tolist(),"budgets":BUDGETS,"profiles":PROFILES,"methods":METHODS,"rows":len(rows),"full_vertex_comparisons":len(rows)*13380,"summary":summaries,"hidden_pulse":neg,"go_max_m":max(y["max_error_m"] for x in go for y in x["rows"]),"go_samples":48,"search_cost":cost}
    (a.output/"receipt.json").write_text(canon(receipt))
    print("R10 ADAPTIVE",canon({"rows":len(rows),"full_vertex_comparisons":receipt["full_vertex_comparisons"],"go_max_m":receipt["go_max_m"],"hidden_pulse":neg,"summary":[{"donor":x["donor"],"profile":x["profile"],"method":x["method"],"selected_keys":x["selected_keys"],"selected_holdout_pass":x["selected_holdout_pass"],"budgets":[[b["keys"],b["calibration_max_m"],b["holdout_max_m"]] for b in x["budgets"]]} for x in summaries]}))
if __name__=="__main__":main()
