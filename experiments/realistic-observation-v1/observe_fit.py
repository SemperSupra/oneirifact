#!/usr/bin/env python3
"""Known-camera observation-to-procedural fit on actual source meshes.
Source geometry is used to render observations and score held-out views, not by the fitter.
"""
import argparse,hashlib,importlib.util,json,math,sys,time
from pathlib import Path
import numpy as np
from numba import njit
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[2]
# Existing audited Foundry parser + ellipsoid recipe/compiler. Never copy donor triangles into output.
spec=importlib.util.spec_from_file_location("static_inverse",ROOT/"experiments/maf-static-inverse/reconstruct.py")
static=importlib.util.module_from_spec(spec);spec.loader.exec_module(static)
import reconstruct as rig
N=160;PIX=72.;MID=N/2;DIST=2.5
SOURCE_PINS={"experiments/maf-static-inverse/reconstruct.py":"d393488e3c6e649c7e5ab0fda3df5ebe93b5c82f","experiments/maf-rig-inverse/reconstruct.py":"129847091cf8b9d3cc5f6c5616354d540db54182"}
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")

@njit
def raster(points,faces,n):
    depth=np.full((n,n),np.float32(np.inf),np.float32);faceid=np.full((n,n),-1,np.int32)
    for i in range(len(faces)):
        a,b,c=points[faces[i,0]],points[faces[i,1]],points[faces[i,2]]
        den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
        if abs(den)<1e-10:continue
        x0=max(0,int(np.floor(min(a[0],b[0],c[0]))));x1=min(n-1,int(np.ceil(max(a[0],b[0],c[0]))))
        y0=max(0,int(np.floor(min(a[1],b[1],c[1]))));y1=min(n-1,int(np.ceil(max(a[1],b[1],c[1]))))
        for y in range(y0,y1+1):
            for x in range(x0,x1+1):
                u=((b[1]-c[1])*(x+.5-c[0])+(c[0]-b[0])*(y+.5-c[1]))/den
                v=((c[1]-a[1])*(x+.5-c[0])+(a[0]-c[0])*(y+.5-c[1]))/den
                w=1-u-v
                if u>=-1e-7 and v>=-1e-7 and w>=-1e-7:
                    z=u*a[2]+v*b[2]+w*c[2]
                    if z<depth[y,x]:
                        depth[y,x]=z;faceid[y,x]=i
    return depth,faceid
def camera(az,el):
    az,el=np.deg2rad([az,el]);forward=np.array([np.sin(az)*np.cos(el),np.sin(el),np.cos(az)*np.cos(el)])
    right=np.cross([0.,1.,0.],forward);right/=np.linalg.norm(right);up=np.cross(forward,right)
    return np.stack((right,up,forward))
def render(v,f,cam):
    q=v@cam.T;pts=np.column_stack((MID+PIX*q[:,0],MID-PIX*q[:,1],DIST-q[:,2]))
    d,fi=raster(pts,f,N);mask=fi>=0
    tri=v[f];norm=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);norm/=np.maximum(np.linalg.norm(norm,axis=1,keepdims=True),1e-12)
    strength=np.clip(.35+.65*np.abs(norm@cam[2]),0,1)
    rgb=np.full((N,N,3),245,np.uint8)
    rgb[mask]=(strength[fi[mask],None]*np.array([180.,191.,203.])).astype(np.uint8)
    return {"rgb":rgb,"mask":mask,"depth":np.where(mask,d,0).astype(np.float32),"camera":cam}
def lift(o):
    y,x=np.nonzero(o["mask"]);d=o["depth"][y,x]
    coords=np.column_stack(((x+.5-MID)/PIX,(MID-y-.5)/PIX,DIST-d))
    return coords@o["camera"]
def control():
    v=np.array([[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]],float);f=np.array([[0,1,2],[0,2,3]],np.int64)
    o=render(v,f,camera(0,0));assert o["mask"].sum()==72*72
    assert np.max(abs(o["depth"][o["mask"]]-DIST))<1e-6 and np.max(abs(lift(o)[:,2]))<1e-6
    # Nearer triangle fully occludes identical far triangle.
    q=np.concatenate([v,v+[0,0,.2]]);ff=np.concatenate([f,f+4])
    a=render(q,ff,camera(0,0));assert np.allclose(a["depth"][a["mask"]],DIST-.2,atol=1e-6)
    return {"square_exact_pixel_count":True,"calibrated_depth_lift":True,"near_surface_occludes_far":True}
