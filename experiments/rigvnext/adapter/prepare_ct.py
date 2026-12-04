"""Read exact previously admitted female CT source and exact R4 pose-proxy observation."""
import json,zipfile,hashlib,sys,os,math
from pathlib import Path
P=Path("evidence");P.mkdir(exist_ok=True)
sha=lambda b:hashlib.sha256(b).hexdigest()
def get(z,suffix):
    a=[n for n in z.namelist() if n==suffix or n.endswith("/"+suffix)];assert len(a)==1;return z.read(a[0])
def main():
    ct=Path(sys.argv[1]);r4=Path(sys.argv[2])
    assert sha(ct.read_bytes())=="6ebcae2937da21450e7f536ceb92d91e96a422862e80320476e7c1d6ef08ee27"
    assert sha(r4.read_bytes())=="4c7bd5cfafe64608337802b5372cbe2839b5416fc425b73cb246e4cded14f1ea"
    with zipfile.ZipFile(ct) as z,zipfile.ZipFile(r4) as q:
        inv=json.loads(z.read("receipt.json"))["inventory"];s=json.loads(get(q,"samples.json"));o=json.loads(get(q,"observations.json"))
        s=next(x for x in s if x["donor"]=="female" and x["side"]=="LEFT")
        x=next(x for x in o if x["donor"]=="female" and x["side"]=="LEFT" and x["angle"]==25 and x["method"]=="cubic")
        c=s["center"];axis=s["axis"];angle=math.radians(25);h=angle/2
        f=lambda t,q:dict(t_m=t,q_wxyz=q)
        j=lambda id,par,kind,rest:dict(id=id,parent=par,kind=kind,rest=rest,axis=[0,0,0],min=0,max=0)
        rig=dict(schema="oneirifact.rig/v0.2",joints=[j("tibia","","fixed",f([0,0,0],[1,0,0,0])),j("femur","tibia","free",f(c,[1,0,0,0]))],constraints=[])
        b=dict(source=rig,pose=dict(source_revision="",coordinates={"femur":x["shift"]+[math.cos(h)]+[v*math.sin(h) for v in axis]}))
        records=[]
        for name,id in [("FEMUR_LEFT","femur"),("TIBIA_LEFT","tibia")]:
            rec=next(v for v in inv if v["id"].endswith("_"+name));raw=z.read("source-stl/"+rec["path"].split("02_Female/")[1]);assert sha(raw)==rec["sha256"]
            file=P/(id+".stl");file.write_bytes(raw);records.append(dict(id=id,source_id=rec["id"],sha256=rec["sha256"],triangles=rec["triangles"],path=file.name))
        (P/"ct-source.json").write_text(json.dumps(b,sort_keys=True))
        (P/"ct-meshes.json").write_text(json.dumps(records,sort_keys=True))
        (P/"ATTRIBUTION.txt").write_bytes(z.read("ATTRIBUTION.txt")+b"\nR5 derived from exact R4 female left knee cubic 25 degree geometric candidate; Go/Blender rigid transport only, not physiological calibration.\n")
if __name__=="__main__":main()
