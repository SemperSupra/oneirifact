"""Original, source-safe inventory-first inverse-fitting research.
Public stand-in mathematical families, NOT the private Oneirifact graph/schema.
Observed calibrated depth surfaces and free-space constraints; separate
validation and final cameras. No complete shape/topology used in selection.
"""
import argparse,hashlib,json,math,resource,sys,time
from pathlib import Path
import numpy as np
import trimesh
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from skimage.measure import marching_cubes
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"inverse-wave3"),str(ROOT/"inverse-wave2")]
import fusion as old
csg=old.csg;XYZ=old.XYZ;Q=old.Q;W=old.W
FAMILIES=["sphere","box","cylinder","tube","capsule"]
COST={"sphere":1,"box":2,"cylinder":2,"tube":3,"capsule":5}
def mat(a):return Rotation.from_euler("xyz",a).as_matrix()
def f(kind,p,x):
    q=(x-np.array(p[:3]))@mat(p[3:6]);d=p[6:]
    if kind=="sphere":return np.linalg.norm(q,axis=1)-d[0]
    if kind=="box":
        a=np.abs(q)-d[:3];return np.linalg.norm(np.maximum(a,0),axis=1)+np.minimum(a.max(1),0)
    rr=np.hypot(q[:,0],q[:,1]);z=q[:,2]
    if kind=="capsule":
        return np.hypot(rr,np.maximum(np.abs(z)-d[1],0))-d[0]
    if kind=="torus":
        return np.hypot(rr-d[0],z)-d[1]
    a=rr-d[0];b=np.abs(z)-d[1]
    cyl=np.hypot(np.maximum(a,0),np.maximum(b,0))+np.minimum(np.maximum(a,b),0)
    if kind=="tube":return np.maximum(cyl,d[0]*d[2]-rr)
    return cyl
def field_mesh(kind,p,n=96):
    q=np.linspace(-1.2,1.2,n);x=np.stack(np.meshgrid(q,q,q,indexing="ij"),-1).reshape(-1,3)
    a=f(kind,p,x).reshape((n,n,n));step=q[1]-q[0]
    if not (a.min()<0<a.max()):raise ValueError("empty surface")
    v,tri,_,_=marching_cubes(a,0,spacing=(step,)*3,allow_degenerate=False);v+=q[0]
    return trimesh.Trimesh(vertices=v,faces=tri,process=False)
def sources():
    # Original stand-in shape parameters; fitters never receive these.
    return [
      ("tilted-box","box",[.08,-.07,.03,.31,-.41,.72,.63,.37,.48]),
      ("offset-sphere","sphere",[-.12,.11,.06,0,0,0,.58]),
      ("tilted-cylinder","cylinder",[-.06,.04,.06,.48,.34,-.28,.42,.68]),
      ("through-tube","tube",[.04,-.10,.04,.40,-.58,.37,.57,.56,.55]),
      ("rounded-capsule","capsule",[.08,.04,-.06,.52,-.42,.20,.31,.43]),
      ("non-native-ring","torus",[-.05,.06,.04,.40,-.26,.7,.55,.18])]
def observed_view(mesh,colors,eye,rng):
    rgb,d,m,R,t=old.prior.render(mesh,eye,np.zeros(3),colors)
    yy,xx=np.where(m);sel=rng.choice(len(xx),min(900,len(xx)),replace=False)
    xx=xx[sel];yy=yy[sel];z=d[yy,xx]
    ray=np.column_stack([(xx+.5-W/2)/old.prior.FOCAL,(yy+.5-W/2)/old.prior.FOCAL,np.ones(len(xx))])
    surf=(ray*z[:,None]-t)@R
    # Positive free-space samples measured in front of first visible surface.
    free=(ray*(z-.11)[:,None]-t)@R
    yy,xx=np.where(~m);sel=rng.choice(len(xx),min(400,len(xx)),replace=False);yy=yy[sel];xx=xx[sel]
    ray=np.column_stack([(xx+.5-W/2)/old.prior.FOCAL,(yy+.5-W/2)/old.prior.FOCAL,np.ones(len(xx))])
    eye_depth=float(np.linalg.norm(eye))
    free=np.vstack([free,*[(ray*(eye_depth+a)-t)@R for a in (-.5,0,.5)]])
    return {"rgb":rgb,"ref":d,"mask":m,"R":R,"t":t,"surf":surf,"free":free}
