"""Three independent bounded recovery controls. Public original/calibrated synthetic
or previously admitted CC0 source only. Candidate JSON is research IR, NOT Foundry.
"""
import argparse,hashlib,io,json,math,subprocess,sys,time,resource,zipfile
from pathlib import Path
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from scipy.interpolate import PchipInterpolator
from PIL import Image,ImageDraw,ImageFont
from skimage.measure import marching_cubes
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"inverse-r201"))
import fit as meshfit
sys.path.insert(0,str(ROOT/"inverse-r203"))
import sequence_bakeoff as csg
sys.path.insert(0,str(ROOT/"inverse-r226"))
import spatial_ablation as spatial
PIN="5f687d3862302193e12daf972721f7fa4279eccc4cfa12339585be932f50bcb2"
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def export(path,v,f):
    trimesh.Trimesh(vertices=v,faces=f,process=False).export(path)
def overlap(a,b):return float(np.count_nonzero(a&b)/max(np.count_nonzero(a|b),1))
def distance(a,b):
    if not len(a) or not len(b):return {"status":"EMPTY","coverage_2pct":0.0,"symmetric_rmse":None,"p95":None}
    x=cKDTree(a).query(b)[0];y=cKDTree(b).query(a)[0]
    return {"coverage_2pct":float(min((x<=.02).mean(),(y<=.02).mean())),"symmetric_rmse":float(np.sqrt((np.mean(x*x)+np.mean(y*y))/2)),"p95":float(max(np.quantile(x,.95),np.quantile(y,.95)))}
def draw_mesh(im,rect,v,f,center,scale,yup=True,color=(150,206,220)):
    x,y,w,h=rect;d=ImageDraw.Draw(im);a,b=.58,.38
    p=(v-center).copy()
    if not yup:p=p[:,[0,2,1]]*np.array([1,1,-1])
    R=np.array([[np.cos(a),0,np.sin(a)],[0,1,0],[-np.sin(a),0,np.cos(a)]])
    T=np.array([[1,0,0],[0,np.cos(b),-np.sin(b)],[0,np.sin(b),np.cos(b)]])
    p=p@R.T@T.T;xy=np.column_stack((x+w/2+p[:,0]*scale,y+h/2-p[:,1]*scale))
    tri=p[f];n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);n/=np.maximum(np.linalg.norm(n,axis=1)[:,None],1e-10)
    shade=.4+.6*np.abs(n@np.array([.3,.4,.866]))
    for k in np.argsort(tri[:,:,2].mean(1)):
        d.polygon([tuple(q) for q in xy[f[k]]],fill=tuple(int(t*shade[k]) for t in color))
