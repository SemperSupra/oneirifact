"""Fresh nonperiodic coded H/A/P/M trajectories, gaps and terminal extrapolation.
Known graph and correspondence are controls, not real tracking/anatomy."""
import argparse,hashlib,json,resource,subprocess,sys,time
from pathlib import Path
import numpy as np
from scipy.interpolate import PchipInterpolator
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-specialist"))
import kinematic_probe as prior
F=40;W=prior.W
HELD=list(range(8,12))+list(range(23,28))+list(range(37,40))
TRAIN=[i for i in range(F) if i not in HELD]
METHODS=["linear","velocity","pchip","fk-linear","fk-velocity","fk-pchip","project-velocity","project-pchip"]
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def norm(x):return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-10)
def source(name,k):
    par,rest=prior.PROFILES[name];rest=np.asarray(rest,float);p=np.zeros_like(rest)
    # Nonrepeating move / pause / reverse / turn. Event positions are generator
    # truth and are NOT passed to the reconstruction or selector.
    phase=np.interp(k,[0,6,10,16,22,25,29,39],[.25,1.1,1.8,1.8,3.2,2.1,3.6,5.1])
    dx=np.interp(k,[0,8,15,21,27,39],[-.12,.13,.13,-.08,-.16,.19])
    dy=np.interp(k,[0,11,18,27,39],[.09,-.06,-.15,-.15,.15])
    p[0]=rest[0]+np.array([dx,dy,.03*np.sin(phase)])
    for i,j in enumerate(par[1:],1):
        v=rest[i]-rest[j];amp=.14 if name=="plant" else .31
        theta=amp*np.sin(phase*(1+.025*i)+.39*i)+.08*np.cos(1.61*phase-.27*i)
        phi=.18*np.cos(.72*phase-.56*i)+.05*np.sin(2.7*phase+.15*i)
        c,s=np.cos(theta),np.sin(theta);R=np.array([[c,0,s],[0,1,0],[-s,0,c]])
        c,s=np.cos(phi),np.sin(phi);S=np.array([[c,-s,0],[s,c,0],[0,0,1]])
        p[i]=p[j]+S@R@v
    return p
def interp(ids,values,method,query):
    ids=np.asarray(ids);query=np.asarray(query);v=np.asarray(values);flat=v.reshape(len(ids),-1);q=np.clip(query,ids[0],ids[-1])
    if method.startswith("harmonic-"):
        period=float(method.split("-")[1])
        def X(t):
            a=2*np.pi*t/period
            return np.column_stack([np.ones(len(a)),np.sin(a),np.cos(a),np.sin(2*a),np.cos(2*a)])
        A=X(ids);B=X(query);coef=np.linalg.solve(A.T@A+np.diag([0,.04,.04,.08,.08]),A.T@flat)
        return (B@coef).reshape((len(q),)+v.shape[1:])
    if method=="pchip":return PchipInterpolator(ids,v,axis=0)(q)
    out=np.stack([np.interp(q,ids,flat[:,i]) for i in range(flat.shape[1])],axis=1)
    if method=="velocity":
        # Robust bounded endpoint slope; cap extrapolation horizon at 3
        # frames, freeze beyond. No event oracle.
        tail=np.diff(flat[-4:],axis=0)/np.diff(ids[-4:])[:,None]
        head=np.diff(flat[:4],axis=0)/np.diff(ids[:4])[:,None]
        cap=np.quantile(np.abs(np.diff(flat,axis=0)/np.diff(ids)[:,None]),.9,axis=0)
        end=np.clip(np.median(tail,axis=0),-cap,cap);begin=np.clip(np.median(head,axis=0),-cap,cap)
        out+=np.clip(query-ids[-1],0,3)[:,None]*end
        out+=np.clip(query-ids[0],-3,0)[:,None]*begin
    return out.reshape((len(q),)+v.shape[1:])