def validate(v,f):
    if v.ndim!=2 or v.shape[1]!=3 or not 1<=len(v)<=500000 or not np.isfinite(v).all():raise ValueError("vertex budget")
    if f.ndim!=2 or f.shape[1]!=3 or not 1<=len(f)<=600000 or f.min()<0 or f.max()>=len(v):raise ValueError("face budget")
def source(args):
    if args.kind=="museum":
        receipt,m,b=static.read_bundle(args.input,args.sha256);doc,raw=static.parse_glb(b)
        if doc.get("skins") or doc.get("animations"):raise ValueError("unexpected animation")
        p,idx=static.mesh_arrays(doc,raw);v=np.array(p,float);f=np.array(idx,np.int64).reshape(-1,3)
        # Apply the unique source mesh-node world transform using existing parser.
        nodes=[i for i,n in enumerate(doc["nodes"]) if n.get("mesh")==0]
        if len(nodes)!=1:raise ValueError("multiple mesh instances not admitted")
        mats,_=rig.matrices(doc["nodes"]);M=np.array(mats[nodes[0]])
        v=(np.column_stack((v,np.ones(len(v))))@M.T)[:,:3]
        identity={"kind":"actual Smithsonian static scan","source_sha256":args.sha256,"foundry_logical_id":receipt["logical_id"],"coordinate_scope":"GLB world; physical scale not independently calibrated"}
    else:
        d=json.loads(args.input.read_text());assert d["joints"]==163 and d["max_influences"]==9 and d["weight_sets"]==3
        v=np.asarray(d["positions"],float).reshape(-1,3);f=np.asarray(d["indices"],np.int64).reshape(-1,3)
        identity={k:d[k] for k in ("fixture","source_sha256","clip","seconds","joints","weight_sets","max_influences","scope")}
        identity["kind"]="actual existing posed exterior rig";identity["posed_mesh_sha256"]=sha(args.input.read_bytes())
    validate(v,f)
    # Controlled camera framing: this normalized frame is supplied as known calibration,
    # not independently estimated from captured media.
    lo,hi=v.min(0),v.max(0);center=(lo+hi)/2;scale=1.6/max(hi-lo)
    v=(v-center)*scale
    identity.update({"source_vertices":len(v),"source_triangles":len(f),"known_normalization_center":center.tolist(),"known_normalization_scale":float(scale)})
    return v,f,identity
def save_obs(out,tag,o):
    Image.fromarray(o["rgb"]).save(out/(tag+"-rgb.png"));Image.fromarray(o["mask"].astype(np.uint8)*255).save(out/(tag+"-mask.png"))
    np.save(out/(tag+"-depth.npy"),o["depth"],allow_pickle=False)
def fit(observations):
    points=np.concatenate([lift(o) for o in observations])
    if len(points)<1000:raise ValueError("insufficient observations")
    if len(points)>40000:points=points[np.linspace(0,len(points)-1,40000,dtype=int)]
    parts=static.fit_parts([tuple(p) for p in points],count=32)
    assert len(parts)==32
    return parts,len(points)
def compile_parts(parts):
    b=static.reconstruction(parts);doc,raw=static.parse_glb(b);p,idx=static.mesh_arrays(doc,raw)
    v=np.array(p,float);f=np.array(idx,np.int64).reshape(-1,3);validate(v,f)
    return b,v,f
def compare(ref,got):
    a,b=ref["mask"],got["mask"];both=a&b;union=a|b
    return {"silhouette_iou":float(both.sum()/max(1,union.sum())),"observed_surface_coverage":float(both.sum()/max(1,a.sum())),
        "overlap_depth_mae_normalized_units":float(np.abs(ref["depth"][both]-got["depth"][both]).mean()) if both.any() else None,
        "reference_pixels":int(a.sum()),"proxy_pixels":int(b.sum())}
def montage(path,reference,arms):
    canvas=Image.new("RGB",(N*3,N*len(reference)+28),"white");d=ImageDraw.Draw(canvas)
    for i,t in enumerate(("Held-out reference","One observed view","Four observed views")):d.text((i*N+3,7),t,fill="black")
    for j,o in enumerate(reference):
        for i,k in enumerate((o,arms["one"][j],arms["four"][j])):
            canvas.paste(Image.fromarray(k["rgb"]),(N*i,28+j*N))
    canvas.save(path)
