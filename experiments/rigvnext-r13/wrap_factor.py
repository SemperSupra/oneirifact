"""R13 native Arm26 factorial intervention and fixed-station virtual-work diagnostic."""
import argparse, itertools, json, math, sys, tempfile, time
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"rigvnext-r12"))
from opensim_arm26 import Runner, inventory, MUSCLES, COORDS, POSES, H, M_GATE, vector, blob, sha, canon, osim
WRAPS=("TRIlongglen","TRIlonghh","BIClonghh","TRI")
def make_variant(raw,mask,path):
    root=ET.fromstring(raw);seen=set()
    for w in root.findall(".//WrapObjectSet/objects/*"):
        name=w.attrib["name"];assert name in WRAPS and name not in seen;seen.add(name)
        w.find("active").text="true" if mask&(1<<WRAPS.index(name)) else "false"
    assert seen==set(WRAPS)
    ET.ElementTree(root).write(path,encoding="utf-8",xml_declaration=True)
def station(fr,state,p):
    return np.array(vector(fr.findStationLocationInGround(state,osim.Vec3(*map(float,p)))))
def captured(r):
    # Current path is a native observation. Freeze local material stations at this
    # state; do not differentiate their sliding contact coordinates.
    results=[]
    for path in r.paths:
        try:
            cur=path.getCurrentPath(r.state)
            xs=[];locals_=[];frames=[];ids=[];types=[]
            for j in range(int(cur.getSize())):
                p=cur.get(j);fr=p.getParentFrame()
                x=np.array(vector(p.getLocationInGround(r.state)))
                origin=station(fr,r.state,[0,0,0])
                R=np.column_stack([station(fr,r.state,np.eye(3)[i])-origin for i in range(3)])
                assert np.max(abs(R.T@R-np.eye(3)))<1e-9
                loc=R.T@(x-origin)
                assert np.linalg.norm(station(fr,r.state,loc)-x)<1e-9
                xs.append(x);locals_.append(loc);frames.append(fr);ids.append(fr.getAbsolutePathString());types.append(p.getConcreteClassName())
            x=np.array(xs);d=np.diff(x,axis=0);lens=np.linalg.norm(d,axis=1)
            assert len(x)>=2 and np.isfinite(x).all()
            # Same rigid-frame edge contributes zero generalized work even if
            # curved; other edges use observed chord direction.
            keep=np.array([ids[k]!=ids[k+1] for k in range(len(d))])
            if np.any((lens<1e-12)&keep):raise ValueError("degenerate cross-frame segment")
            unit=np.zeros_like(d);unit[keep]=d[keep]/lens[keep,None]
            results.append(dict(status="FIXED_STATION_CHORD",frames=frames,locals=locals_,frame_ids=ids,types=types,center=x,unit=unit,keep=keep))
        except Exception as e:
            results.append(dict(status="HELD",reason=type(e).__name__+": "+str(e)[:200]))
    return results
def work_samples(r,caps):
    return [np.array([station(fr,r.state,p) for fr,p in zip(c["frames"],c["locals"])]) if c["status"]=="FIXED_STATION_CHORD" else None for c in caps]