def predict(name,ids,known,method,query):
    par,_=prior.PROFILES[name]
    if method.startswith("project-"):
        m=method[8:]
        out=interp(ids,known,m,query)
        v=known[:,1:]-known[:,np.array(par[1:])]
        lengths=np.median(np.linalg.norm(v,axis=-1),axis=0)
        # Project absolute predictions onto shared-length graph, retaining
        # predicted root; deterministic forward traversal, no physical dynamics.
        raw=out.copy()
        for i,j in enumerate(par[1:],1):
            direction=norm(raw[:,i]-out[:,j])
            if np.min(np.linalg.norm(direction,axis=-1))<.5:raise ValueError("degenerate projection")
            out[:,i]=out[:,j]+lengths[i-1]*direction
        return out
    if not method.startswith("fk-"):return interp(ids,known,method,query)
    m=method[3:];v=known[:,1:]-known[:,np.array(par[1:])]
    lengths=np.median(np.linalg.norm(v,axis=-1),axis=0)
    dirs=norm(interp(ids,norm(v),m,query))
    assert np.min(np.linalg.norm(dirs,axis=-1))>.5
    out=np.zeros((len(query),len(par),3));out[:,0]=interp(ids,known[:,0],m,query)
    for i,j in enumerate(par[1:],1):out[:,i]=out[:,j]+lengths[i-1]*dirs[:,i-1]
    return out
def observations(name,dr):
    par,_=prior.PROFILES[name];arr=[];visibility=[]
    for k in TRAIN:
        obs=[]
        for v,P in enumerate(prior.CAMS[:3]):
            im=prior.render(name,P,source(name,k),k,v,True,True)
            p=dr/f"input-{k:02d}-{v}.png";Image.fromarray(im).save(p);obs.append(prior.detect(np.asarray(Image.open(p)),len(par)))
        a=np.asarray(obs);arr.append(np.stack([prior.dlt(a[:,i]) for i in range(len(par))]));visibility.append(float(np.isfinite(a).all(-1).mean()))
    a=np.asarray(arr);raw=a.copy()
    for i in range(a.shape[1]):
        ok=np.isfinite(a[:,i]).all(-1);assert ok.sum()>=4
        for j in range(3):a[:,i,j]=np.interp(TRAIN,np.array(TRAIN)[ok],a[ok,i,j])
    return a,raw,float(np.mean(visibility))
def rms(a,b):return float(np.sqrt(np.mean(np.sum((a-b)**2,axis=-1))))
def evaluate(name,p,ref):
    par,_=prior.PROFILES[name];h=p[HELD];g=ref[HELD];errs=[];pix=[]
    for k,a,b in zip(HELD,h,g):
        l=prior.lengths(par,b);errs.extend(abs(prior.lengths(par,a)-l)/np.maximum(l,1e-12))
        uv,_=prior.project(prior.CAMS[3],a);gt,_=prior.project(prior.CAMS[3],b);pix.extend(np.linalg.norm(uv-gt,axis=1))
    return {"joint_rmse":rms(h,g),"length_relative_mae":float(np.mean(errs)),"held_camera_mean_px":float(np.mean(pix)),"terminal_rmse":rms(p[37:],ref[37:])}