def main():
    p=argparse.ArgumentParser();p.add_argument("--kind",choices=("museum","character"),required=True);p.add_argument("--input",type=Path,required=True);p.add_argument("--sha256");p.add_argument("--out",type=Path,required=True);args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=False);start=time.monotonic()
    for path,b in SOURCE_PINS.items():assert blob((ROOT/path).read_bytes())==b
    gates=control();v,f,identity=source(args)
    train_cameras=[(0,0),(90,0),(180,0),(270,0)];held_cameras=[(45,15),(135,15),(225,15),(315,15)]
    train=[render(v,f,camera(*q)) for q in train_cameras]
    assert all(o["mask"].sum()>100 for o in train)
    for i,o in enumerate(train):save_obs(args.out,f"observed-{i}",o)
    # No held-view raster is generated before candidate freeze.
    frozen={};scores={};products={}
    for arm,obs in (("one",train[:1]),("four",train)):
        parts,n=fit(obs);b,pv,pf=compile_parts(parts)
        recipe={"schema":"oneirifact.public-rdte.observed-ellipsoids/v1","parts":parts,
            "source_observation_indices":[0] if arm=="one" else [0,1,2,3],"surface_only":True,
            "hidden_geometry":"UNKNOWN","fit_points":n,"known_camera_normalized_frame":True}
        write(args.out/(arm+"-recipe.json"),recipe);(args.out/(arm+"-candidate.glb")).write_bytes(b)
        assert len(pf)!=len(f) and sha(b)==sha(static.reconstruction(parts))
        frozen[arm]={"recipe_sha256":sha((args.out/(arm+"-recipe.json")).read_bytes()),"candidate_sha256":sha(b),"parts":len(parts),"fit_points":n,"candidate_triangles":len(pf)}
        products[arm]=(pv,pf)
        if arm=="four":
            edited=json.loads(json.dumps(parts));edited[0]["radii"][0]*=1.2;eb,_,_=compile_parts(edited);assert sha(eb)!=sha(b)
            (args.out/"four-edited.glb").write_bytes(eb);write(args.out/"four-edited-recipe.json",{"parts":edited,"edit":{"part":0,"axis":0,"scale":1.2}})
            frozen[arm]["independent_edit_sha256"]=sha(eb)
    write(args.out/"frozen-candidates.json",frozen)
    held=[render(v,f,camera(*q)) for q in held_cameras];rendered={}
    for i,o in enumerate(held):save_obs(args.out,f"held-{i}",o)
    for arm,(pv,pf) in products.items():
        rr=[render(pv,pf,camera(*q)) for q in held_cameras];rendered[arm]=rr
        rows=[compare(a,b) for a,b in zip(held,rr)]
        scores[arm]={"views":rows,"mean_held_silhouette_iou":float(np.mean([r["silhouette_iou"] for r in rows])),
            "mean_held_surface_coverage":float(np.mean([r["observed_surface_coverage"] for r in rows])),
            "mean_overlap_depth_mae_normalized_units":float(np.mean([r["overlap_depth_mae_normalized_units"] for r in rows if r["overlap_depth_mae_normalized_units"] is not None])) if any(r["overlap_depth_mae_normalized_units"] is not None for r in rows) else None}
    montage(args.out/"review.png",held,rendered)
    gates.update({"exact_source_parsers":True,"held_views_not_used_for_fit":True,"recipe_regeneration_exact":True,"independent_parameter_edit":True,"equal_part_budget":True})
    quality={"four_view_improves_silhouette":scores["four"]["mean_held_silhouette_iou"]>scores["one"]["mean_held_silhouette_iou"],
             "four_view_held_iou_at_least_0_80":scores["four"]["mean_held_silhouette_iou"]>=.80}
    report={"scope":"actual source geometry rendered into controlled synthetic calibrated observations, not captured RGB or photorealistic material; coarse proxy only",
            "identity":identity,"camera":{"type":"orthographic","pixels":N,"pixels_per_normalized_unit":PIX,"distance":DIST,"train":train_cameras,"held":held_cameras},
            "frozen":frozen,"metrics":scores,"gates":gates,"quality":quality,"passed":all(gates.values()),"quality_passed":all(quality.values()),
            "native_graph":"NOT_RUN","anatomical_fidelity":"NOT_QUALIFIED","seconds":time.monotonic()-start,"source_sha256":sha(Path(__file__).read_bytes())}
    write(args.out/"report.json",report);print(json.dumps(report,indent=2),flush=True)
if __name__=="__main__":main()
