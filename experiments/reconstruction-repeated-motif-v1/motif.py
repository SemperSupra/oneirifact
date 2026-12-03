#!/usr/bin/env python3
"""Observation-only reusable ellipsoid definitions, synthetic assembly witness."""
import argparse, hashlib, json, math, sys, time
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from scipy.ndimage import binary_dilation,label
from scipy.optimize import linear_sum_assignment
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-indexed-poles-v1"))
import repair as p
s=p.s;o=p.o
OBS=[(9,12),(69,-18),(129,14),(189,-12),(249,18),(309,-14),(37,57),(217,-56)]
HELD=[(44,-29),(136,34),(224,28),(316,-35)]
FAMILIES=("repeat","alternating","heterogeneous","missing")
VOX=.025;TOL=.025
def sha(x):return hashlib.sha256(x).hexdigest()
def write(path,x):path.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n")
def encode(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def rot(rng):
    R,_=np.linalg.qr(rng.normal(size=(3,3)));R[:,0]*=np.linalg.det(R);return R
def oracle(family,rng):
    # Disconnected, well-separated assemblies, not scenes with touching parts.
    shapes=np.array([[.165,.115,.076],[.185,.101,.048],[.146,.137,.092],[.176,.153,.057],[.127,.086,.055],[.195,.165,.123]])
    scale=rng.uniform(.91,1.04);R=rot(rng);offset=rng.uniform(-.035,.035,3)
    centers=[(x,y,0.035*((i%2)*2-1)) for i,(y,x) in enumerate((y,x) for y in (-.34,.34) for x in (-.56,0,.56))]
    if family=="repeat":groups=[0]*6
    elif family=="alternating":groups=[0,1,0,1,0,1]
    elif family=="heterogeneous":groups=list(range(6))
    else:groups=[0]*6;centers.pop(4);groups.pop(4)
    parts=[]
    for c,k in zip(centers,groups):
        parts.append(s.primitive(np.asarray(c)@R.T+offset,shapes[k]*scale,rot(rng),2.))
    # Independent denser tessellation of analytic source shape.
    old=(p.LAT,p.LON);p.LAT,p.LON=24,32
    try:v,f=p.combine(*zip(*(p.indexed_part(x) for x in parts)))
    finally:p.LAT,p.LON=old
    return v,f,{"family":family,"parts":parts,"template_labels":groups}
def render(v,f,angles):return [o.render(v,f,o.camera(*a)) for a in angles]
def clusters(obs):
    points=np.concatenate([o.lift(x) for x in obs]);assert len(points)>1000 and np.isfinite(points).all()
    # Sparse surface occupancy with one-voxel dilation. No input instance masks.
    q=np.floor(points/VOX).astype(int);lo=q.min(0)-3;ix=q-lo;shape=tuple((ix.max(0)+4).tolist())
    assert max(shape)<120
    occ=np.zeros(shape,bool);occ[tuple(ix.T)]=True
    labels,n=label(binary_dilation(occ,structure=np.ones((3,3,3),bool)),structure=np.ones((3,3,3),bool))
    ids=labels[tuple(ix.T)];groups=[points[ids==k] for k in range(1,n+1) if int((ids==k).sum())>=80]
    assert 1<=len(groups)<=12
    groups.sort(key=lambda x:tuple(x.mean(0).tolist()))
    return groups,{"raw_components":n,"kept_components":len(groups),"points":len(points),"discarded_points":len(points)-sum(len(q) for q in groups)}
def fit(q):
    # Algebraic ellipsoid in normalized centered coordinates using observed surfaces.
    c=q.mean(0);scale=max(float(np.linalg.norm(q-c,axis=1).max()),.01);x=(q-c)/scale
    a,b,d=x.T
    X=np.column_stack((a*a,b*b,d*d,2*a*b,2*a*d,2*b*d,a,b,d))
    w,*_=np.linalg.lstsq(X,np.ones(len(x)),rcond=None)
    A=np.array([[w[0],w[3],w[4]],[w[3],w[1],w[5]],[w[4],w[5],w[2]]])
    eig,R=np.linalg.eigh(A)
    if eig.min()>1e-5:
        z=-.5*np.linalg.solve(A,w[6:]);r2=(1+z@A@z)/eig
        if (r2>0).all():
            radii=np.sqrt(r2)*scale;center=c+z*scale
            if radii.min()>.025 and radii.max()<.35 and np.linalg.norm(center-c)<.15:
                if np.linalg.det(R)<0:R[:,-1]*=-1
                return s.primitive(center,radii,R,2.),"algebraic"
    R=s.pca(q);u=q@R;lo,hi=np.quantile(u,[.005,.995],axis=0);center=(lo+hi)/2
    r=np.maximum((hi-lo)/2,.025)
    order=np.argsort(r)[::-1];r=r[order];R=R[:,order]
    if np.linalg.det(R)<0:R[:,-1]*=-1
    return s.primitive(center@R.T,r,R,2.),"pca-fallback"
def recipe(parts,groups):
    defs=[];instances=[]
    for k,g in enumerate(groups):
        # Shared shape only; instance pose and identity are independent.
        radii=np.exp(np.mean(np.log([parts[i]["radii"] for i in g]),axis=0)).tolist()
        defs.append({"id":"t"+str(k),"radii":radii,"power":2.})
        for i in g:instances.append({"id":"i"+str(i),"definition":"t"+str(k),"center":parts[i]["center"],"basis":parts[i]["basis"]})
    instances.sort(key=lambda x:int(x["id"][1:]))
    return {"schema":"oneirifact.public-rdte.reusable-ellipsoid-assembly/v1","definitions":defs,"instances":instances,"unknown_hidden_geometry":True,"not_native_graph":True}
def compile_recipe(rec):
    defs={x["id"]:x for x in rec["definitions"]};inst=rec["instances"]
    assert len(defs)==len(rec["definitions"]) and len({x["id"] for x in inst})==len(inst)
    parts=[]
    for x in inst:
        d=defs[x["definition"]];part=s.primitive(x["center"],d["radii"],x["basis"],d["power"])
        v,f=p.indexed_part(part);assert p.valid(p.audit(v,f));parts.append((v,f))
    return p.combine(*zip(*parts))
def metric(obs,v,f):
    rr=[o.render(v,f,x["camera"]) for x in obs];rows=[o.compare(a,b) for a,b in zip(obs,rr)]
    dep=[r["overlap_depth_mae_normalized_units"] for r in rows if r["overlap_depth_mae_normalized_units"] is not None]
    loss=s.total_loss(s.render_depth(v,f,obs),s.targets(obs))/max(1,sum(int(x["mask"].sum()) for x in obs))
    return {"mean_iou":float(np.mean([r["silhouette_iou"] for r in rows])),"mean_depth_mae":float(np.mean(dep)) if dep else None,"objective":float(loss),"views":rows},rr
def partitions(parts):
    groups=[[i] for i in range(len(parts))];out=[[g[:] for g in groups]]
    log=np.log([x["radii"] for x in parts])
    while len(groups)>1:
        # Complete linkage prevents chaining incompatible size profiles.
        score,i,j=min((max(float(np.linalg.norm(log[a]-log[b])) for a in groups[i] for b in groups[j]),i,j) for i in range(len(groups)) for j in range(i+1,len(groups)))
        groups=sorted([g for k,g in enumerate(groups) if k not in (i,j)]+[sorted(groups[i]+groups[j])])
        out.append([g[:] for g in groups])
    return out
def grouping_truth(rec,truth):
    # Independent oracle evaluation only after candidate freeze.
    inst=rec["instances"];c=np.array([i["center"] for i in inst]);ref=np.array([i["center"] for i in truth["parts"]])
    d=np.linalg.norm(c[:,None,:]-ref[None,:,:],axis=2);ii,jj=linear_sum_assignment(d)
    m={int(i):int(j) for i,j in zip(ii,jj) if d[i,j]<.12}
    tp=fp=fn=0
    for i in range(len(inst)):
        for j in range(i+1,len(inst)):
            pred=inst[i]["definition"]==inst[j]["definition"]
            actual=i in m and j in m and truth["template_labels"][m[i]]==truth["template_labels"][m[j]]
            tp+=pred and actual;fp+=pred and not actual;fn+=actual and not pred
    # True template pairs with missing unmatched components count as false negatives.
    true_pairs=sum(truth["template_labels"][i]==truth["template_labels"][j] for i in range(len(ref)) for j in range(i+1,len(ref)))
    fn=true_pairs-tp
    return {"reference_instances":len(ref),"recovered_instances":len(inst),"matched_centers":len(m),"mean_matched_center_error":float(np.mean([d[i,j] for i,j in m.items()])) if m else None,"true_templates":len(set(truth["template_labels"])),"recovered_templates":len(rec["definitions"]),"tp_pairs":tp,"fp_pairs":fp,"fn_pairs":fn,"precision":tp/(tp+fp) if tp+fp else None,"recall":tp/(tp+fn) if tp+fn else None}
def symmetry(parts):
    c=np.array([x["center"] for x in parts]);origin=c.mean(0)
    if len(c)<3:return None
    R=s.pca(c);rows=[]
    for normal in R.T:
        d=c-origin;ref=c-2*(d@normal)[:,None]*normal
        D=np.linalg.norm(c[:,None,:]-ref[None,:,:],axis=2);i,j=linear_sum_assignment(D)
        rows.append({"normal":normal.tolist(),"origin":origin.tolist(),"mean_center_reflection_error":float(D[i,j].mean()),"max_center_reflection_error":float(D[i,j].max()),"nonself_pairs":int((i!=j).sum()),"shape_and_visibility_not_qualified":True})
    return min(rows,key=lambda x:(x["mean_center_reflection_error"],-x["nonself_pairs"]))
def review(out,held,products):
    names=["Reference",*products];im=Image.new("RGB",(o.N*len(names),o.N*len(held)+28),"white");d=ImageDraw.Draw(im)
    for i,name in enumerate(names):
        d.text((i*o.N+3,7),name,fill="black")
        for j,x in enumerate(held if i==0 else products[name]):im.paste(Image.fromarray(x["rgb"]),(i*o.N,28+j*o.N))
    im.save(out/"review.png")
def run_case(out,family,rng):
    start=time.monotonic();out.mkdir();v,f,truth=oracle(family,rng);reference=p.glb(v,f)
    obs=render(v,f,OBS);assert all(x["mask"].sum()>100 for x in obs)
    for i,x in enumerate(obs):o.save_obs(out,"observed-"+str(i),x)
    groups,seg=clusters(obs);fits=[fit(q) for q in groups];parts=[x[0] for x in fits]
    rows={};products={}
    for g in partitions(parts):
        rec=recipe(parts,g);pv,pf=compile_recipe(rec);b=p.glb(pv,pf);rb=encode(rec)
        cv,cf=compile_recipe(json.loads(rb));assert p.glb(cv,cf)==b and sha(b)!=sha(reference)
        m,_=metric(obs,pv,pf);tag="templates-"+str(len(g))
        rows[tag]={"recipe_sha256":sha(rb),"recipe_bytes":len(rb),"glb_sha256":sha(b),"glb_bytes":len(b),"templates":len(g),"instances":len(parts),"scalar_fields":4*len(g)+12*len(parts),"observed":m}
        (out/(tag+"-recipe.json")).write_bytes(rb);(out/(tag+"-candidate.glb")).write_bytes(b);products[tag]=(pv,pf,rec)
    base="templates-"+str(len(parts));limit=rows[base]["observed"]["objective"]+TOL
    selected=min((k for k in rows if rows[k]["observed"]["objective"]<=limit),key=lambda k:(rows[k]["templates"],rows[k]["observed"]["objective"],k))
    frozen={"observed_cameras":OBS,"held_cameras":HELD,"selection":"fewest templates within baseline observed objective + .025; no labels","baseline":base,"selected":selected,"rows":rows,"segmentation":seg,"fit_methods":[x[1] for x in fits],"reflection_center_only":symmetry(parts)}
    write(out/"frozen-candidates.json",frozen);digest=sha((out/"frozen-candidates.json").read_bytes())
    # No truth matching or held view generation before freezing candidates and selection.
    held=render(v,f,HELD);scores={};panels={}
    for i,x in enumerate(held):o.save_obs(out,"held-"+str(i),x)
    for tag,(pv,pf,rec) in products.items():
        m,rr=metric(held,pv,pf);scores[tag]={"held":m,"grouping":grouping_truth(rec,truth),**rows[tag]}
        if tag in (base,selected):panels[tag]=rr
    review(out,held,panels);(out/"reference.glb").write_bytes(reference);write(out/"reference-oracle.json",truth)
    rec=json.loads(json.dumps(products[selected][2]));target=rec["definitions"][0]["id"]
    members=[i["id"] for i in rec["instances"] if i["definition"]==target]
    old=encode(rec["instances"]);rec["definitions"][0]["radii"][0]*=1.1
    ev,ef=compile_recipe(rec);eb=p.glb(ev,ef);assert encode(rec["instances"])==old and sha(eb)!=rows[selected]["glb_sha256"]
    write(out/"edited-recipe.json",rec);(out/"edited-example.glb").write_bytes(eb)
    summary={k:{"tag":tag,"templates":scores[tag]["templates"],"instances":scores[tag]["instances"],"held_iou":scores[tag]["held"]["mean_iou"],"held_depth_mae":scores[tag]["held"]["mean_depth_mae"],"observed_loss":scores[tag]["observed"]["objective"],"scalar_fields":scores[tag]["scalar_fields"],"recipe_bytes":scores[tag]["recipe_bytes"],"grouping":scores[tag]["grouping"]} for k,tag in (("independent",base),("shared",selected))}
    report={"family":family,"reference_sha256":sha(reference),"freeze_sha256":digest,"scores":scores,"summary":summary,"shared_edit_member_ids":members,"seconds":time.monotonic()-start,"scope":"Synthetic separated ellipsoid assembly, same analytic family prior, known cameras, no real scene, physical or native graph qualification."}
    write(out/"report.json",report);print(json.dumps({"family":family,"summary":summary,"shared_edit_member_ids":members},sort_keys=True),flush=True);return report
def main():
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=(7213,9619),required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(p.__file__).read_bytes())=="f42bf76eda66baf220c072cb0952198b95547334" and p.blob(Path(s.__file__).read_bytes())=="d56be266e0064e66df6d4245765ea181046f781c"
    assert not set(OBS)&set(HELD);o.control()
    x=s.primitive([0,0,0],[.2,.1,.05],np.eye(3),2.)
    rec=recipe([x,x],[[0,1]]);bad=json.loads(json.dumps(rec));bad["instances"][0]["definition"]="missing"
    try:compile_recipe(bad)
    except KeyError:pass
    else:raise AssertionError("dangling definition")
    rng=np.random.default_rng(a.seed);cases=[run_case(a.out/f,f,rng) for f in FAMILIES]
    assert len({c["reference_sha256"] for c in cases})==len(cases)
    means={k:{m:float(np.mean([c["summary"][k][m] for c in cases])) for m in ("templates","instances","held_iou","scalar_fields","recipe_bytes","observed_loss")} for k in ("independent","shared")}
    report={"seed":a.seed,"cases":len(cases),"means":means,"reference_hashes":[c["reference_sha256"] for c in cases],"source_sha256":sha(Path(__file__).read_bytes()),"scope":"Synthetic separated ellipsoid assembly only; no population or production claim"}
    write(a.out/"report.json",report);print(json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
