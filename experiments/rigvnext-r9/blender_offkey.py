"""Actual R8 corrected 5-key Blender and independent derived 9-key candidate on Go off-key references."""
import bpy,sys,json,math,hashlib,time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"rigvnext-r7"/"donor"))
from consumer import setup,M
from inspect_curves import curves,snapshot,evalmesh,canon
args=sys.argv[sys.argv.index("--")+1:]
P,R,E,O=map(Path,args)
GATE=20e-6
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()
def clock():
    s=bpy.context.scene
    return [s.render.fps,s.render.fps_base,s.render.frame_map_old,s.render.frame_map_new]
def time_set(t):
    f=1+24*t; k=math.floor(f)
    bpy.context.scene.frame_set(k,subframe=f-k)
def objects():
    arm=bpy.data.objects["NativeDerived"];ob=bpy.data.objects["DonorSurface"]
    assert not ob.modifiers["Full donor influences"].use_deform_preserve_volume
    return arm,ob
def samples(ob,times):
    a=[]
    for t in times:
        time_set(float(t));bpy.context.view_layer.update();a.append(evalmesh(ob))
    return np.array(a)
def stats(a,ref,times):
    e=np.linalg.norm(a-ref,axis=2)
    rows=[{"time":float(t),"split":"holdout" if round(float(t)*32)%2 else "calibration","max_error_m":float(x.max()),"rms_error_m":float(np.sqrt(np.mean(x*x)))} for t,x in zip(times,e)]
    return {"max_m":float(e.max()),"holdout_max_m":max(r["max_error_m"] for r in rows if r["split"]=="holdout"),"holdout_pass":max(r["max_error_m"] for r in rows if r["split"]=="holdout")<=GATE,"rows":rows}
def main():
    O.mkdir(parents=True,exist_ok=True)
    results=[]
    for n in ("male-athletic","female-athletic"):
        src=P/n;rd=R/n;re=E/n;out=O/n;out.mkdir(exist_ok=True)
        doc=json.loads((src/"source.json").read_text());data=np.load(src/"mesh.npz")
        d=np.load(re/"reference.npz");times=d["times"];ref=d["vertices"];frames=json.loads((re/"frames.json").read_text())
        assert len(times)==len(frames)==62 and ref.shape==(62,13380,3)
        prior=rd/"corrected-motion.blend";pr=json.loads((rd/"receipt.json").read_text())
        assert digest(prior)==pr["corrected_sha256"]
        bpy.ops.wm.open_mainfile(filepath=str(prior))
        arm,ob=objects();assert clock()==[24,1,100,100] and arm["source_revision"]==doc["source_revision"]
        snap=snapshot(curves(arm));assert len(snap)==1630 and sum(len(c["keys"]) for c in snap)==8150
        assert all(k["interpolation"]=="LINEAR" for c in snap for k in c["keys"])
        base=samples(ob,times)
        # Direct source control uses exact unchanged Go global frames.
        arm.animation_data_clear();direct=[]
        for t,p in zip(times,frames):
            assert p["time"]==t and p["manifest"]["source_revision"]==doc["source_revision"]
            time_set(float(t))
            for f in p["manifest"]["frames"]:
                arm.pose.bones[f["id"]].matrix=M(f["posed"]);bpy.context.view_layer.update()
            direct.append(evalmesh(ob))
        direct=np.array(direct);assert stats(direct,ref,times)["max_m"]<GATE
        setup(doc,data,list(range(9)));arm,ob=objects();assert clock()==[24,1,100,100]
        for c in curves(arm):
            for k in c.keyframe_points:k.interpolation="LINEAR"
            c.update()
        arm.animation_data.action.update_tag();bpy.context.view_layer.update()
        authored=snapshot(curves(arm));assert len(authored)==1630 and sum(len(c["keys"]) for c in authored)==14670
        nine=samples(ob,times)
        path=out/"nine-key-motion.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True)
        sha=digest(path);bpy.ops.wm.open_mainfile(filepath=str(path))
        arm,ob=objects();assert clock()==[24,1,100,100] and snapshot(curves(arm))==authored
        reopened=samples(ob,times)
        assert np.max(np.linalg.norm(reopened-nine,axis=2))<1e-8 and digest(path)==sha
        assert digest(prior)==pr["corrected_sha256"]
        a={"r8_five":base,"nine":nine,"reopened_nine":reopened,"direct_go":direct}
        for v in a.values():assert v.shape==ref.shape and np.isfinite(v).all()
        np.savez_compressed(out/"actual.npz",**a)
        row={"donor":n,"source_revision":doc["source_revision"],"clock":clock(),"new_scene_sha256":sha,"original_scene_sha256":pr["corrected_sha256"],"keys":14670,"max_reopen_delta_m":float(np.max(np.linalg.norm(reopened-nine,axis=2))),"treatments":{k:stats(v,ref,times) for k,v in a.items()}}
        (out/"receipt.json").write_text(canon(row));results.append({k:v if k!="treatments" else {a:{b:c for b,c in t.items() if b!="rows"} for a,t in v.items()} for k,v in row.items()})
    receipt={"gate_m":GATE,"interior_times_each":62,"novel_times_each":56,"holdout_times_each":32,"scope":"actual sampled Blender source-derived deformation and saved scene transport; not native product, continuous or physiological acceptance","donors":results}
    (O/"receipt.json").write_text(canon(receipt));print("ACTUAL OFFKEY",canon(receipt))
if __name__=="__main__":main()