def mesh_lane(root,out):
    src=root/"15229781019.zip";assert sha(src)==PIN
    with zipfile.ZipFile(src) as z:
        assert z.testzip() is None;raw=z.read("normalized.glb");receipt=json.loads(z.read("receipt.json"))
        assert hashlib.sha256(raw).hexdigest()==receipt["files"]["normalized.glb"]
    (out/"original.glb").write_bytes(raw);dump(out/"source-receipt.json",receipt)
    parts=meshfit.read_glb(raw);v=[];f=[];offset=0
    for a,b in parts.values():v.append(a);f.append(b+offset);offset+=len(a)
    v=np.concatenate(v);f=np.concatenate(f)
    source=trimesh.Trimesh(vertices=v,faces=f,process=False)
    adapters={}
    for ext in ("obj","ply","glb"):
        path=out/f"original-adapter.{ext}";source.export(path)
        loaded=trimesh.load(path,force="mesh",process=False)
        dist1=cKDTree(v).query(loaded.vertices)[0];dist2=cKDTree(loaded.vertices).query(v)[0]
        adapters[ext]={"sha256":sha(path),"vertices":len(loaded.vertices),"faces":len(loaded.faces),"bidirectional_max_vertex_error":float(max(dist1.max(),dist2.max())),"face_count_equal":bool(len(loaded.faces)==len(f))}
    train=meshfit.sample(v,f,20000,110);train=train[train[:,0]<=.10]
    val=meshfit.sample(v,f,18000,111);val=val[val[:,0]<=.10]
    test=meshfit.sample(v,f,24000,112);test=test[test[:,0]>.10]
    assert min(len(train),len(val),len(test))>500
    trimesh.PointCloud(train).export(out/"observed-points.ply")
    # No source mesh faces, full bounds or held vertices supplied to fitter.
    proposals={};models={}
    for family,pts in [("observed",train),("symmetry-prior",np.concatenate([train,train*np.array([-1,1,1])]))]:
        for kind,pv,pf,params in meshfit.proposals(pts,np.empty((0,3),int),pts):
            name=family+"-"+kind
            obs=meshfit.sample(pv,pf,16000,113);obs=obs[obs[:,0]<=.10]
            proposals[name]={"parameters":params,"observed_validation":distance(val,obs),"family":family,"primitive":kind}
            models[name]=(pv,pf)
    ok=[k for k,r in proposals.items() if r["observed_validation"]["symmetric_rmse"] is not None]
    choice=min(ok,key=lambda k:(proposals[k]["observed_validation"]["symmetric_rmse"],k))
    frozen={"source_sha256":hashlib.sha256(raw).hexdigest(),"split":"x>.10 never supplied to fit/validation; normalized R200 frame","observed_train":len(train),"observed_validation":len(val),"candidate_parameters":proposals,"selected":choice,"schema":"oneirifact.research-primitive/v1","native_admission":False}
    dump(out/"frozen.json",frozen)
    target_topology=meshfit.topology(v,f);rows={}
    for name,(pv,pf) in models.items():
        pts=meshfit.sample(pv,pf,24000,114);pts=pts[pts[:,0]>.10]
        m=distance(test,pts);top=meshfit.topology(pv,pf)
        rows[name]={"held_surface":m,"topology":top,"geometry_screen":bool(top==target_topology and m["coverage_2pct"]>=.95)}
        export(out/f"{name}.obj",pv,pf)
    pv,pf=models[choice];export(out/"selected.glb",pv,pf)
    center=(v.max(0)+v.min(0))/2;span=max(np.ptp(v,axis=0).max(),np.ptp(pv,axis=0).max());im=Image.new("RGB",(960,470),"#17232d");d=ImageDraw.Draw(im)
    d.text((12,12),"R200 Avocado (CC0) | original / inferred | spatially withheld x > .10",fill="white")
    draw_mesh(im,(10,40,465,390),v,f,center,320/span)
    draw_mesh(im,(485,40,465,390),pv,pf,center,320/span,color=(130,211,172))
    d.text((20,440),"Original normalized mesh",fill="white");d.text((490,440),choice,fill="white");im.save(out/"comparison.png")
    return {"scope":"existing CC0 textured model, not verified raw scan; source-sampled 3D geometry only","source_archive_sha256":PIN,"adapters":adapters,"chosen":choice,"original_topology":target_topology,"held_surface_points":len(test),"frozen_sha256":sha(out/"frozen.json"),"results":rows,"source_fallback":not rows[choice]["geometry_screen"],"native_admission":False}
N=48
Q=np.linspace(-1.15,1.15,N)
XYZ=np.stack(np.meshgrid(Q,Q,Q,indexing="ij"),-1).reshape(-1,3)
def image_truth():
    p,e=csg.primitive,csg.entry
    return {"drilled-block":[e(p("box",(.03,-.07,.02),(1.40,1.12,1.14))),e(p("cylinder",(.16,-.11,0),(.26,1.85)),"difference")],
      "asymmetric-compound":[e(p("sphere",(-.25,0,0),(.57,))),e(p("box",(.28,.05,-.12),(.94,.72,.74)),"union")]}
def project(a,axis,sign):
    ar=np.moveaxis(a,axis,0);mask=ar.any(0)
    idx=(N-1-np.argmax(ar[::-1],axis=0)) if sign>0 else np.argmax(ar,axis=0)
    return mask,np.where(mask,idx,-1)
def render_image(a,axis,sign,path):
    mask,idx=project(a,axis,sign)
    rgb=np.zeros((*mask.shape,3),np.uint8);rgb[:]=[18,28,41]
    shade=np.clip(90+(idx+1)*2,0,225).astype(np.uint8)
    rgb[mask]=np.column_stack([shade[mask],np.minimum(250,shade[mask].astype(int)+35),np.full(mask.sum(),225)])
    Image.fromarray(rgb).save(path)
    dep=np.where(mask,idx+1,0).astype(np.uint16);Image.fromarray(dep).save(path.with_name(path.stem+"-depth.png"))
