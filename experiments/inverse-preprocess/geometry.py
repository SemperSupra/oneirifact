"""G: controlled outlier/segmentation factorial. Original synthetic geometry and
a previously admitted CC0 normalized mesh. No full-source geometry in fitting."""
import sys,json,time,resource,hashlib,zipfile
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.optimize import least_squares
from PIL import Image,ImageDraw
import trimesh
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-four-lane"))
import recover as R
F=R.meshfit
PIN="48353f3ef9a9d1dcca811d508c7bcfbee84e198d733d31b687b3ef522ae70413"
def write(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def make_ell(c,r):
    return F.ellipsoid(np.array(c),np.array(r))
def merge(meshes):
    v=[];f=[];n=0
    for a,b in meshes:v.append(a);f.append(b+n);n+=len(a)
    return np.concatenate(v),np.concatenate(f)
def source_cases(path):
    p=path/"15306352066.zip";assert sha(p)==PIN
    with zipfile.ZipFile(p) as z:
        assert z.testzip() is None
        raw=z.read("original.glb")
    parts=F.read_glb(raw)
    yield "two-separated-ellipsoids",merge([make_ell((-.53,.05,-.04),(.29,.38,.47)),make_ell((.52,-.11,.03),(.32,.24,.36))]),.16,"original analytic control"
    yield "avocado-CC0",merge(list(parts.values())),.03,"previously admitted R200 CC0 model; not verified raw scan"
def clean(pts):
    d,_=cKDTree(pts).query(pts,k=9)
    x=d[:,1:].mean(1);m=np.median(x);mad=np.median(np.abs(x-m))
    return pts[x<=m+3*max(1.4826*mad,1e-6)],float(m+3*max(1.4826*mad,1e-6))
def segment(pts):
    d,_=cKDTree(pts).query(pts,k=5);rad=float(np.clip(np.median(d[:,4])*3,.025,.14))
    p=cKDTree(pts).query_pairs(rad,output_type="ndarray")
    a=coo_matrix((np.ones(len(p)),(p[:,0],p[:,1])),shape=(len(pts),len(pts))).tocsr()
    n,l=connected_components(a,directed=False)
    groups=[pts[l==i] for i in range(n) if np.count_nonzero(l==i)>=max(25,len(pts)*.025)]
    return sorted(groups,key=lambda x:-len(x))[:8],rad
def fit(pts):
    lo=np.quantile(pts,.03,axis=0);hi=np.quantile(pts,.97,axis=0);c=(lo+hi)/2;r=np.maximum((hi-lo)/2,.035)
    x=np.r_[c,np.log(r)]
    def residual(q):
        rr=np.exp(q[3:]);return (np.linalg.norm((pts-q[:3])/rr,axis=1)-1)*min(rr)
    opt=least_squares(residual,x,bounds=(np.r_[[-1.5]*3,np.log([.025]*3)],np.r_[[1.5]*3,np.log([1.6]*3)]),max_nfev=100,loss="soft_l1",f_scale=.025)
    cc=opt.x[:3];rr=np.exp(opt.x[3:]);return make_ell(cc,rr),{"center":cc.tolist(),"radii":rr.tolist(),"primitive":"axis-aligned-ellipsoid"}
def metric(a,b,scale):
    if min(len(a),len(b))==0:return {"coverage":0.,"rmse":None,"p95":None}
    x=cKDTree(a).query(b)[0];y=cKDTree(b).query(a)[0]
    return {"coverage":float(min((x<=.02*scale).mean(),(y<=.02*scale).mean())),"rmse":float(np.sqrt((np.mean(x*x)+np.mean(y*y))/2)),"p95":float(max(np.quantile(x,.95),np.quantile(y,.95)))}
def run(inp,out):
    t=time.monotonic();out.mkdir(parents=True,exist_ok=True);rng=np.random.default_rng(291136);rows=[]
    methods=["raw-global","clean-global","raw-segmented","clean-segmented"]
    board=Image.new("RGB",(1100,650),"#17232d");d=ImageDraw.Draw(board);d.text((10,10),"G | same partial point input, outlier removal x component segmentation",fill="white")
    for idx,(name,(v,f),cut,scope) in enumerate(source_cases(inp)):
        folder=out/name;folder.mkdir()
        train=F.sample(v,f,10000,401);train=train[train[:,2]<=cut]
        val=F.sample(v,f,10000,402);val=val[val[:,2]<=cut]
        test=F.sample(v,f,16000,403);test=test[test[:,2]>cut]
        assert min(len(train),len(val),len(test))>300
        extent=float(np.ptp(v,axis=0).max())
        # Only the observation cloud receives synthetic corruption.
        n=len(train);jitter=rng.normal(0,.006*extent,train.shape)
        bad=rng.uniform(-.95,.95,(n//8,3));bad[:,2]=rng.uniform(-.95,cut,len(bad))
        obs=np.concatenate([train+jitter,bad]);obs=obs[obs[:,2]<=cut]
        clean_obs,thr=clean(obs)
        trimesh.PointCloud(obs).export(folder/"raw-observation.ply");trimesh.PointCloud(clean_obs).export(folder/"filtered-observation.ply")
        R.export(folder/"original.obj",v,f)
        candidates={};programs={};metrics={}
        for method in methods:
            pts=clean_obs if method.startswith("clean") else obs
            groups,rad=segment(pts) if method.endswith("segmented") else ([pts],None)
            if not groups:
                programs[method]={"status":"HELD_EMPTY_SEGMENTATION"};continue
            fits=[fit(p) for p in groups];mesh=merge([a for a,b in fits]);candidates[method]=mesh
            p=F.sample(*mesh,16000,404);p=p[p[:,2]<=cut]
            # Scale for validation from observed points only, not target bounds.
            observed_scale=float(np.ptp(clean_obs,axis=0).max())
            programs[method]={"primitives":[b for a,b in fits],"segment_sizes":[len(x) for x in groups],"radius":rad,"outlier_threshold":thr if method.startswith("clean") else None,"observed_validation":metric(val,p,observed_scale)}
        eligible=[k for k,x in programs.items() if x.get("observed_validation",{}).get("rmse") is not None]
        selected=min(eligible,key=lambda k:(programs[k]["observed_validation"]["rmse"],k))
        freeze={"fixture":name,"scope":scope,"held":"z > "+str(cut),"observed_points":len(obs),"clean_points":len(clean_obs),"validation_points":len(val),"selected_before_test":selected,"programs":programs,"native_admission":False}
        write(folder/"frozen.json",freeze)
        for method,(pv,pf) in candidates.items():
            p=F.sample(pv,pf,16000,405);p=p[p[:,2]>cut];m=metric(test,p,extent)
            topology=F.topology(pv,pf);orig=F.topology(v,f)
            metrics[method]={"held":m,"topology":topology,"screen":bool(m["coverage"]>=.95 and topology==orig)}
            R.export(folder/(method+".obj"),pv,pf)
        y=40+idx*300;center=(v.max(0)+v.min(0))/2;scale=155/max(extent,1e-6)
        R.draw_mesh(board,(0,y,210,245),v,f,center,scale,True);d.text((8,y+242),name+"\noriginal",fill="white")
        for j,method in enumerate(methods):
            x=220+j*215
            if method in candidates:
                R.draw_mesh(board,(x,y,210,245),*candidates[method],center,scale,True,(130,211,172));d.text((x,y+240),method+"\ncoverage "+format(metrics[method]["held"]["coverage"],".3f"),fill="white")
        rows.append({"fixture":name,"scope":scope,"selected":selected,"observed_count":len(obs),"filtered_count":len(clean_obs),"held_count":len(test),"original_topology":F.topology(v,f),"results":metrics,"frozen_sha256":sha(folder/"frozen.json"),"source_fallback":not metrics[selected]["screen"]})
    board.save(out/"comparison.png")
    write(out/"receipt.json",{"schema":"oneirifact.preprocess-g/v1","source_pin":PIN,"design":"2x2 statistical kNN filtering / connected radius graph segmentation, same robust ellipsoid fitter; spatial holdout, clean observed validation, exact source fallback; injected clutter/noise","results":rows,"elapsed_s":time.monotonic()-t,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"native_admission":False})
if __name__=="__main__":run(Path(sys.argv[1]),Path(sys.argv[2]))
