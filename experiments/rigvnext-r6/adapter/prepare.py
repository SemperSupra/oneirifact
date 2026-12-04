"""Derive actual R5 Go frame manifests at five sampled nonzero poses."""
import sys,json,math,subprocess,hashlib,os
from pathlib import Path
P=Path("evidence");P.mkdir(exist_ok=True)
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rigvnext/core"))
from witness import mk,oracle,mat,mm,inv
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def main():
    exe=sys.argv[1];poses=[]
    for i,(a,b) in enumerate([(0,0),(.65,.035),(-.8,-.04),(1.1,.075),(0,0)]):
        f=P/f"source-{i}.json";x=mk(a,b)
        if i in [0,4]:x["pose"]["coordinates"]["free"]=[0,0,0,1,0,0,0]
        f.write_text(canon(x));x["pose"]["source_revision"]=subprocess.check_output([exe,"revision",str(f)],text=True).strip();f.write_text(canon(x));ev=json.loads(subprocess.check_output([exe,"eval",str(f)],text=True));assert ev["accepted"]
        r,p=oracle(x);err=0.
        for j in ev["frames"]:
            for key,expected in [("rest",r[j["id"]]),("posed",p[j["id"]]),("delta",mm(p[j["id"]],inv(r[j["id"]])))]:
                m=mat(j[key]);err=max(err,max(abs(m[i][k]-expected[i][k]) for i in range(4) for k in range(4)))
        assert err<1e-10
        poses.append(dict(frame=1+i*12,source=x,manifest=ev,independent_matrix_error=err))
    assert len({p["manifest"]["source_revision"] for p in poses})==1
    # Stable vertex IDs, five original small rigid pieces plus a weighted strip.
    jids=[v["id"] for v in poses[0]["manifest"]["frames"]];assert set(jids)=={"base","hinge","slider","ball","free"}
    verts=[];faces=[];weights=[]
    for n,id in enumerate(["base","hinge","slider","ball","free"]):
        c=next(v["rest"]["t_m"] for v in poses[0]["manifest"]["frames"] if v["id"]==id);off=len(verts)
        for x,y,z in [(0,0,0),(.035,0,0),(0,.045,0),(0,0,.025)]:verts.append([c[0]+x,c[1]+y,c[2]+z]);weights.append({id:1.})
        faces.extend([[off+i for i in t] for t in [(0,2,1),(0,1,3),(0,3,2),(1,2,3)]])
    # 12 vertices, 3 to 5 positive weights per vertex; preserves all influences.
    off=len(verts)
    for i in range(6):
        for j in range(2):
            verts.append([-.1+.045*i,.12+.03*j,.18+.012*i]);raw=[1.+((i+k*3+j)%7) for k in range(5)];weights.append({id:v/sum(raw) for id,v in zip(["base","hinge","slider","ball","free"],raw)})
    for i in range(5):a=off+2*i;faces.extend([[a,a+1,a+2],[a+1,a+3,a+2]])
    doc=dict(schema="derived-weighted-sample/v1",poses=poses,vertices=verts,faces=faces,weights=weights)
    (P/"animation-source.json").write_text(canon(doc));print("SOURCE",len(verts),len(faces),len(poses))
if __name__=="__main__":main()