def init(kind,surf,R):
    # Infer envelope from observed surfaces only.
    center=surf.mean(0);a=(surf-center)@R;lo=a.min(0);hi=a.max(0)
    center=center+R@((hi+lo)/2);a=(surf-center)@R
    ext=np.clip((hi-lo)/2,.12,.95);angles=Rotation.from_matrix(R).as_euler("xyz")
    if kind=="sphere":dims=[np.median(np.linalg.norm(a,axis=1))]
    elif kind=="box":dims=ext
    elif kind=="capsule":
        radius=np.clip(np.quantile(np.hypot(a[:,0],a[:,1]),.85),.10,.80);dims=[radius,max(.06,ext[2]-radius)]
    else:
        radius=np.clip(np.quantile(np.hypot(a[:,0],a[:,1]),.9),.10,.90)
        dims=[radius,ext[2]]+([.55] if kind=="tube" else [])
    return np.r_[center,angles,dims]
def fit(kind,surface,free):
    center=surface.mean(0);_,V=np.linalg.eigh(np.cov((surface-center).T))
    axes=[]
    for k in range(3):
        R=V[:,[(k+1)%3,(k+2)%3,k]].copy()
        if np.linalg.det(R)<0:R[:,0]*=-1
        axes.append(R)
    if kind in ("sphere","box"):axes=axes[:1]
    n={"sphere":1,"box":3,"cylinder":2,"tube":3,"capsule":2}[kind]
    lo=np.r_[[-.6]*3,[-math.pi*2]*3,[.06]*n];hi=np.r_[[.6]*3,[math.pi*2]*3,[1.0]*n]
    if kind=="tube":lo[-1]=.12;hi[-1]=.90
    def residual(p):
        # CSG field is a sign-correct boundary residual, not necessarily an exact distance.
        a=f(kind,p,surface);b=np.minimum(f(kind,p,free),0)
        return np.r_[a,b*1.3]
    opts=[]
    for R in axes:
        p=np.clip(init(kind,surface,R),lo+1e-6,hi-1e-6)
        q=least_squares(residual,p,bounds=(lo,hi),loss="soft_l1",f_scale=.025,max_nfev=90)
        opts.append((float(q.cost),q.x.tolist(),int(q.nfev)))
    return min(opts,key=lambda a:a[0])
def top(kind,p,n):
    q=np.linspace(-1.15,1.15,n);x=np.stack(np.meshgrid(q,q,q,indexing="ij"),-1).reshape(-1,3)
    return csg.topo((f(kind,p,x)<0).reshape((n,n,n)))
def val_score(kind,p,v,eye):
    # Actual rendered silhouette/depth in validation camera never used by fitter.
    m=field_mesh(kind,p,64)
    _,d,mask,_,_=old.prior.render(m,eye,np.zeros(3),np.tile([125,195,214],(len(m.faces),1)))
    both=mask&v["mask"]
    d_mae=float(np.mean(abs(d[both]-v["ref"][both]))) if both.any() else 10.
    siou=old.iou(mask,v["mask"])
    return {"silhouette_iou":siou,"depth_mae":d_mae,"score":float(siou-2*d_mae-.002*COST[kind])}
def draw(m,eye,reference_mask):
    if m is None:return Image.new("RGB",(W,W),"#17232d")
    rgb,_,ma,_,_=old.prior.render(m,eye,np.zeros(3),np.tile([125,195,214],(len(m.faces),1)))
    rgb[reference_mask&~ma]=[69,200,245];rgb[ma&~reference_mask]=[255,137,80]
    return Image.fromarray(rgb)
