"""I: calibrated synthetic RGB-D noise/occlusion factorial. The same image/depth
observations feed each ablation. Clean geometry and negative-z view are evaluation only."""
import sys,json,time,resource,hashlib
from pathlib import Path
import numpy as np
import cv2
from scipy.ndimage import generic_filter
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-four-lane"))
import recover as R
C=R.csg;N=R.N;Q=R.Q;XYZ=R.XYZ
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def fixtures():
    p,e=C.primitive,C.entry
    return {"eccentric-bored-block":[e(p("box",(.04,-.04,.02),(1.36,1.28,1.08))),e(p("cylinder",(.18,-.10,0),(.23,1.8)),"difference")],
      "offset-sphere-box":[e(p("sphere",(-.22,.08,.06),(.59,))),e(p("box",(.34,-.08,-.08),(.82,.68,.84)),"union")]}
def capture(a,axis,rng,path):
    m,d=R.project(a,axis,1)
    # Captured RGB with colored clutter, noise and an occluder. Depth code 0=unknown.
    rgb=np.zeros((N,N,3),float);rgb[:]=[51,62,85]
    rgb[m]=[55,175,214];rgb+=rng.normal(0,13,rgb.shape)
    clutter=rng.random((N,N))<.035;rgb[clutter&~m]=[45,61,210]
    dep=np.where(m,d+1,0).astype(int)
    noisy=m&(rng.random(m.shape)<.10);dep[noisy]+=rng.integers(-7,8,noisy.sum())
    dropout=m&(rng.random(m.shape)<.07);dep[dropout]=0
    # foreground occluder code is known in the control, not a real segmentation oracle
    oc=np.zeros_like(m);x=18+axis*2;y=12+axis*3;oc[x:x+5,y:y+18]=True
    rgb[oc]=[224,45,35];dep[oc]=0
    rgb=np.clip(rgb,0,255).astype(np.uint8);dep=np.clip(dep,0,N).astype(np.uint16)
    Image.fromarray(rgb).save(path/"rgb.png");Image.fromarray(dep).save(path/"depth.png")
    return m,d,oc
def small_components(m):
    n,l,stats,_=cv2.connectedComponentsWithStats(m.astype(np.uint8),8)
    keep=np.zeros(n,bool);keep[1:]=stats[1:,cv2.CC_STAT_AREA]>=5
    return keep[l]
def preprocess(path,seg,depfilter):
    rgb=np.asarray(Image.open(path/"rgb.png").convert("RGB")).astype(np.int16)
    depth=np.asarray(Image.open(path/"depth.png")).astype(float)-1
    unknown=(rgb[:,:,0]>150)&(rgb[:,:,0]>rgb[:,:,1]+70) if seg else np.zeros(depth.shape,bool)
    if seg:
        r,g,b=rgb.transpose(2,0,1);m=(g>r+40)&(b>r+40)&(g>110)
        m=cv2.morphologyEx(m.astype(np.uint8),cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))>0
        m=small_components(m)&~unknown
    else:m=rgb[:,:,2]>100
    valid=(depth>=0)&m&~unknown
    if depfilter:
        def med(x):
            q=x[x>=0];return np.median(q) if len(q)>=3 else -1
        medv=generic_filter(np.where(valid,depth,-1),med,size=3,mode="constant",cval=-1)
        # Suppress extreme observations; no depth inpainting of occluded regions.
        use=valid&(medv>=0);depth=np.where(use,medv,depth)
    return m,depth,valid,unknown
def volume(obs,depth_enabled):
    shape=(N,)*3;v=np.ones(shape,bool)
    for axis,(m,d,valid,u) in enumerate(obs):
        v&=R.hull(m|u,axis)
        if depth_enabled:
            k=np.arange(N).reshape(tuple(N if i==axis else 1 for i in range(3)))
            v&=(~np.expand_dims(valid,axis))|(k<=np.expand_dims(d,axis))
    return v
def calc(ref,field,hold):
    hm,hd=R.project(field,2,-1);mask,dd=hold;both=hm&mask
    return {"volume_iou":R.overlap(ref,field),"held_silhouette_iou":R.overlap(hm,mask),"held_depth_mae":float(np.mean(abs(hd[both]-dd[both]))*(Q[1]-Q[0])) if both.any() else None,"topology_match":C.topo(ref)==C.topo(field)}
