"""Independent temporal reconstruction of original coded specialist graphs.
No held-frame observations or target lengths in fit/selection. Known correspondence
and grammar are explicit, not claims of real-world detection or native rig recovery.
"""
import argparse,hashlib,json,math,resource,subprocess,sys,time
from pathlib import Path
import numpy as np
from scipy.interpolate import PchipInterpolator
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-specialist"))
import kinematic_probe as prior
F=32;W=prior.W;HELD=list(range(7,11))+list(range(20,24))+list(range(29,32))
TRAIN=[k for k in range(F) if k not in HELD]
METHODS=["linear","pchip","harmonic","fk-pchip","fk-harmonic"]
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def norm(a):
    return a/np.maximum(np.linalg.norm(a,axis=-1,keepdims=True),1e-10)
def source(name,k):
    parents,rest=prior.PROFILES[name];rest=np.asarray(rest,float);p=np.zeros_like(rest)
    a=2*np.pi*k/F
    p[0]=rest[0]+np.array([.12*np.sin(a+.2)+.035*np.sin(2.3*a),.08*np.cos(a-.3),.025*np.sin(2*a+.2)])
    for i,j in enumerate(parents[1:],1):
        v=rest[i]-rest[j];amp=.13 if name=="plant" else .32
        # Nonidentical frequency and phase, slowly varying perturbation.
        theta=amp*np.sin(a+.39*i)+.065*np.cos(2*a-.27*i)
        phi=.17*np.cos(a-.56*i)+.035*np.sin(2.7*a+.15*i)
        c,s=np.cos(theta),np.sin(theta);R=np.array([[c,0,s],[0,1,0],[-s,0,c]])
        c,s=np.cos(phi),np.sin(phi);S=np.array([[c,-s,0],[s,c,0],[0,0,1]])
        p[i]=p[j]+S@R@v
    return p
def interpolate(ids,values,kind,query):
    ids=np.array(ids);query=np.asarray(query);v=np.asarray(values)
    if kind=="harmonic":
        # Fixed two harmonics, weak ridge on non-intercept; period predeclared.
        def design(q):
            a=2*np.pi*np.asarray(q)/F
            return np.column_stack([np.ones(len(a)),np.sin(a),np.cos(a),np.sin(2*a),np.cos(2*a)])
        A=design(ids);B=design(query);flat=v.reshape(len(ids),-1)
        coef=np.linalg.solve(A.T@A+np.diag([0,.02,.02,.04,.04]),A.T@flat)
        return (B@coef).reshape((len(query),)+v.shape[1:])
    q=np.clip(query,ids.min(),ids.max())
    if kind=="pchip":return PchipInterpolator(ids,v,axis=0)(q)
    flat=v.reshape(len(ids),-1)
    return np.stack([np.interp(q,ids,flat[:,i]) for i in range(flat.shape[1])],axis=1).reshape((len(query),)+v.shape[1:])
def predict(name,ids,known,method,query):
    par,_=prior.PROFILES[name]
    if not method.startswith("fk-"):return interpolate(ids,known,method,query)
    k=method[3:];root=interpolate(ids,known[:,0],k,query)
    vec=known[:,1:]-known[:,np.array(par[1:])]
    length=np.median(np.linalg.norm(vec,axis=-1),axis=0)
    direction=norm(interpolate(ids,norm(vec),k,query))
    # Explicitly reject degenerate interpolated directions instead of fabricating.
    if np.min(np.linalg.norm(direction,axis=-1))<.5:raise ValueError("degenerate interpolated direction")
    result=np.zeros((len(query),len(par),3));result[:,0]=root
    for i,j in enumerate(par[1:],1):result[:,i]=result[:,j]+direction[:,i-1]*length[i-1]
    return result
def observed(name,out):
    par,_=prior.PROFILES[name];arr=[];coverage=[]
    for k in TRAIN:
        obs=[]
        for v,P in enumerate(prior.CAMS[:3]):
            fn=out/f"input-{k:02d}-{v}.png"
            Image.fromarray(prior.render(name,P,source(name,k),k,v,True,True)).save(fn)
            obs.append(prior.detect(np.asarray(Image.open(fn)),len(par)))
        a=np.asarray(obs);arr.append(np.stack([prior.dlt(a[:,i]) for i in range(len(par))]))
        coverage.append(float(np.isfinite(a).all(-1).mean()))
    a=np.asarray(arr);raw=a.copy()
    for i in range(a.shape[1]):
        ok=np.isfinite(a[:,i]).all(-1)
        if ok.sum()<4:raise ValueError("underobserved marker")
        for j in range(3):a[:,i,j]=np.interp(TRAIN,np.array(TRAIN)[ok],a[ok,i,j])
    return a,raw,float(np.mean(coverage))
