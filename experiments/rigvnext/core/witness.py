"""Frozen source and independent homogeneous-matrix oracle for the shared Go CLI."""
import json,math,sys,os,subprocess,hashlib,itertools,random,copy
from pathlib import Path
P=Path("evidence");P.mkdir(exist_ok=True)
I=[1.,0.,0.,0.]
def qaxis(axis,a):
    h=a/2;return [math.cos(h)]+[v*math.sin(h) for v in axis]
def frame(t=(0,0,0),q=I):return dict(t_m=list(t),q_wxyz=list(q))
def joint(id,parent,kind,rest,axis=(0,0,0),lo=0,hi=0):return dict(id=id,parent=parent,kind=kind,rest=rest,axis=list(axis),min=lo,max=hi)
def mk(q,slide):
    a=qaxis([1,0,0],.4);b=qaxis([0,1,0],-.6)
    js=[joint("base","","fixed",frame((.1,-.15,.2),a)),joint("hinge","base","revolute",frame((.1,.2,0),b),(0,0,1),-2,2),joint("slider","hinge","prismatic",frame((0,.18,.01),a),(1,0,0),-.1,.1),joint("ball","slider","spherical",frame((.02,.16,0),b)),joint("free","","free",frame((-.3,.2,.1),b))]
    coords={"hinge":[q],"slider":[slide],"ball":qaxis([0,0,1],q*.7),"free":[.02,slide,.03]+qaxis([1,0,0],q*.3)}
    return dict(source=dict(schema="oneirifact.rig/v0.2",joints=js,constraints=[]),pose=dict(source_revision="",coordinates=coords))
def mat(f):
    w,x,y,z=f["q_wxyz"];t=f["t_m"]
    return [[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),t[0]],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),t[1]],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),t[2]],[0,0,0,1]]
def mm(a,b):return [[math.fsum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
def inv(a):
    x=[[a[j][i] for j in range(3)]+[-math.fsum(a[j][i]*a[j][3] for j in range(3))] for i in range(3)]
    return x+[[0,0,0,1]]
def motion(j,x):
    k=j["kind"]
    if k=="fixed":return frame()
    if k=="revolute":return frame(q=qaxis(j["axis"],x[0]))
    if k=="prismatic":return frame([a*x[0] for a in j["axis"]])
    if k=="spherical":return frame(q=x)
    return frame(x[:3],x[3:])
def oracle(b):
    rest={};posed={};js={j["id"]:j for j in b["source"]["joints"]}
    pending=set(js)
    while pending:
        for i in sorted(pending):
            j=js[i];par=j["parent"]
            if par and par not in rest:continue
            rest[i]=mm(rest[par] if par else mat(frame()),mat(j["rest"]))
            posed[i]=mm(mm(posed[par] if par else mat(frame()),mat(j["rest"])),mat(motion(j,b["pose"]["coordinates"].get(i,[]))))
            pending.remove(i);break
        else:raise ValueError("cycle")
    return rest,posed
def write(p,x):p.write_text(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False))
def run(exe,b,path):
    write(path,b);b["pose"]["source_revision"]=subprocess.check_output([exe,"revision",str(path)],text=True).strip();write(path,b)
    p=subprocess.run([exe,"eval",str(path)],capture_output=True,text=True)
    return p.returncode,json.loads(p.stdout) if p.stdout else None,p.stderr
def main():
    exe=sys.argv[1];design=[(a,b) for a,b in itertools.product([-.9,-.35,0,.4,.95],[-.04,0,.035])]+[(1.3,-.08),(-1.3,.075)]
    rows=[];rng=random.Random(20261204)
    for k,(a,b) in enumerate(design):
        obj=mk(a,b);rng.shuffle(obj["source"]["joints"]);path=P/f"source-{k}.json";rc,res,err=run(exe,obj,path);assert rc==0 and res["accepted"]
        ref,pose=oracle(obj);maxerr=0.
        for f in res["frames"]:
            id=f["id"];expected=[ref[id],pose[id],mm(pose[id],inv(ref[id]))]
            for key,e in zip(["rest","posed","delta"],expected):
                v=mat(f[key]);maxerr=max(maxerr,max(abs(v[i][j]-e[i][j]) for i in range(4) for j in range(4)))
        assert maxerr<1e-10;write(P/f"frames-{k}.json",res);rows.append(dict(case=k,angle=a,slide=b,holdout=k>=15,frames=len(res["frames"]),matrix_error=maxerr,source_revision=res["source_revision"]))
    # Constraint and schema fault witnesses on same source; explicit full-frame equality.
    b=mk(0,0);base=frame((.1,-.15,.2),qaxis([1,0,0],.4))
    b["source"]["joints"].append(joint("copy","","fixed",base))
    c=dict(id="coincidence",kind="frame",a="base",b="copy",local_a=frame(),local_b=frame(),position_tol_m=1e-8,angle_tol_rad=1e-8)
    b["source"]["constraints"]=[c];rc,r,_=run(exe,b,P/"constraint-ok.json");assert rc==0 and r["accepted"]
    bad=copy.deepcopy(b);bad["source"]["constraints"][0]["local_b"]=frame((.01,0,0));rc,r,_=run(exe,bad,P/"constraint-held.json");assert rc==3 and not r["accepted"] and r["status"]=="HELD_CONSTRAINT"
    stale=copy.deepcopy(b);stale["pose"]["source_revision"]="stale";write(P/"stale.json",stale);p=subprocess.run([exe,"eval",str(P/"stale.json")],capture_output=True);assert p.returncode==2
    write(P/"receipt.json",dict(source_sha=os.environ["SOURCE_REVISION"],scope="Go shared candidate, no private Foundry or anatomical qualification",cases=len(rows),holdouts=2,frame_rows=sum(x["frames"] for x in rows),max_matrix_error=max(x["matrix_error"] for x in rows),constraint_positive=True,constraint_held=True,stale_rejected=True,observations=rows))
    print("RIG_WITNESS",json.dumps(json.loads((P/"receipt.json").read_text()),sort_keys=True))
if __name__=="__main__":main()
