"""Standalone original synthetic repetition-recovery research, NOT native Foundry.
Observe separated connected components in a scene grid; reference IDs are scoring only.
Hold central local-x slab out of fitting; freeze shared definitions on discovery instances
before assigning held-out occurrences. Compare same-data independent template fits.
"""
import argparse,base64,gzip,hashlib,json,math,time,resource
from pathlib import Path
import numpy as np
from scipy.ndimage import label
from skimage.measure import marching_cubes
import trimesh
from PIL import Image,ImageDraw
PITCH=.04
# Integer source grid; source objects separated to test geometry segmentation,
# not contact/occlusion recognition. No oracle instance IDs enter fit.
WORLD=(136,136,76)
LIB={
 "candle":("cyl",(0.22,0.22,1),[.72,.85,.96]),
 "cake":("cyl",(1,1,.28),[.72,.85,.96]),
 "chair":("chair",(.62,.62,1),[.14,.20,.26]),
 "table":("table",(1,.72,.52),[.14,.20,.26]),
 "switch-toggle":("toggle",(.70,1,.30),[.16,.24,.32]),
 "switch-rocker":("rocker",(.70,1,.30),[.16,.24,.32]),
 "leaf-oval":("leaf",(1,.58,.18),[.70,.85,1.0]),
 "leaf-lance":("lance",(1,.42,.18),[.70,.85,1.0]),
 "block":("box",(.8,.8,1),[.80,.90,.99]),
}
COLORS=[(211,166,89),(111,201,232),(237,138,124),(131,210,161),(171,155,228),(220,205,130)]
def normdims(d):
    d=np.asarray(d,float)
    return d/max(d)
def shape(family,dims,p):
    kind=LIB[family][0];dims=tuple(map(int,dims))
    q=[(np.arange(n)+.5)*2/n-1 for n in dims]
    x,y,z=np.meshgrid(*q,indexing="ij")
    if kind=="cyl":return (x*x+y*y<=p*p)&(abs(z)<=.99)
    if kind=="box":return (abs(x)<=p)&(abs(y)<=p)&(abs(z)<=.99)
    if kind in ("chair","table"):
        top=(abs(x)<.98)&(abs(y)<.98)&(abs(z-(.0 if kind=="chair" else .79))<=p)
        leg=(abs(x)>.64)&(abs(x)<.96)&(abs(y)>.64)&(abs(y)<.96)&(z<= (.10 if kind=="chair" else .85))
        back=(abs(x)<.96)&(y>.72)&(z>-.08) if kind=="chair" else np.zeros_like(top)
        return top|leg|back
    if kind in ("toggle","rocker"):
        plate=(abs(x)<.99)&(abs(y)<.99)&(z<.08)
        knob=(abs(x)<(.32 if kind=="toggle" else .65))&(abs(y)<(.48 if kind=="toggle" else .76))&(z<.64+p)&(z>-.12)
        return plate|knob
    a=(1-abs(x)) if kind=="lance" else np.sqrt(np.maximum(0,1-x*x))
    return (abs(y)<=p*a)&(abs(z)<=.96*np.sqrt(np.maximum(0,1-x*x)))
def trim(mask):
    idx=np.argwhere(mask)
    lo=idx.min(0);hi=idx.max(0)+1
    return mask[tuple(slice(a,b) for a,b in zip(lo,hi))],lo
def make_mask(family,dims,p,yaw):
    # Shape defined in a nominal bounding envelope; fit includes an explicit
    # normalization to occupied bounds (never silently use source label).
    m=shape(family,dims,p)
    m=np.rot90(m,yaw,axes=(0,1))
    return trim(m)[0]