def run(inp,out):
    t=time.monotonic();out.mkdir(parents=True,exist_ok=True);rng=np.random.default_rng(291137)
    methods={"rgb-only":(False,False,False),"raw-rgbd":(False,False,True),"segmented-rgbd":(True,False,True),"depth-filtered":(False,True,True),"combined":(True,True,True)}
    rows=[];board=Image.new("RGB",(1300,650),"#17232d");d=ImageDraw.Draw(board);d.text((10,10),"I | noisy calibrated RGB-D, mask/depth ablation, same CSG fitter",fill="white")
    for idx,(name,truth) in enumerate(fixtures().items()):
        folder=out/name;folder.mkdir();a=(C.eval_program(truth,XYZ)<0).reshape((N,)*3)
        caps=[];dirs=[]
        for ax in range(3):
            p=folder/f"view-{ax}";p.mkdir();dirs.append(p);caps.append(capture(a,ax,rng,p))
        hold=R.project(a,2,-1);Image.fromarray((hold[0]*255).astype(np.uint8)).save(folder/"held-mask.png")
        refmesh=R.mmesh(a);R.export(folder/"reference.obj",*refmesh)
        trainids=rng.choice(len(XYZ),6000,replace=False);validids=rng.choice(np.setdiff1d(np.arange(len(XYZ)),trainids),10000,replace=False)
        progs={};proxies={};allobs={}
        for name2,(seg,dep,enabled) in methods.items():
            obs=[preprocess(p,seg,dep) for p in dirs];allobs[name2]=obs
            for ax,(m,depth,valid,unknown) in enumerate(obs):
                np.savez_compressed(folder/f"{name2}-view-{ax}.npz",mask=m,depth=depth,valid=valid,unknown=unknown)
            proxy=volume(obs,enabled);proxies[name2]=proxy
            y=proxy.ravel();x=XYZ[trainids];yt=y[trainids];val=XYZ[validids];yv=y[validids];pool=C.library()
            p2=C.search(x,yt,pool,8,2);p3=C.search(x,yt,pool,8,3)
            candidates={"single":C.search(x,yt,pool,1,1),"two-refine":C.refine(p2,x,yt),"beam-refine":C.refine(p3,x,yt)}
            scores={k:R.overlap(C.eval_program(p,val)<0,yv) for k,p in candidates.items()}
            choose=max(scores,key=lambda k:(scores[k],-len(candidates[k]),k))
            progs[name2]={"program":candidates[choose],"candidates":candidates,"proxy_validation":scores,"chosen":choose,"segmentation":seg,"depth_filter":dep,"depth_enabled":enabled}
        dump(folder/"frozen.json",{"fixture":name,"methods":progs,"selection":"within each method only proxy validation, all pipeline variants predeclared; no post-test winner promotion","native_admission":False})
        y0=35+idx*305;im=Image.open(dirs[2]/"rgb.png").resize((155,155),Image.Resampling.NEAREST);board.paste(im,(6,y0+35));d.text((6,y0+210),name+"\nobserved RGB",fill="white")
        R.draw_mesh(board,(160,y0,180,245),*refmesh,np.zeros(3),90,False);d.text((170,y0+245),"Original",fill="white")
        results={}
        for j,(name2,config) in enumerate(methods.items()):
            p=progs[name2]["program"];b=(C.eval_program(p,XYZ)<0).reshape((N,)*3);pr=proxies[name2]
            bm=R.mmesh(b);pm=R.mmesh(pr)
            if bm is not None:R.export(folder/f"{name2}-recovered.obj",*bm)
            if pm is not None:R.export(folder/f"{name2}-proxy.obj",*pm)
            observations=[]
            for (m,depth,valid,u),(gt,gtdep,oc) in zip(allobs[name2],caps):
                evalmask=~oc;both=valid&gt&evalmask
                observations.append({"mask_iou_visible":R.overlap(m&evalmask,gt&evalmask),"depth_mae_cells":float(np.mean(abs(depth[both]-gtdep[both]))) if both.any() else None,"unknown_fraction":float(u.mean())})
            results[name2]={"observation":observations,"proxy":calc(a,pr,hold),"recovered":calc(a,b,hold),"native_admission":False}
            x=340+j*190
            if bm is not None:R.draw_mesh(board,(x,y0,185,245),*bm,np.zeros(3),90,False,(130,211,172))
            d.text((x,y0+244),name2+"\nIoU "+format(results[name2]["recovered"]["volume_iou"],".3f"),fill="white")
        rows.append({"fixture":name,"frozen_sha256":sha(folder/"frozen.json"),"reference_program":truth,"results":results})
    board.save(out/"comparison.png")
    dump(out/"receipt.json",{"schema":"oneirifact.preprocess-i/v1","scope":"original noisy calibrated synthetic RGB-D; no real photographs or learned monocular-depth claim","design":"2x2 robust foreground/unknown handling x median depth filtering + RGB-only baseline; all predeclared on same captures; CSG selected on proxy observations; true geometry and held camera measured after freeze","results":rows,"elapsed_s":time.monotonic()-t,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"native_admission":False})
if __name__=="__main__":run(Path(sys.argv[1]),Path(sys.argv[2]))