def write_json(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def main(out,group):
    out.mkdir(parents=True,exist_ok=True);start=time.monotonic();rng=np.random.default_rng(286);rows=[]
    cases=sources()[group*2:group*2+2]
    eyes=old.cams();tags=["Original held view","Fused depth","Old CSG","Inventory fit","Signed difference"]
    board=Image.new("RGB",(5*(W+6),len(cases)*(W+40)+36),"#17232d");drw=ImageDraw.Draw(board)
    for j,s in enumerate(tags):drw.text((4+j*(W+6),10),s,fill="white")
    for i,(name,tk,tp) in enumerate(cases):
        dr=out/name;dr.mkdir();source=field_mesh(tk,tp,96);colors=np.tile([112,183,159],(len(source.faces),1))
        views=[observed_view(source,colors,eye,rng) for eye in eyes[:5]]
        for k,v in enumerate(views):
            Image.fromarray(v["rgb"]).save(dr/f"input-{k}.png")
            np.savez_compressed(dr/f"observed-{k}.npz",depth=v["ref"],mask=v["mask"],R=v["R"],t=v["t"],surface=v["surf"],free=v["free"])
        discovery=views[:4];validation=views[4]
        surf=np.concatenate([v["surf"] for v in discovery]);free=np.concatenate([v["free"] for v in discovery])
        # Bounded baseline from the same four calibrated measured-depth views.
        fused=np.logical_and.reduce([old.project_mask(XYZ,v,"ideal-depth") for v in discovery]).reshape((len(Q),)*3)
        labels=fused.ravel();assert labels.sum()>20
        tr=rng.choice(len(XYZ),10000,replace=False)
        prog=csg.refine(csg.search(XYZ[tr],labels[tr],csg.library(),8,3),XYZ[tr],labels[tr])
        cands={};scores={}
        for kind in FAMILIES:
            cost,p,n=fit(kind,surf,free);cands[kind]=p;scores[kind]=dict(val_score(kind,p,validation,eyes[4]),fit_cost=cost,evaluations=n)
        choose=max(FAMILIES,key=lambda k:(scores[k]["score"],-COST[k],k))
        candidate_admitted=bool(scores[choose]["silhouette_iou"]>=.96 and scores[choose]["depth_mae"]<=.035)
        frozen={"scope":"research proposal; private native adapter not run","fit_views":[0,1,2,3],"validation_view":4,"held_view":5,"candidate_parameters":cands,"validation":scores,"choice":choose,"validation_screen":candidate_admitted,"baseline_program":prog,"selection":"held observed validation view and bounded complexity only"}
        write_json(dr/"frozen.json",frozen)
        # Full-reference volume/topology and final camera only AFTER freeze.
        ref=(f(tk,tp,XYZ)<0).reshape(fused.shape);held=observed_view(source,colors,eyes[5],rng)
        bm=(csg.eval_program(prog,XYZ)<0).reshape(fused.shape);im=(f(choose,cands[choose],XYZ)<0).reshape(fused.shape)
        outmesh=field_mesh(choose,cands[choose]);source.export(dr/"original.obj");outmesh.export(dr/"inventory-fit.obj")
        old.export(dr/"fused.obj",old.mesh(fused));old.export(dr/"csg.obj",old.mesh(bm))
        old.export(dr/"missing.obj",old.mesh(ref&~im));old.export(dr/"extra.obj",old.mesh(im&~ref))
        np.savez_compressed(dr/"occupancy.npz",reference=ref,fused=fused,csg=bm,inventory=im)
        _,dep,mask,_,_=old.prior.render(outmesh,eyes[5],np.zeros(3),np.tile([125,195,214],(len(outmesh.faces),1)))
        both=mask&held["mask"];held_depth=float(np.mean(abs(dep[both]-held["ref"][both]))) if both.any() else None
        top_ref=[top(tk,tp,n) for n in (48,96)];top_fit=[top(choose,cands[choose],n) for n in (48,96)]
        iv=old.iou(im,ref);hv=old.iou(mask,held["mask"])
        qualified=bool(candidate_admitted and iv>=.95 and hv>=.95 and top_fit==top_ref and outmesh.is_watertight and tk in FAMILIES)
        rows.append({"fixture":name,"reference_family":tk,"selected_family":choose,"family_match":choose==tk,"observed_validation_screen":candidate_admitted,"volume_iou":{"fused":old.iou(fused,ref),"csg":old.iou(bm,ref),"inventory":iv},"held_view_iou":hv,"held_depth_mae":held_depth,"reference_topology":top_ref,"fit_topology":top_fit,"mesh_watertight":bool(outmesh.is_watertight),"qualified_research":qualified,"retain_source":not qualified,"frozen_sha256":hashlib.sha256((dr/"frozen.json").read_bytes()).hexdigest()})
        Image.fromarray(held["rgb"]).save(dr/"held-original.png")
        y=36+i*(W+40);board.paste(Image.fromarray(held["rgb"]),(4,y));board.paste(draw(old.mesh(fused),eyes[5],held["mask"]),(4+W+6,y));board.paste(draw(old.mesh(bm),eyes[5],held["mask"]),(4+2*(W+6),y))
        rgb,_,_,_,_=old.prior.render(outmesh,eyes[5],np.zeros(3),np.tile([125,195,214],(len(outmesh.faces),1)));board.paste(Image.fromarray(rgb),(4+3*(W+6),y));board.paste(draw(outmesh,eyes[5],held["mask"]),(4+4*(W+6),y))
        drw.text((4,y+W+3),name+" | "+choose+" | "+("QUALIFIED" if qualified else "HELD"),fill="white")
        print("FIXTURE",json.dumps(rows[-1]),flush=True)
    board.save(out/"comparison.png")
    write_json(out/"receipt.json",{"scope":"original calibrated measured-depth render controls; analytic research stand-ins; no actual private graph or real-photo qualification","results":rows,"elapsed_s":time.monotonic()-start,"peak_rss_kib":int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),"native_admission":False})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);p.add_argument("--group",type=int,choices=[0,1,2],required=True);a=p.parse_args();main(a.out,a.group)