def read_image(path):
    rgb=np.asarray(Image.open(path).convert("RGB"));m=rgb[:,:,2]>100
    depth=np.asarray(Image.open(path.with_name(path.stem+"-depth.png"))).astype(int)-1
    assert np.array_equal(depth>=0,m)
    return m,depth
def hull(m,axis):
    return np.broadcast_to(np.expand_dims(m,axis),(N,)*3)
def carve(m,d,axis,sign,thickness=None):
    k=np.arange(N).reshape(tuple(N if i==axis else 1 for i in range(3)));D=np.expand_dims(d,axis)
    keep=(k<=D) if sign>0 else (k>=D)
    if thickness is not None:keep&=(k>=D-thickness) if sign>0 else (k<=D+thickness)
    return hull(m,axis)&keep
def mmesh(mask):
    if not mask.any():return None
    step=float(Q[1]-Q[0]);v,f,_,_=marching_cubes(np.pad(mask.astype(np.float32),1),.5,spacing=(step,)*3,allow_degenerate=False);v+=Q[0]-step
    return v,f
def image_lane(out):
    rng=np.random.default_rng(361);rows=[]
    methods=["RGB-single","RGBD-single","RGB-multi","RGBD-multi"]
    im=Image.new("RGB",(1100,780),"#17232d");d=ImageDraw.Draw(im)
    d.text((10,10),"Calibrated synthetic image inverse recovery | observed input / recovered proxy-derived CSG",fill="white")
    for row,(name,program) in enumerate(image_truth().items()):
        folder=out/name;folder.mkdir();a=(csg.eval_program(program,XYZ)<0).reshape((N,)*3)
        # Source-only capture stage. No true occupancy provided to recovery.
        for ax in range(3):render_image(a,ax,1,folder/f"view-{ax}.png")
        render_image(a,2,-1,folder/"held-view.png")
        obs=[read_image(folder/f"view-{ax}.png") for ax in range(3)]
        m,dep=obs[2];r=np.argwhere(m);thick=int(max(2,min(np.ptp(r,axis=0))*.8))
        proxy={"RGB-single":hull(m,2),"RGBD-single":carve(m,dep,2,1,thick),
           "RGB-multi":np.logical_and.reduce([hull(o[0],ax) for ax,o in enumerate(obs)]),
           "RGBD-multi":np.logical_and.reduce([carve(o[0],o[1],ax,1) for ax,o in enumerate(obs)])}
        frozen={};fits={}
        train_ids=rng.choice(len(XYZ),6500,replace=False)
        val_ids=rng.choice(np.setdiff1d(np.arange(len(XYZ)),train_ids),10000,replace=False)
        for meth,pr in proxy.items():
            y=pr.ravel();tr=XYZ[train_ids];tv=y[train_ids];va=XYZ[val_ids];vv=y[val_ids]
            pool=csg.library()
            a1=csg.search(tr,tv,pool,1,1);a2=csg.search(tr,tv,pool,8,2);a3=csg.search(tr,tv,pool,8,3)
            cand={"single":a1,"two-refine":csg.refine(a2,tr,tv),"beam-refine":csg.refine(a3,tr,tv)}
            scores={k:overlap(csg.eval_program(p,va)<0,vv) for k,p in cand.items()}
            pick=max(scores,key=lambda k:(scores[k],-len(cand[k]),k))
            fits[meth]=cand[pick];frozen[meth]={"proxy_candidates":cand,"proxy_validation":scores,"chosen":pick,"program":cand[pick],"single_depth_thickness_prior_cells":thick if meth=="RGBD-single" else None}
        dump(folder/"frozen.json",frozen)
        # Independent negative-Z held image and original 3D evaluation only now.
        holdmask,holddepth=read_image(folder/"held-view.png")
        truth_mesh=mmesh(a);export(folder/"reference.obj",*truth_mesh)
        result={}
        y0=40+row*365
        src=Image.open(folder/"view-2.png").resize((155,155),Image.Resampling.NEAREST);im.paste(src,(10,y0+45))
        draw_mesh(im,(170,y0,180,300),*truth_mesh,np.zeros(3),90,False)
        d.text((10,y0+215),name,fill="white");d.text((182,y0+300),"Reference 3D",fill="white")
        for j,meth in enumerate(methods):
            p=fits[meth];b=(csg.eval_program(p,XYZ)<0).reshape((N,)*3);pr=proxy[meth]
            vm=mmesh(b);pm=mmesh(pr)
            if vm is not None:export(folder/f"{meth}-recovered.obj",*vm)
            if pm is not None:export(folder/f"{meth}-proxy.obj",*pm)
            hm,hd=project(b,2,-1);both=hm&holdmask
            result[meth]={"proxy_volume_iou":overlap(a,pr),"recovered_volume_iou":overlap(a,b),"held_silhouette_iou":overlap(hm,holdmask),"held_depth_mae_normalized":float(np.mean(np.abs(hd[both]-holddepth[both]))*(Q[1]-Q[0])) if both.any() else None,"topology_match":csg.topo(a)==csg.topo(b),"candidate":frozen[meth]["chosen"],"native_admission":False}
            x=350+j*185
            if vm is not None:draw_mesh(im,(x,y0,180,300),*vm,np.zeros(3),90,False,(128,211,172))
            d.text((x+4,y0+295),meth+"\nIoU "+format(result[meth]["recovered_volume_iou"],".3f"),fill="white")
        rows.append({"fixture":name,"results":result,"frozen_sha256":sha(folder/"frozen.json"),"reference_program":program})
    im.save(out/"comparison.png")
    return {"scope":"original synthetic calibrated orthographic RGB and 16-bit depth; not photographs or learned monocular depth","camera_protocol":"positive x/y/z observed, negative z held; known axis calibration, foreground extracted from RGB","proxy":"single silhouette extrusion / guessed thickness depth / multi-silhouette hull / multi-depth free-space carve; unknown regions inferred","selection":"only proxy occupancy labels and independent proxy validation, true 3D + held view evaluated after freeze","grid":N,"results":rows,"native_admission":False}