def main(out):
    out.mkdir(parents=True,exist_ok=True);start=time.monotonic();rows=[];replay=[]
    folds=[[2,3,4,5],[15,16,17,18],[20,21,22],[33,34,35,36]]
    assert all(set(f)<=set(TRAIN) for f in folds)
    board=Image.new("RGB",(3*W+16,4*(W+34)+36),"#17232d");d=ImageDraw.Draw(board)
    for j,s in enumerate(["Original hidden time","Difference","Recovered motion"]):d.text((4+j*(W+4),10),s,fill="white")
    for row,name in enumerate(prior.PROFILES):
        dr=out/name;dr.mkdir();known,raw,visibility=observations(name,dr)
        cv={};error_bands={};gap_bands={}
        for method in METHODS:
            vals=[];errors=[];interior_errors=[];terminal_errors=[]
            for fold in folds:
                ii=[i for i,k in enumerate(TRAIN) if k not in fold];test=[TRAIN.index(k) for k in fold]
                pred=predict(name,[TRAIN[i] for i in ii],known[ii],method,fold)
                vals.append(rms(pred,known[test]));err=np.linalg.norm(pred-known[test],axis=-1).ravel();errors.extend(err);(terminal_errors if max(fold)>max(TRAIN[i] for i in ii) else interior_errors).extend(err)
            cv[method]=vals;error_bands[method]=float(np.quantile(errors,.90));gap_bands[method]={"interior":float(np.quantile(interior_errors,.90)),"terminal":float(np.quantile(terminal_errors,.90))}
        # Require the predicted segment lengths to agree with an observed
        # morphology estimate, not true held lengths. Select only on observed CV.
        par,_=prior.PROFILES[name]
        target=np.median([prior.lengths(par,v) for v in known],axis=0)
        def observed_length_error(method):
            errs=[]
            for fold in folds:
                ii=[i for i,k in enumerate(TRAIN) if k not in fold]
                fit_target=np.median([prior.lengths(par,known[i]) for i in ii],axis=0)
                pred=predict(name,[TRAIN[i] for i in ii],known[ii],method,fold)
                errs.extend(np.abs(np.array([prior.lengths(par,v) for v in pred])-fit_target)/np.maximum(fit_target,1e-12))
            return float(np.mean(errs))
        lens={m:observed_length_error(m) for m in METHODS}
        eligible=[m for m in METHODS if lens[m]<=.01]
        choice=min(eligible,key=lambda m:(np.mean(cv[m]),m)) if eligible else None
        assert choice is not None
        predictions={m:predict(name,TRAIN,known,m,np.arange(F)) for m in METHODS}
        frozen={"train":TRAIN,"held":HELD,"folds":folds,"validation_rmse":cv,"pseudo_gap_p90_world":error_bands,"gap_conditioned_p90_world":gap_bands,"observed_length_errors":lens,"eligible":eligible,"choice":choice,"selection":"discovery-only CV, <=1% observed shared length gate, no known period"}
        dump(dr/"frozen.json",frozen)
        ref=np.stack([source(name,k) for k in range(F)])
        results={m:evaluate(name,p,ref) for m,p in predictions.items()}
        e=np.linalg.norm(predictions[choice][HELD]-ref[HELD],axis=-1)
        # Diagnostic coverage only, no calibrated confidence claim.
        coverage=float((e<=np.array([gap_bands[choice]["terminal" if k>max(TRAIN) else "interior"] for k in HELD])[:,None]).mean())
        k=25;a=prior.render(name,prior.CAMS[3],ref[k],k,3,False);b=prior.render(name,prior.CAMS[3],predictions[choice][k],k,3,False)
        y=36+row*(W+34)
        for j,im in enumerate([a,prior.overlay(a,b),b]):board.paste(Image.fromarray(im),(4+j*(W+4),y))
        d.text((4,y+W+4),name+" | "+choice+" | hidden RMSE %.4f"%results[choice]["joint_rmse"],fill="white")
        for tag,p in [("reference",ref),("linear",predictions["linear"]),("selected",predictions[choice])]:prior.glb(dr/f"{tag}-frame25.glb",name,p[k])
        np.savez_compressed(dr/"tracks.npz",reference=ref,raw=raw,observed=known,**{k.replace("-","_"):v for k,v in predictions.items()})
        rows.append({"profile":name,"choice":choice,"results":results,"pseudo_gap_band_coverage":coverage,"visibility":visibility,"frozen_sha256":hashlib.sha256((dr/"frozen.json").read_bytes()).hexdigest()})
        replay.append((name,ref,predictions[choice]))
    board.save(out/"comparison.png")
    import imageio_ffmpeg
    frames=[]
    for k in range(F):
        im=Image.new("RGB",(3*W,4*W+32),"#17232d");d=ImageDraw.Draw(im)
        for j,t in enumerate(["Original","Difference","Recovered"]):d.text((8+j*W,8),t,fill="white")
        for i,(name,a,b) in enumerate(replay):
            x=prior.render(name,prior.CAMS[3],a[k],k,3,False);y=prior.render(name,prior.CAMS[3],b[k],k,3,False)
            for j,p in enumerate([x,prior.overlay(x,y),y]):im.paste(Image.fromarray(p),(j*W,32+i*W))
        frames.append(np.asarray(im))
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{3*W}x{4*W+32}","-r","12","-i","-","-an","-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",str(out/"comparison.mp4")],input=np.ascontiguousarray(frames).tobytes(),check=True)
    rec={"scope":"original nonperiodic coded proxies, known geometry grammar and calibration; no real motion or native acceptance","held":HELD,"results":rows,"elapsed_s":time.monotonic()-start,"peak_rss_kib":int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),"native_admission":False}
    dump(out/"receipt.json",rec);print("IRREGULAR",json.dumps(rec),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);a=p.parse_args();main(a.out)