def specs(name):
    out=[]
    def a(family,center,z,dims,p,yaw=0,color=0):
        m=make_mask(family,dims,p,yaw);lo=np.array([center[0]-m.shape[0]//2,center[1]-m.shape[1]//2,z])
        out.append({"family":family,"lo":lo,"mask":m,"color":COLORS[color%len(COLORS)],"parameters":{"dims":list(dims),"p":p,"yaw":yaw}})
    if name=="cake":
        a("cake",(68,68),2,(64,64,15),.94,0,0)
        for i,(x,y) in enumerate([(50,50),(68,47),(86,50),(47,68),(89,68),(50,86),(68,89),(86,86)]):
            a("candle",(x,y),19,(8+(i%2)*2,8+(i%2)*2,27+(i%3)*3),.91,0,i+1)
        a("block",(104,68),19,(10,10,25),.94,0,0)
    elif name=="furniture":
        a("table",(68,68),3,(44,28,27),.20,0,0)
        for i,(x,y,yaw) in enumerate([(44,37,0),(68,37,0),(92,37,0),(44,99,2),(68,99,2),(92,99,2),(28,68,3),(108,68,1)]):
            a("chair",(x,y),3,(17+i%2*2,17,27+i%3),.19+.018*(i%3),yaw,i%3+1)
        a("block",(18,20),3,(15,15,26),.98,0,4)
    elif name=="fixtures":
        for i in range(8):
            a("switch-toggle",(22+(i%4)*30,30+(i//4)*34),4,(16,23,8),.24+.02*(i%2),i%4,i%3)
        for i in range(4):
            a("switch-rocker",(22+i*30,100),4,(16,23,8),.22,i%4,4)
        a("block",(124,100),4,(8,9,16),.96,0,5)
    elif name=="foliage":
        for i in range(16):
            kind="leaf-oval" if i%3 else "leaf-lance"
            a(kind,(16+(i%4)*33,15+(i//4)*33),7+(i%3)*8,(24+i%3*2,14 if kind=="leaf-oval" else 10,6),.92,i%4,2+i%3)
        a("block",(126,126),3,(7,7,11),.95,0,0)
    else:raise ValueError(name)
    return out
def paste(world,mask,lo):
    hi=lo+mask.shape
    assert np.all(lo>=0) and np.all(hi<=world.shape)
    sl=tuple(slice(a,b) for a,b in zip(lo,hi));world[sl]|=mask
def iou(a,b):
    return float(np.count_nonzero(a&b)/max(1,np.count_nonzero(a|b)))
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def mesh(mask):
    if not mask.any():return None
    v,f,_,_=marching_cubes(np.pad(mask.astype(np.float32),1),.5,allow_degenerate=False)
    return (v-1)*PITCH,f
def export(path,mask):
    v,f=mesh(mask)
    trimesh.Trimesh(vertices=v,faces=f,process=False).export(path)
def label_input(source):
    labs,n=label(source);out=[]
    for i in range(1,n+1):
        coords=np.argwhere(labs==i)
        if len(coords)<12:continue
        lo=coords.min(0);hi=coords.max(0)+1
        mask=(labs[tuple(slice(a,b) for a,b in zip(lo,hi))]==i)
        out.append({"id":f"occ-{len(out):03d}","lo":lo,"shape":np.array(mask.shape),"mask":mask})
    return out
def candidate(fam,dims,p,yaw):
    # Fit candidate within observed bounds; normalizing occupied extent permits
    # explicit instance size overrides rather than unique geometry definitions.
    nd=tuple(dims[[1,0,2]] if yaw%2 else dims)
    # generate canonical template at high fixed resolution, sample into observed dimensions
    a=make_mask(fam,(64,64,64),p,yaw)
    idx=[np.clip(((np.arange(n)+.5)*a.shape[k]/n).astype(int),0,a.shape[k]-1) for k,n in enumerate(dims)]
    return a[np.ix_(*idx)]
CACHE={}
def cand(fam,dims,p,yaw):
    key=(fam,tuple(dims),p,yaw)
    if key not in CACHE:CACHE[key]=candidate(fam,dims,p,yaw)
    return CACHE[key]
def aspect_penalty(fam,dims,yaw):
    d=dims[[1,0,2]] if yaw%2 else dims
    return float(np.mean((normdims(d)-normdims(LIB[fam][1]))**2))
def observations(rec,rng):
    dims=rec["shape"];x=np.arange(dims[0])[:,None,None]
    # Hold an interior slab; bbox is separately observed from segmentation.
    held=np.broadcast_to((x>=int(dims[0]*.38))&(x<max(int(dims[0]*.38)+1,int(dims[0]*.62))),tuple(dims))
    val=(rng.random(tuple(dims))<.25)&~held
    train=~held&~val
    if not train.any() or not val.any():raise ValueError("insufficient observations")
    return train,val,held
def fit_one(rec,train,val,definitions=None):
    dims=rec["shape"];target=rec["mask"];rank=[]
    options=[(f,p) for f in LIB for p in LIB[f][2]] if definitions is None else [(v["family"],v["p"]) for v in definitions.values()]
    for fam,p in options:
        for yaw in range(4):
            a=cand(fam,dims,p,yaw);pen=aspect_penalty(fam,dims,yaw)
            score=iou(a[train],target[train])-.25*pen
            rank.append((score,iou(a[val],target[val])-.25*pen,fam,p,yaw))
    rank.sort(key=lambda x:(-x[0],-x[1],x[2],x[3],x[4]))
    best=rank[0]
    # shortlist only observed fit; validation selects among training-near candidates.
    top=[x for x in rank if x[0]>=best[0]-.025]
    top.sort(key=lambda x:(-x[1],-x[0],x[2],x[3],x[4]));best=top[0]
    second=max((x[1] for x in rank if x[2]!=best[2]),default=-1)
    return {"family":best[2],"p":float(best[3]),"yaw":int(best[4]),"train":float(best[0]),"validation":float(best[1]),"family_margin":float(best[1]-second)}
def definition(fam,p,rev=1):
    body={"family":fam,"p":float(p),"revision":rev,"primitive_kind":LIB[fam][0],"representation":"research normalized parametric template"}
    return dict(body,pin=digest(body))
def scene_source(name,recs,selected,definitions):
    instances=[]
    for r,s in zip(recs,selected):
        fam=s["family"];d=definitions[fam]
        instances.append({"id":r["id"],"definition":d["pin"],"family":fam,"origin_grid":r["lo"].tolist(),"size_grid":r["shape"].tolist(),"yaw_quarter_turns":s["yaw"],"material_override":list(r["color"]),"confidence":{"observed_fit":s["validation"],"family_margin":s["family_margin"]}})
    return {"schema":"oneirifact.bootstrap-research-proposal/v1","native_admission":False,"scene":name,"pitch":PITCH,"definitions":{d["pin"]:d for d in definitions.values()},"instances":instances}
def compile_source(src):
    world=np.zeros(WORLD,bool);parts={}
    for inst in src["instances"]:
        d=src["definitions"][inst["definition"]];body={k:v for k,v in d.items() if k!="pin"}
        assert digest(body)==inst["definition"] and inst["family"]==d["family"]
        dims=np.array(inst["size_grid"]);m=cand(d["family"],dims,d["p"],inst["yaw_quarter_turns"]);lo=np.array(inst["origin_grid"])
        paste(world,m,lo);parts[inst["id"]]=(m,lo)
    return world,parts
def glb_scene(path,src):
    # Real shared geometry nodes; per-instance uniform/nonuniform dimensions
    # and quarter turns are derived transport only, not a Foundry transform ABI.
    s=trimesh.Scene()
    for pin,d in src["definitions"].items():
        m=make_mask(d["family"],(48,48,48),d["p"],0)
        v,f=mesh(m);v=v/(np.array(m.shape)*PITCH)
        s.geometry[pin]=trimesh.Trimesh(vertices=v,faces=f,process=False)
    for i in src["instances"]:
        pin=i["definition"];dims=np.array(i["size_grid"])*PITCH
        yaw=i["yaw_quarter_turns"]%4
        # rotate unit-cube geometry about center and scale into world-axis envelope
        ang=yaw*math.pi/2;R=np.array([[math.cos(ang),-math.sin(ang),0],[math.sin(ang),math.cos(ang),0],[0,0,1]])
        A=np.diag(dims)@R;M=np.eye(4);M[:3,:3]=A
        M[:3,3]=np.array(i["origin_grid"])*PITCH+dims/2-A@np.full(3,.5)
        s.graph.update(frame_to=i["id"],matrix=M,geometry=pin)
    s.export(path)
    raw=path.read_bytes();n=int.from_bytes(raw[12:16],"little");g=json.loads(raw[20:20+n])
    refs=[x["mesh"] for x in g.get("nodes",[]) if "mesh" in x]
    return {"mesh_nodes":len(refs),"unique_mesh_indices":len(set(refs)),"mesh_array":len(g.get("meshes",[]))}
def pair_metrics(truth,pred):
    a=b=c=0
    for i in range(len(truth)):
        for j in range(i+1,len(truth)):
            t=truth[i]==truth[j];p=pred[i]==pred[j]
            a+=t and p;b+=(not t) and p;c+=t and (not p)
    return {"tp":a,"fp":b,"fn":c,"precision":a/max(1,a+b),"recall":a/max(1,a+c)}
def draw_panel(im,rect,parts,colors):
    x0,y0,w,h=rect;d=ImageDraw.Draw(im);d.rectangle((x0,y0,x0+w-1,y0+h-1),fill=(22,34,45))
    v=[];faces=[];col=[];o=0
    for k,(m,lo) in parts.items():
        if not m.any():continue
        a,b=mesh(m);a+=np.asarray(lo)*PITCH
        v.append(a);faces.append(b+o);o+=len(a);col.extend([colors.get(k,(150,192,211))]*len(b))
    if not v:return
    v=np.concatenate(v);f=np.concatenate(faces);center=np.array(WORLD)*PITCH/2
    p=v-center;ang=.72;c=math.cos(ang);s=math.sin(ang);p=p@np.array([[c,-s,0],[s,c,0],[0,0,1]])
    b=.65;c=math.cos(b);s=math.sin(b);p=p@np.array([[1,0,0],[0,c,-s],[0,s,c]])
    sc=min(w,h)/(max(WORLD)*PITCH*1.55);xy=np.column_stack((x0+w/2+p[:,0]*sc,y0+h*.56-p[:,2]*sc))
    t=p[f];n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);n/=np.maximum(np.linalg.norm(n,axis=1)[:,None],1e-10)
    shade=.42+.58*np.abs(n@np.array([.3,.80,.52]))
    for j in np.argsort(t[:,:,1].mean(1)):
        d.polygon([tuple(q) for q in xy[f[j]]],fill=tuple(int(x*shade[j]) for x in col[j]))
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))
def run(name,out):
    out.mkdir(parents=True,exist_ok=False);t=time.monotonic();rng=np.random.default_rng(20261129)
    refs=specs(name);truth=np.zeros(WORLD,bool)
    # Input color observation, not used for family classification.
    color=np.zeros((*WORLD,3),np.uint8)
    for r in refs:
        lo=r["lo"];hi=lo+r["mask"].shape;sl=tuple(slice(a,b) for a,b in zip(lo,hi))
        assert not (truth[sl]&r["mask"]).any(),"source object overlap"
        paste(truth,r["mask"],lo);color[sl][r["mask"]]=r["color"]
    recs=label_input(truth)
    # No source ID enters classifier. Match discovered components to
    # reference only after freeze. Source separated components expected.
    for rec in recs:
        lo=rec["lo"];sl=tuple(slice(a,b) for a,b in zip(lo,lo+rec["shape"]))
        rec["color"]=np.median(color[sl][rec["mask"]],axis=0).astype(int).tolist()
    splits=[observations(r,rng) for r in recs]
    independent=[fit_one(r,tr,va) for r,(tr,va,_) in zip(recs,splits)]
    discovery=[i for i in range(len(recs)) if i%4!=2];transfer=[i for i in range(len(recs)) if i%4==2]
    # Discovery-only prototype fit: choose one p per inferred family by mean
    # training fit at each discovery occurrence, validation as tie break.
    defs={}
    for fam in sorted({independent[i]["family"] for i in discovery}):
        ids=[i for i in discovery if independent[i]["family"]==fam]
        rank=[]
        for p in LIB[fam][2]:
            vals=[];vls=[]
            for i in ids:
                r=recs[i];tr,va,_=splits[i];yaw=independent[i]["yaw"]
                a=cand(fam,r["shape"],p,yaw);vals.append(iou(a[tr],r["mask"][tr]));vls.append(iou(a[va],r["mask"][va]))
            rank.append((float(np.mean(vals)),float(np.mean(vls)),p))
        p=max(rank,key=lambda x:(x[0],x[1],-x[2]))[2]
        defs[fam]=definition(fam,p)
    shared=[fit_one(r,tr,va,defs) for r,(tr,va,_) in zip(recs,splits)]
    src=scene_source(name,recs,shared,defs)
    # Expose forced nearest-prototype comparisons as research, never automatic
    # admission. Hold disagreements or insufficient observed evidence.
    for inst,fit,pooled in zip(src["instances"],independent,shared):
        inst["disposition"]="PROPOSAL_ONLY" if fit["family"]==pooled["family"] and pooled["validation"]>=.75 and pooled["family_margin"]>=.02 else "HELD_RETAIN_SOURCE"
    # Logical serialized baseline uses an independent definition for each occurrence.
    independent_source={"scene":name,"definitions":{r["id"]:definition(f["family"],f["p"]) for r,f in zip(recs,independent)},"instances":[{"id":r["id"],"definition":r["id"],"origin_grid":r["lo"].tolist(),"size_grid":r["shape"].tolist(),"yaw_quarter_turns":f["yaw"],"material_override":r["color"]} for r,f in zip(recs,independent)]}
    dump(out/"independent-proposal.json",independent_source)
    np.savez_compressed(out/"observed-and-held.npz",source=truth,**{r["id"]+"-train":s[0] for r,s in zip(recs,splits)},**{r["id"]+"-validation":s[1] for r,s in zip(recs,splits)},**{r["id"]+"-held":s[2] for r,s in zip(recs,splits)})
    frozen={"source":src,"discovery":[recs[i]["id"] for i in discovery],"transfer":[recs[i]["id"] for i in transfer],"independent_observed_fits":independent,"shared_observed_fits":shared,"split":"local x interior withheld; full connected-component bbox available as observation; discovery IDs only fit shared definitions"}
    dump(out/"frozen.json",frozen);dump(out/"recovered-proposal.json",src)
    # Only now consult reference labels and withheld cells.
    dump(out/"reference-parameters.json",[{"family":r["family"],"origin_grid":r["lo"].tolist(),"color":list(r["color"]),"parameters":r["parameters"]} for r in refs])
    true_fam=[];matched=[];rows=[];original_parts={};independent_parts={};shared_world,shared_parts=compile_source(src);ind_world=np.zeros(WORLD,bool)
    for i,(rec,fit,sharedfit,sp) in enumerate(zip(recs,independent,shared,splits)):
        lo=rec["lo"];m=rec["mask"];_,_,held=sp
        exact=[j for j,r in enumerate(refs) if np.array_equal(lo,r["lo"]) and m.shape==r["mask"].shape and np.array_equal(m,r["mask"])]
        matched.append(len(exact)==1);fam=refs[exact[0]]["family"] if len(exact)==1 else "unresolved-"+rec["id"];true_fam.append(fam)
        a=cand(fit["family"],rec["shape"],fit["p"],fit["yaw"])
        b=shared_parts[rec["id"]][0]
        paste(ind_world,a,lo);original_parts[rec["id"]]=(m,lo);independent_parts[rec["id"]]=(a,lo)
        rows.append({"id":rec["id"],"true_family":fam,"independent":fit,"shared":sharedfit,"split":"transfer" if i in transfer else "discovery","independent_held_iou":iou(a[held],m[held]),"shared_held_iou":iou(b[held],m[held]),"shared_full_iou":iou(b,m)})
    # Edit most repeated inferred prototype, deterministic cohort selection.
    counts={f:sum(x["family"]==f for x in src["instances"]) for f in defs}
    cohort=max(counts,key=lambda f:(counts[f],f))
    # Ensure edit visible: if bbox-normalized parameter is degenerate, change family
    # within this research proposal as an explicit source replacement to block.
    replacement=definition("block",.80,2)
    edited=json.loads(json.dumps(src));edited["definitions"][replacement["pin"]]=replacement
    targeted=[]
    for inst in edited["instances"]:
        if inst["family"]==cohort:
            targeted.append(inst["id"]);inst["definition"]=replacement["pin"];inst["family"]="block"
    edit_world,edit_parts=compile_source(edited)
    unchanged=[r["id"] for r in recs if r["id"] not in targeted]
    oldmap={i["id"]:i for i in src["instances"]};emap={i["id"]:i for i in edited["instances"]}
    assert all(oldmap[i]==emap[i] and np.array_equal(shared_parts[i][0],edit_parts[i][0]) for i in unchanged)
    assert all(oldmap[i]["origin_grid"]==emap[i]["origin_grid"] and oldmap[i]["material_override"]==emap[i]["material_override"] for i in targeted)
    # Fork one occurrence from original graph; preserve original pins/IDs/siblings.
    fork=json.loads(json.dumps(src));fork["definitions"][replacement["pin"]]=replacement
    chosen=targeted[0]
    for inst in fork["instances"]:
        if inst["id"]==chosen:inst["definition"]=replacement["pin"];inst["family"]="block"
    fw,fp=compile_source(fork)
    assert all(np.array_equal(shared_parts[i][0],fp[i][0]) for i in shared_parts if i!=chosen)
    # Explicit rollback by retained source, verify hash and occupancy identity.
    rb,_=compile_source(json.loads(json.dumps(src)));assert np.array_equal(rb,shared_world)
    dump(out/"cohort-replaced-proposal.json",edited);dump(out/"single-fork-proposal.json",fork)
    dump(out/"edit-receipt.json",{"cohort":cohort,"targeted":targeted,"untouched":unchanged,"fork":chosen,"before":digest(src),"after":digest(edited),"rollback":digest(src),"changed_geometry_ids":[i for i in targeted if not np.array_equal(shared_parts[i][0],edit_parts[i][0])],"fork_geometry_changed":not np.array_equal(shared_parts[chosen][0],fp[chosen][0]),"unrelated_geometry_and_instance_bytes_unchanged":True})
    for tag,world in [("original",truth),("independent",ind_world),("shared",shared_world),("cohort-replaced",edit_world),("single-fork",fw)]:export(out/f"{tag}.obj",world)
    glb={tag:glb_scene(out/f"{tag}.glb",s) for tag,s in [("shared",src),("cohort-replaced",edited),("single-fork",fork)]}
    # Scene volumetric signed disagreement on same exact lattice.
    diff={"missing":truth&~shared_world,"extra":shared_world&~truth}
    for k,v in diff.items():
        if v.any():export(out/f"{k}.obj",v)
    colors={r["id"]:r["color"] for r in recs};edited_colors={**colors,**{i:(224,128,76) for i in targeted}}
    im=Image.new("RGB",(1520,530),"#101820");d=ImageDraw.Draw(im)
    d.text((16,12),f"{name.upper()} | Original synthetic scene / independent fit / shared prototypes / explicit cohort replacement",fill="white")
    for i,(tag,p,c) in enumerate([("Original",original_parts,colors),("Independent fit",independent_parts,colors),("Shared definitions",shared_parts,colors),("Replace repeated family",edit_parts,edited_colors)]):
        x=8+i*378;draw_panel(im,(x,45,370,438),p,c);d.text((x+8,490),tag,fill="white")
    im.save(out/"comparison.png")
    # Produce same offline viewer template used by prior archive browser. Actual
    # signed Boolean voxel region geometry, common scene coordinates.
    store={};viewrows=[]
    def entry(m):
        if m is None:return None
        v,f=m;vr=np.asarray(v,dtype="<f4").tobytes();fr=np.asarray(f,dtype="<u4").tobytes()
        key=hashlib.sha256(vr+fr).hexdigest()[:32];store[key]={"v":base64.b64encode(vr).decode(),"f":base64.b64encode(fr).decode(),"count":int(f.size)};return key
    original_id=entry(mesh(truth));center=(np.array(WORLD)*PITCH/2).tolist();span=max(WORLD)*PITCH*1.12
    for tag,w in [("Independent fit",ind_world),("Shared prototypes",shared_world),("Cohort replacement",edit_world),("Single-instance fork",fw)]:
        a=truth&~w;b=w&~truth;c=truth&w
        viewrows.append({"experiment":"Bootstrap / repetition","fixture":name,"method":tag,"resolution":"source grid","center":center,"scale":1.75/span,"yup":False,"original":original_id,"inferred":entry(mesh(w)),"heldout":None,"qualification":"research only; no native admission","source":{"synthetic":True,"source_sha256":digest(src)},"metrics":{"instances":len(recs),"definitions":len(defs),"cohort":cohort,"targeted":targeted},"kind":"voxel","grid":str(WORLD),"diff":{"missing":entry(mesh(a)),"extra":entry(mesh(b)),"overlap":entry(mesh(c))},"iou":iou(truth,w),"missingFraction":float(a.sum()/truth.sum()),"extraFraction":float(b.sum()/truth.sum()),"note":"Actual common-lattice occupancy disagreement, not exact solid CAD Boolean. Edits intentionally differ from source."})
    payload=base64.b64encode(gzip.compress(json.dumps({"rows":viewrows,"meshes":store},separators=(",",":")).encode(),mtime=0)).decode()
    template=(Path(__file__).resolve().parents[1]/"inverse-four-lane"/"viewer.html").read_text()
    (out/"viewer.html").write_text(template.replace("__PAYLOAD__",payload))
    res={"scene":name,"scope":"original separated synthetic components, full segmentation bounds observed; not raw scans/photo/video or private Foundry","source_instances":len(refs),"detected_components":len(recs),"exact_segmentation_matches":sum(matched),"prototype_definitions":len(defs),"occurrences_per_definition":len(recs)/len(defs),"pairwise_family":pair_metrics(true_fam,[x["family"] for x in shared]),"independent_mean_held_iou":float(np.mean([x["independent_held_iou"] for x in rows])),"shared_mean_held_iou":float(np.mean([x["shared_held_iou"] for x in rows])),"transfer_mean_held_iou":float(np.mean([rows[i]["shared_held_iou"] for i in transfer])) if transfer else None,"shared_scene_iou":iou(truth,shared_world),"independent_scene_iou":iou(truth,ind_world),"cohort":cohort,"cohort_references_changed":len(targeted),"cohort_geometry_changed":sum(not np.array_equal(shared_parts[i][0],edit_parts[i][0]) for i in targeted),"fork_geometry_changed":not np.array_equal(shared_parts[chosen][0],fp[chosen][0]),"untouched_instances":len(unchanged),"glb":glb,"rows":rows,"proposals_only":sum(i["disposition"]=="PROPOSAL_ONLY" for i in src["instances"]),"held_retain_source":sum(i["disposition"]=="HELD_RETAIN_SOURCE" for i in src["instances"]),"independent_logical_definitions":len(recs),"independent_unique_family_parameter_pairs":len({(f["family"],f["p"]) for f in independent}),"independent_definition_bytes":len(json.dumps(independent_source["definitions"],separators=(",",":"))),"shared_definition_bytes":len(json.dumps(src["definitions"],separators=(",",":"))),"native_admission":False,"elapsed_s":time.monotonic()-t,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    dump(out/"receipt.json",res);print("BOOTSTRAP",json.dumps({k:v for k,v in res.items() if k!="rows"}),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("scene",choices=["cake","furniture","fixtures","foliage"]);p.add_argument("out",type=Path);a=p.parse_args();run(a.scene,a.out)