W=256;FPS=12;FRAMES=48
PALETTE={"torso":[73,173,224],"head":[224,187,80],"arm-L":[230,116,100],"arm-R":[133,203,110],"leg-L":[163,123,223],"leg-R":[229,142,195],"moving-object":[51,204,182],"wall-object":[170,185,200]}
BG=np.array([18,28,41],np.uint8)
def reference_motion(k):
    t=2*np.pi*k/(FRAMES-1);x=.19*np.sin(t);y=.12*np.cos(t);z=.05
    return {"torso":[x,y,z+.12,.18,.13,.27],
      "head":[x,y,z+.49,.115,.115,.14],
      "arm-L":[x-.27-.065*np.sin(t),y+.08*np.sin(t),z+.13+.14*np.cos(t),.10,.085,.21],
      "arm-R":[x+.27+.065*np.sin(t),y-.08*np.sin(t),z+.13-.14*np.cos(t),.10,.085,.21],
      "leg-L":[x-.10,y+.09*np.sin(t),z-.30,.085,.09,.23],
      "leg-R":[x+.10,y-.09*np.sin(t),z-.30,.085,.09,.23],
      "moving-object":[.58*np.sin(t+.8),.52-.20*np.cos(t),-.36+.09*np.sin(2*t),.115,.12,.12],
      "wall-object":[-.72,-.60,.02,.12,.18,.50]}
def axes(view):
    return ((0,2,1) if view==0 else (1,2,0) if view==1 else (0,1,2))
def raster(state,view):
    u,v,d=axes(view);scale=W/2.30;im=Image.new("RGB",(W,W),tuple(BG));draw=ImageDraw.Draw(im)
    for name,p in sorted(state.items(),key=lambda a:a[1][d]):
        c=np.asarray(p[:3]);r=np.asarray(p[3:]);cx=W/2+c[u]*scale;cy=W/2-c[v]*scale
        draw.ellipse((cx-r[u]*scale,cy-r[v]*scale,cx+r[u]*scale,cy+r[v]*scale),fill=tuple(PALETTE[name]))
    return np.asarray(im)
