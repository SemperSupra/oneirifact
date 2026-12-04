"""Inspect actual saved dense donor scenes; change only curve interpolation; independent direct-frame control."""
import bpy,sys,os,json,math,hashlib
from pathlib import Path
import numpy as np
from mathutils import Quaternion,Vector
P=Path(sys.argv[sys.argv.index("--")+1]);O=Path(sys.argv[sys.argv.index("--")+2]);O.mkdir(exist_ok=True,parents=True)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def M(f):
    a=Quaternion(f["q_wxyz"]).to_matrix().to_4x4();a.translation=Vector(f["t_m"]);return a
def curves(arm):
    ad=arm.animation_data;assert ad and ad.action
    out=[]
    for layer in ad.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                if bag.slot_handle==ad.action_slot.handle:out.extend(list(bag.fcurves))
    assert out,"no curves in active slot"
    return out
def snapshot(fs):
    rows=[]
    for c in fs:
        rows.append(dict(path=c.data_path,index=c.array_index,keys=[dict(frame=float(k.co.x),value=float(k.co.y),interpolation=k.interpolation) for k in c.keyframe_points]))
    return rows
def evalmesh(ob):
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh();a=np.empty(3*len(m.vertices),dtype=np.float32);m.vertices.foreach_get("co",a);ev.to_mesh_clear();return a.reshape(-1,3).astype(float)
def sample(doc,ref,arm,ob):
    a=[];rows=[]
    for i,p in enumerate(doc["poses"]):
        bpy.context.scene.frame_set(p["frame"]);bpy.context.view_layer.update();v=evalmesh(ob);a.append(v)
        error=float(np.max(np.linalg.norm(v-ref[i],axis=1)))
        rows.append(dict(time=p["time"],frame=p["frame"],max_error_m=error))
    return np.array(a),rows
def main():
    report=[]
    for name in ["male-athletic","female-athletic"]:
        src=P/name;out=O/name;out.mkdir(exist_ok=True)
        doc=json.loads((src/"source.json").read_text());data=np.load(src/"mesh.npz");ref=data["go_reference"];prior=np.load(src/"actual.npz")["dense_LBS"];rec=json.loads((src/"blender-receipt.json").read_text())
        assert hashlib.sha256((src/"derived-motion.blend").read_bytes()).hexdigest()==rec["files"]["derived-motion.blend"]
        bpy.ops.wm.open_mainfile(filepath=str(src/"derived-motion.blend"));arm=bpy.data.objects["NativeDerived"];ob=bpy.data.objects["DonorSurface"];mod=ob.modifiers["Full donor influences"];mod.use_deform_preserve_volume=False
        assert arm["source_revision"]==doc["source_revision"]
        scene=bpy.context.scene
        fs=curves(arm);before=snapshot(fs);a,ar=sample(doc,ref,arm,ob)
        replay=float(np.max(np.linalg.norm(a-prior,axis=2)));assert replay<2e-5
        for c in fs:
            for k in c.keyframe_points:k.interpolation="LINEAR"
            c.update()
        arm.animation_data.action.update_tag();bpy.context.view_layer.update()
        after=snapshot(fs)
        assert len(before)==len(after)
        for x,y in zip(before,after):
            assert (x["path"],x["index"])==(y["path"],y["index"])
            assert [(k["frame"],k["value"]) for k in x["keys"]]==[(k["frame"],k["value"]) for k in y["keys"]]
            assert all(k["interpolation"]=="LINEAR" for k in y["keys"])
        b,br=sample(doc,ref,arm,ob)
        # Direct immutable source frames, no interpolation. Separate from curve repair.
        arm.animation_data_clear();direct=[];dr=[]
        for i,p in enumerate(doc["poses"]):
            scene.frame_set(p["frame"])
            for f in p["manifest"]["frames"]:
                arm.pose.bones[f["id"]].matrix=M(f["posed"]);bpy.context.view_layer.update()
            v=evalmesh(ob);direct.append(v);e=float(np.max(np.linalg.norm(v-ref[i],axis=1)));dr.append(dict(time=p["time"],frame=p["frame"],max_error_m=e))
        direct=np.array(direct);assert max(x["max_error_m"] for x in dr)<2e-5
        np.savez_compressed(out/"actual.npz",prior_replay=a,explicit_linear=b,direct=direct)
        (out/"curves.json").write_text(canon(dict(before=before,after=after)))
        from collections import Counter
        row=dict(donor=name,original_source=doc["source_revision"],curves=len(fs),before_interpolation=dict(Counter(k["interpolation"] for c in before for k in c["keys"])),after_interpolation=dict(Counter(k["interpolation"] for c in after for k in c["keys"])),prior_replay_error_m=replay,scene_clock=dict(fps=scene.render.fps,fps_base=scene.render.fps_base,frame_map_old=scene.render.frame_map_old,frame_map_new=scene.render.frame_map_new),original=ar,linear=br,direct=dr,gate_m=2e-5,linear_pass=all(x["max_error_m"]<2e-5 for x in br))
        (out/"receipt.json").write_text(canon(row));report.append(row);print("CURVES",canon(row))
    (O/"receipt.json").write_text(canon(dict(source_sha=os.environ["SOURCE_REVISION"],source_archive_sha256="4f4d6907ca453f31e692f28b8eefa6f6c969cebebe0fc259ac99d4355b9eac37",donors=report,scope="actual saved scene interpolation diagnosis; sampled only, no anatomy")))
if __name__=="__main__":main()