def main():
    a=argparse.ArgumentParser();a.add_argument("model",type=Path);a.add_argument("output",type=Path);a.add_argument("r12_zip",type=Path);p=a.parse_args();out=p.output;out.mkdir(parents=True,exist_ok=True)
    raw,root,inv=inventory(p.model)
    import zipfile
    assert sha(p.r12_zip.read_bytes())=="ee8a13f59a2e2efc697f73c14aab45ca3040d0310c50bacecf2e042448370b78"
    with zipfile.ZipFile(p.r12_zip) as z:
        old=json.loads(z.read("evidence/derivatives.json"))
    prior={(15 if x["variant"]=="native_active" else 0,tuple(x["pose_deg"]),x["muscle"],x["coordinate"],x["h_rad"]):x for x in old}
    rows=[];paths=[];variants=[];prior_error=0.
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        for mask in range(16):
            path=p.model if mask==15 else tmp/("mask-"+str(mask)+".osim")
            if mask!=15:make_variant(raw,mask,path)
            variants.append(dict(mask=mask,enabled=[w for j,w in enumerate(WRAPS) if mask&(1<<j)],sha256=sha(path.read_bytes())))
            r=Runner(path,inv)
            for pair in POSES:
                q=np.radians(pair);r.pose(q);center=r.lengths();moment=r.moment();r.pose(q);r.lengths()
                caps=captured(r)
                for i,(name,c) in enumerate(zip(MUSCLES,caps)):
                    row=dict(mask=mask,pose_deg=pair,muscle=name,length_m=float(center[i]),native_moment=moment[i].tolist(),status=c["status"])
                    if c["status"]=="FIXED_STATION_CHORD":row.update(frame_ids=c["frame_ids"],types=c["types"],center_world_m=c["center"].tolist(),local_m=[x.tolist() for x in c["locals"]],cross_frame_segments=int(c["keep"].sum()))
                    else:row["reason"]=c["reason"]
                    paths.append(row)
                for j,coord in enumerate(COORDS):
                    for h in H:
                        plus=q.copy();minus=q.copy();plus[j]+=h;minus[j]-=h
                        r.pose(q);r.lengths();r.pose(plus);lp=r.lengths();xp=work_samples(r,caps)
                        r.pose(q);r.lengths();r.pose(minus);lm=r.lengths();xm=work_samples(r,caps)
                        fd=-(lp-lm)/(2*h)
                        r.pose(q);reset=r.lengths()
                        for i,(name,c) in enumerate(zip(MUSCLES,caps)):
                            native=float(moment[i,j]);err=float(fd[i]-native)
                            row=dict(mask=mask,pose_deg=pair,muscle=name,coordinate=coord,h_rad=h,length_plus_m=float(lp[i]),length_minus_m=float(lm[i]),native_moment_m_per_rad=native,fd_m_per_rad=float(fd[i]),fd_minus_native_m_per_rad=err,reset_error_m=float(abs(reset[i]-center[i])),virtual_status=c["status"])
                            if c["status"]=="FIXED_STATION_CHORD":
                                vel=(xp[i]-xm[i])/(2*h)
                                vw=-float(np.sum(c["unit"]*np.diff(vel,axis=0)))
                                assert math.isfinite(vw)
                                row.update(virtual_m_per_rad=vw,virtual_minus_native_m_per_rad=vw-native,virtual_minus_fd_m_per_rad=vw-float(fd[i]),fixed_station_plus_world_m=xp[i].tolist(),fixed_station_minus_world_m=xm[i].tolist())
                            else:row["virtual_reason"]=c["reason"]
                            if mask in (0,15):
                                o=prior[mask,pair,name,coord,h]
                                prior_error=max(prior_error,abs(native-o["native_moment_arm_m_per_rad"]),abs(float(fd[i])-o["fd_m_per_rad"]))
                            rows.append(row)
            print("MASK",mask,"rows",len(rows),flush=True)
    assert p.model.read_bytes()==raw and len(rows)==16*20*6*2*2 and len(paths)==16*20*6
    assert len({(x["mask"],tuple(x["pose_deg"]),x["muscle"],x["coordinate"],x["h_rad"]) for x in rows})==len(rows)
    # Do not silently pass a replay mismatch. Report it as an explicit hold.
    summary=[]
    for mask in range(16):
        for h in H:
            rr=[x for x in rows if x["mask"]==mask and x["h_rad"]==h];vr=[x for x in rr if x["virtual_status"]=="FIXED_STATION_CHORD"]
            bad=[x for x in rr if abs(x["fd_minus_native_m_per_rad"])>M_GATE]
            summary.append(dict(mask=mask,h_rad=h,rows=len(rr),fd_fails=len(bad),max_fd_disagreement_m_per_rad=max(abs(x["fd_minus_native_m_per_rad"]) for x in rr),failed_muscles=sorted(set(x["muscle"] for x in bad)),virtual_rows=len(vr),virtual_held=len(rr)-len(vr),max_virtual_native_m_per_rad=max((abs(x["virtual_minus_native_m_per_rad"]) for x in vr),default=None),virtual_native_fails=sum(abs(x["virtual_minus_native_m_per_rad"])>M_GATE for x in vr),max_reset_m=max(x["reset_error_m"] for x in rr)))
    # Full factorial contrasts of the signed fine-step discrepancy per frozen case.
    fine={(x["mask"],tuple(x["pose_deg"]),x["muscle"],x["coordinate"]):x["fd_minus_native_m_per_rad"] for x in rows if x["h_rad"]==H[-1]}
    contrasts=[]
    for pair,name,coord in itertools.product(POSES,MUSCLES,COORDS):
        vals=np.array([fine[mask,pair,name,coord] for mask in range(16)])
        terms=[]
        for subset in range(1,16):
            signs=np.array([(-1.)**(subset.bit_count()-(mask&subset).bit_count()) for mask in range(16)])
            effect=float(np.mean(vals*signs))
            terms.append(dict(subset=subset,objects=[w for j,w in enumerate(WRAPS) if subset&(1<<j)],coefficient_m_per_rad=effect))
        contrasts.append(dict(pose_deg=pair,muscle=name,coordinate=coord,all_off=float(vals[0]),all_on=float(vals[15]),terms=terms))
    rec=dict(scope="Exact native Arm26 wrap-object factorial; fixed-station chord virtual work is a diagnostic on observed rigid-frame path stations, not an independent wrapping solver or biological force validation. Explicit unsupported API holds.",wrap_order=WRAPS,masks=variants,source=inv,rows=len(rows),path_rows=len(paths),prior_max_difference_m_per_rad=prior_error,prior_replay_pass=prior_error<1e-7,gate_m_per_rad=M_GATE,summary=summary,contrast_rows=len(contrasts))
    for n,v in (("observations",rows),("paths",paths),("factorial-contrasts",contrasts),("receipt",rec)):(out/(n+".json")).write_text(canon(v))
    print("R13 WRAP",canon({k:v for k,v in rec.items() if k not in ("source","masks")}))
if __name__=="__main__":main()