def encode_video(path,frames,w=W,h=W):
    a=np.ascontiguousarray(np.stack(frames),dtype=np.uint8)
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r",str(FPS),"-i","-","-an","-c:v","libx264","-pix_fmt","yuv420p","-crf","15","-movflags","+faststart",str(path)],input=a.tobytes(),check=True)
def decode_video(path):
    p=subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-i",str(path),"-f","rawvideo","-pix_fmt","rgb24","-"],stdout=subprocess.PIPE,check=True)
    a=np.frombuffer(p.stdout,np.uint8).reshape(-1,W,W,3);assert len(a)==FRAMES
    return a
def labels(rgb):
    names=list(PALETTE);a=rgb.astype(float);palette=np.array([PALETTE[k] for k in names]+[BG.tolist()],float)
    dist=np.sum((a[:,:,None,:]-palette[None,None,:,:])**2,axis=-1);return np.argmin(dist,axis=-1)
def measurements(rgb,view):
    lab=labels(rgb);u,v,d=axes(view);scale=W/2.30;out={}
    for i,name in enumerate(PALETTE):
        y,x=np.where(lab==i)
        if len(x)<24:continue
        # Robust bbox limits on observed visible pixels; no full mask oracle.
        x0,x1=np.quantile(x,[.01,.99]);y0,y1=np.quantile(y,[.01,.99])
        out[name]={u:[float(((x0+x1)/2-W/2)/scale),float((x1-x0+1)/2/scale)],v:[float((W/2-(y0+y1)/2)/scale),float((y1-y0+1)/2/scale)]}
    return out
def reconstruct_tracks(decoded,method):
    train=[k for k in range(FRAMES) if k%4!=2]
    tracks={n:[] for n in PALETTE}
    for k in train:
        ms=[measurements(decoded[view][k],view) for view in range(2 if method=="two-view" else 1)]
        for name in PALETTE:
            vals=[[] for _ in range(3)]
            for m in ms:
                for axis,x in m.get(name,{}).items():vals[axis].append(x)
            if not vals[0] or not vals[2]:continue
            x=[np.mean(v,axis=0).tolist() if v else None for v in vals]
            if x[1] is None:x[1]=[0.,float(x[0][1])]
            p=[v[0] for v in x]+[max(.025,v[1]) for v in x]
            tracks[name].append((k,p))
    states=[{} for _ in range(FRAMES)]
    for name,obs in tracks.items():
        if len(obs)<4:continue
        k=np.array([r[0] for r in obs]);a=np.array([r[1] for r in obs])
        # Persistent geometry radius from observed median, shape not per-frame ground truth.
        rad=np.median(a[:,3:],axis=0)
        centers=PchipInterpolator(k,a[:,:3],axis=0)(np.clip(np.arange(FRAMES),k.min(),k.max()))
        for i in range(FRAMES):states[i][name]=[float(x) for x in np.r_[centers[i],rad]]
    return states,tracks
def replay_mesh(path,state):
    chunks=[]
    for name,p in state.items():
        m=trimesh.creation.icosphere(subdivisions=2,radius=1);m.vertices=m.vertices*np.asarray(p[3:])+np.asarray(p[:3]);m.visual.face_colors=np.r_[PALETTE[name],255];chunks.append(m)
    if chunks:trimesh.util.concatenate(chunks).export(path)