def score(a,b):return float(np.sqrt(np.mean(np.sum((a-b)**2,axis=-1))))
def evaluate(name,p,truth):
    par,_=prior.PROFILES[name]
    q=p[HELD];r=truth[HELD]
    rel=[];pix=[]
    for i,k in enumerate(HELD):
        rel.extend(np.abs(prior.lengths(par,q[i])-prior.lengths(par,r[i]))/np.maximum(prior.lengths(par,r[i]),1e-12))
        a,_=prior.project(prior.CAMS[3],q[i]);b,_=prior.project(prior.CAMS[3],r[i]);pix.extend(np.linalg.norm(a-b,axis=1))
    return {"joint_rmse":score(q,r),"length_relative_mae":float(np.mean(rel)),"held_camera_mean_px":float(np.mean(pix)),"held_camera_p95_px":float(np.quantile(pix,.95)),"terminal_gap_rmse":score(p[29:],truth[29:])}
def main(out):
    out.mkdir(parents=True,exist_ok=True);start=time.monotonic();rows=[]
    # Inner pseudo-gaps are observed discovery frames; never use true held labels.
    folds=[[2,3,4],[14,15,16],[26,27,28]]
    assert all(set(x)<=set(TRAIN) for x in folds)
    board=Image.new("RGB",(W*3+16,4*(W+34)+36),"#17232d");d=ImageDraw.Draw(board)
    for j,s in enumerate(["Original withheld","Signed image difference","Recovered motion"]):d.text((4+j*(W+4),10),s,fill="white")
    replay=[]
    for row,name in enumerate(prior.PROFILES):
        dr=out/name;dr.mkdir();known,raw,coverage=observed(name,dr)
        cv={}
        for method in METHODS:
            vals=[]
            for fold in folds:
                take=[i for i,k in enumerate(TRAIN) if k not in fold];test=[TRAIN.index(k) for k in fold]
                vals.append(score(predict(name,[TRAIN[i] for i in take],known[take],method,fold),known[test]))
            cv[method]=vals
        pick=min(METHODS,key=lambda k:(np.mean(cv[k]),k))
        predictions={k:predict(name,TRAIN,known,k,np.arange(F)) for k in METHODS}
        frozen={"train_frames":TRAIN,"held_frames":HELD,"folds":folds,"validation_rmse":cv,"choice":pick,"fixed_period":F,"known_grammar":prior.PROFILES[name][0],"selection":"pseudo-held discovery frames, no actual held observations"}
        dump(dr/"frozen.json",frozen)
        # Only now generate reference held state and score.
        ref=np.stack([source(name,k) for k in range(F)])
        result={k:evaluate(name,v,ref) for k,v in predictions.items()}
        k=9;gt=prior.render(name,prior.CAMS[3],ref[k],k,3,False);p=prior.render(name,prior.CAMS[3],predictions[pick][k],k,3,False)
        y=36+row*(W+34)
        for j,im in enumerate([gt,prior.overlay(gt,p),p]):board.paste(Image.fromarray(im),(4+j*(W+4),y))
        d.text((4,y+W+3),name+" | selected "+pick+" | RMSE %.4f"%result[pick]["joint_rmse"],fill="white")
        for tag,v in [("reference",ref),("linear",predictions["linear"]),("selected",predictions[pick])]:prior.glb(dr/f"{tag}-frame09.glb",name,v[k])
        np.savez_compressed(dr/"tracks.npz",reference=ref,observed=known,raw=raw,**{k.replace("-","_"):v for k,v in predictions.items()})
        rows.append({"profile":name,"selected":pick,"results":result,"observation_visibility":coverage,"frozen_sha256":hashlib.sha256((dr/"frozen.json").read_bytes()).hexdigest()})
        replay.append((name,ref,predictions[pick]))
    board.save(out/"comparison.png")
    # Actual synchronized playback from retained 3D tracks, held camera.
    import imageio_ffmpeg
    frames=[]
    for k in range(F):
        im=Image.new("RGB",(3*W,4*W+32),"#17232d");dr=ImageDraw.Draw(im)
        for j,s in enumerate(["Original","Missing / extra overlay","Reconstructed"]):dr.text((j*W+8,8),s,fill="white")
        for i,(name,a,b) in enumerate(replay):
            x=prior.render(name,prior.CAMS[3],a[k],k,3,False);y=prior.render(name,prior.CAMS[3],b[k],k,3,False)
            for j,q in enumerate([x,prior.overlay(x,y),y]):im.paste(Image.fromarray(q),(j*W,32+i*W))
        frames.append(np.asarray(im))
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{3*W}x{4*W+32}","-r","12","-i","-","-an","-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",str(out/"comparison.mp4")],input=np.ascontiguousarray(frames).tobytes(),check=True)
    rec={"scope":"original coded calibrated proxy trajectories; no real identity, native rig or physical claims","held":HELD,"held_camera":3,"results":rows,"elapsed_s":time.monotonic()-start,"peak_rss_kib":int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),"native_admission":False}
    dump(out/"receipt.json",rec);print("TEMPORAL",json.dumps(rec),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);a=p.parse_args();main(a.out)