def video_lane(out):
    ref=[reference_motion(k) for k in range(FRAMES)]
    dump(out/"reference-scene.json",{"schema":"oneirifact.research-temporal/v1","fps":FPS,"frames":ref,"camera":"three calibrated orthographic axes","origin":"original analytic articulated proxy and rigid objects"})
    for view in range(3):encode_video(out/f"original-view-{view}.mp4",[raster(s,view) for s in ref])
    # Fitter receives only two decoded source videos + fixed calibration/palette.
    decoded=[decode_video(out/f"original-view-{i}.mp4") for i in (0,1)]
    models={}
    for meth in ("one-view","two-view"):
        states,tracks=reconstruct_tracks(decoded,meth);models[meth]=states
        dump(out/f"{meth}-frozen.json",{"schema":"oneirifact.research-temporal/v1","fps":FPS,"method":meth,"observations":tracks,"frames":states,"held_frames":[k for k in range(FRAMES) if k%4==2],"native_admission":False})
    # Predeclare two-view output before withheld camera/temporal test.
    pick="two-view";held=decode_video(out/"original-view-2.mp4");truth_views=decoded+[held]
    metrics={}
    for meth,states in models.items():
        allrows=[]
        for view,original in enumerate(truth_views):
            vals=[]
            for k,s in enumerate(states):
                a=labels(original[k]);b=labels(raster(s,view));fg=len(PALETTE)
                m=a!=fg;n=b!=fg
                vals.append({"frame":k,"silhouette_iou":overlap(m,n),"part_agreement":float((a[m|n]==b[m|n]).mean()) if (m|n).any() else 0.})
            hold=[x for x in vals if x["frame"]%4==2]
            allrows.append({"view":view,"held_view":view==2,"all_mean_iou":float(np.mean([x["silhouette_iou"] for x in vals])),"held_frame_mean_iou":float(np.mean([x["silhouette_iou"] for x in hold])),"held_frame_part_agreement":float(np.mean([x["part_agreement"] for x in hold])),"frames":vals})
        errors=[np.linalg.norm(np.array(s[n][:3])-np.array(ref[k][n][:3])) for k,s in enumerate(states) if k%4==2 for n in s]
        metrics[meth]={"views":allrows,"held_center_rmse":float(np.sqrt(np.mean(np.square(errors)))) if errors else None,"persistent_parts":len(states[0])}
        replay_mesh(out/f"{meth}-frame24.glb",states[24])
    replay_mesh(out/"original-frame24.glb",ref[24])
    # Actual synchronized replay of the held view, not generated video interpolation.
    originals=[];replays=[];overlays=[];comparison=[]
    for k,s in enumerate(models[pick]):
        a=held[k];b=raster(s,2);aa=labels(a);bb=labels(b);fg=len(PALETTE)
        m=aa!=fg;n=bb!=fg;middle=(a.astype(float)*.55+b.astype(float)*.45).astype(np.uint8)
        middle[m&~n]=[69,200,245];middle[n&~m]=[255,137,80];middle[m&n&(aa!=bb)]=[205,116,222]
        originals.append(a);replays.append(b);overlays.append(middle)
        canvas=Image.new("RGB",(3*W,W+48),"#17232d");d=ImageDraw.Draw(canvas)
        for j,(label_,pix) in enumerate([("ORIGINAL / held camera",a),("OVERLAY / missing-extra",middle),("RECONSTRUCTED 3D",b)]):
            canvas.paste(Image.fromarray(pix),(j*W,28));d.text((j*W+8,8),label_,fill="white")
        d.text((8,W+30),f"Frame {k:02d}/{FRAMES-1}  |  held temporal {'YES' if k%4==2 else 'NO'}  |  cyan missing / orange extra / purple part mismatch",fill="white")
        comparison.append(np.asarray(canvas))
    encode_video(out/"reconstructed.mp4",replays);encode_video(out/"overlay.mp4",overlays);encode_video(out/"comparison.mp4",comparison,3*W,W+48)
    Image.fromarray(comparison[22]).save(out/"comparison.png")
    return {"scope":"original synthetic person proxy/rigid objects/place landmark, calibrated two camera videos with fixed color identities; not real-human recovery, SfM or textured 3D","chosen":pick,"input_views":[0,1],"held_view":2,"held_frames":[k for k in range(FRAMES) if k%4==2],"fps":FPS,"frames":FRAMES,"results":metrics,"native_admission":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("lane",choices=["geometry","image","video"]);p.add_argument("inputs",type=Path);p.add_argument("out",type=Path);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);t=time.monotonic()
    result=mesh_lane(a.inputs,a.out) if a.lane=="geometry" else image_lane(a.out) if a.lane=="image" else video_lane(a.out)
    result.update(schema="oneirifact.four-lane-receipt/v1",lane=a.lane,elapsed_s=time.monotonic()-t,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    result["files"]={str(p.relative_to(a.out)):sha(p) for p in sorted(a.out.rglob("*")) if p.is_file()}
    dump(a.out/"receipt.json",result);print("RECOVERY",a.lane,result["elapsed_s"],result["peak_rss_kib"],flush=True)
if __name__=="__main__":main()
