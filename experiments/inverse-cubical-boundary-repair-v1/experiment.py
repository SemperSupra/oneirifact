#!/usr/bin/env python3
"""Cubical boundary manifold screen and observation-preserving local repair."""
import collections,hashlib,itertools,json,math,pathlib,resource,subprocess,sys,time
import anchor as a
import donor as d
SEEDS=(30271,93701)
PIN_A="34f72295a3978527a3afc49f68ac3d9aa3fb326a32951e0e569f94a63da478eb"
N=d.N
CAP=64
EDITS=4
OLD_RECIPE={"axes":[[-0.8800484716818869,-0.292899389638877,0.37379758565237997],[-0.11861070812693339,0.8977603785326047,0.4242143357485951],[0.45983278200667943,-0.32899278151073125,0.824813653079185]],"bounds":[[-14.123370901433411,-1.6083941541578346],[8.362755044185844,15.121518214390877],[6.98234326927467,12.423013226303564]],"shape":"box"}
def cross(x,y):return (x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0])
def owned(v):
    out=[]
    for f in d.faces(v):
        n=cross(a.sub(f[1],f[0]),a.sub(f[2],f[1]))
        assert sum(abs(x) for x in n)==1
        p=tuple((sum(q[j] for q in f)-2*n[j])//4 for j in range(3))
        assert p in v and tuple(p[j]+n[j] for j in range(3)) not in v
        out.append((tuple(f),p))
    return out
def weld(ff):
    coords=sorted({p for f in ff for p in f});ids={p:i for i,p in enumerate(coords)}
    return coords,[tuple(ids[p] for p in f) for f in ff]
def stats(coords,ff):
    edges=collections.defaultdict(list);links=collections.defaultdict(list)
    for f in ff:
        assert len(f)==len(set(f))==4
        for i,u in enumerate(f):
            v=f[(i+1)%4];edges[tuple(sorted((u,v)))].append((u,v))
            links[u].append((f[(i-1)%4],v))
    bad_edges=[key for key,es in edges.items() if len(es)!=2 or es[0]!=es[1][::-1]]
    bad_links=[]
    for u,es in links.items():
        degree=collections.Counter();g=collections.defaultdict(set)
        for x,y in es:
            degree[x]+=1;degree[y]+=1;g[x].add(y);g[y].add(x)
        reach=set();todo=[next(iter(g))]
        while todo:
            x=todo.pop()
            if x in reach:continue
            reach.add(x);todo.extend(g[x]-reach)
        if any(n!=2 for n in degree.values()) or len(reach)!=len(g):bad_links.append(u)
    points={coords[i] for edge in bad_edges for i in edge}|{coords[i] for i in bad_links}
    return {"vertices":len(coords),"faces":len(ff),"bad_edges":len(bad_edges),"bad_vertex_links":len(bad_links),
        "duplicate_coordinates":len(coords)-len(set(coords)),"defect_points":sorted(points)}
def raw(v):
    ff=[tuple(f) for f in d.faces(v)];coords,faces=weld(ff)
    return coords,faces,stats(coords,faces)
def split(v):
    pairs=owned(v);ff=[f for f,p in pairs];ee=collections.defaultdict(list)
    for j,f in enumerate(ff):
        for i,u in enumerate(f):
            w=f[(i+1)%4];ee[tuple(sorted((u,w)))].append(j)
    parent=list(range(4*len(ff)))
    def find(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    def union(i,j):
        i,j=find(i),find(j)
        if i!=j:parent[max(i,j)]=min(i,j)
    for edge,fs in ee.items():
        if len(fs)==2:match=[fs]
        elif len(fs)==4:
            groups=collections.defaultdict(list)
            for j in fs:groups[pairs[j][1]].append(j)
            match=list(groups.values())
            assert sorted(map(len,match))==[2,2]
        else:raise AssertionError(("unsupported cubical edge",edge,len(fs)))
        for j,k in match:
            for p in edge:union(4*j+ff[j].index(p),4*k+ff[k].index(p))
    idx={};coords=[];faces=[]
    for j,f in enumerate(ff):
        ids=[]
        for i,p in enumerate(f):
            root=find(4*j+i)
            if root not in idx:idx[root]=len(coords);coords.append(p)
            assert coords[idx[root]]==p;ids.append(idx[root])
        faces.append(tuple(ids))
    assert [tuple(coords[i] for i in f) for f in faces]==ff
    return coords,faces,stats(coords,faces)
def write(path,coords,ff):
    with path.open("w") as w:
        for p in coords:w.write("v %d %d %d\n"%p)
        for f in ff:w.write("f "+" ".join(str(i+1) for i in f)+"\n")
    cc=[];faces=[]
    for l in path.read_text().splitlines():
        p=l.split()
        if p[0]=="v":cc.append(tuple(map(int,p[1:])))
        elif p[0]=="f":faces.append(tuple(int(x)-1 for x in p[1:]))
    assert cc==coords and faces==ff
def defect(s):return s["bad_edges"]+s["bad_vertex_links"]
def signature(v,rows):
    ds=d.depths(v)
    return [ds[k][i] for k,i,t in rows]
def candidates(s):
    return sorted({q for p in s["defect_points"] for q in itertools.product(*[(x-1,x) for x in p]) if all(0<=x<N for x in q)})
def repair(v,rows):
    # Maintain exact predicted values at ALL observed fit/validation rays.
    # No held values or truth in this function.
    baseline=signature(v,rows);w=set(v);_,_,s=raw(w);trace=[];attempts=0
    for step in range(EDITS):
        if not defect(s):break
        pool=candidates(s);good=[];checked=[]
        for q in pool[:CAP]:
            attempts+=1;z=w^{q}
            if not z:continue
            if signature(z,rows)!=baseline:
                checked.append({"voxel":q,"status":"OBSERVATION_CHANGE"});continue
            _,_,t=raw(z);checked.append({"voxel":q,"status":"PRESERVED","defect":defect(t)})
            if defect(t)<defect(s):good.append((defect(t),q,z,t))
        item={"step":step,"candidate_count":len(pool),"considered":min(CAP,len(pool)),"checks":checked,"before":defect(s)}
        if not good:item["selected"]=None;trace.append(item);break
        _,q,w,s=min(good,key=lambda z:(z[0],z[1]));item["selected"]=q;item["after"]=defect(s);trace.append(item)
    assert signature(w,rows)==baseline
    admissible=defect(s)==0
    result=w if admissible else v
    return result,{"status":"ALREADY_VALID" if w==v and admissible else "REPAIRED" if admissible else "HELD_NO_ADMISSIBLE_REPAIR",
        "attempts":attempts,"trace":trace,"partial_edit_count":len(w^v),"partial_defect":defect(s),
        "selected_edit_count":len(result^v)}
def fit_pick(tr,va):
    result=a.solve({"train":tr,"validation":va})["frozen"]["methods"]
    rows=[(e["fit"],e["validation"],i,j,e["recipe"]) for i,method in enumerate(a.METHODS) for j,e in enumerate(result[method]["candidates"])]
    return min(rows,key=lambda x:x[:4])[-1]
def controls():
    assert hashlib.sha256(pathlib.Path(a.__file__).read_bytes()).hexdigest()==PIN_A
    assert hashlib.sha256(pathlib.Path(d.__file__).read_bytes()).hexdigest()==a.PIN
    c=a.controls();out={}
    for name,v in {"face_touch":{(6,6,6),(7,6,6)},"edge_touch":{(6,6,6),(7,7,6)},"vertex_touch":{(6,6,6),(7,7,7)}}.items():
        x,y,s=raw(v);xx,yy,t=split(v)
        assert [tuple(x[i] for i in f) for f in y]==[tuple(xx[i] for i in f) for f in yy]
        assert defect(t)==0
        assert (defect(s)==0)==(name=="face_touch")
        if name!="face_touch":assert t["duplicate_coordinates"]>0
        out[name]={"welded":s,"split":t}
    return {"prior":c,"contacts":out}
def case(dst,v,truth,tr,va,he,label,recipe=None):
    dst.mkdir(parents=True,exist_ok=False)
    coords,ff,s=raw(v);cc,gg,t=split(v)
    assert collections.Counter(tuple(coords[i] for i in f) for f in ff)==collections.Counter(tuple(cc[i] for i in f) for f in gg)
    result,rep=repair(v,tr+va);rr,hh,u=raw(result)
    assert signature(result,tr+va)==signature(v,tr+va)
    if rep["status"]!="HELD_NO_ADMISSIBLE_REPAIR":assert defect(u)==0
    write(dst/"welded.obj",coords,ff);write(dst/"split.obj",cc,gg);write(dst/"selected.obj",rr,hh)
    d.save(dst/"observed.json",{"train":tr,"validation":va})
    frozen={"label":label,"recipe":recipe,"original_occupancy":sorted(v),"selected_occupancy":sorted(result),"raw":s,"split":t,"selected":u,"repair":rep,
            "original_signature_sha":d.digest(signature(v,tr+va)),"selected_signature_sha":d.digest(signature(result,tr+va)),
            "face_geometry_preserved":True}
    d.save(dst/"decision.json",{"frozen":frozen,"frozen_sha":d.digest(frozen)})
    d.save(dst/"reference.json",{"occupied":sorted(truth),"held":he})
    d.write_obj(dst/"reference.obj",truth)
    d.review(dst/"review.svg",[("Reference",truth),("Original",v),("Selected",result)])
    vds=d.depths(v);wds=d.depths(result)
    return {"label":label,"raw":s,"split":t,"selected":u,"repair":{k:x for k,x in rep.items() if k!="trace"},
        "exact_face_preservation":True,"observed_signature_equal":True,
        "original_iou":len(v&truth)/len(v|truth),"selected_iou":len(result&truth)/len(result|truth),
        "original_held_l1":d.loss(vds,he)/max(1,len(he)),"selected_held_l1":d.loss(wds,he)/max(1,len(he)),
        "original_discrete_topology":d.topo(v),"selected_discrete_topology":d.topo(result),"reference_topology":d.topo(truth),
        "frozen_sha":d.digest(frozen)}
def main(root):
    root.mkdir(exist_ok=True,parents=True);start=time.monotonic();d.save(root/"controls.json",controls())
    rows=[]
    # Prior archive cell-03 exact recipe, selected by both prior arms.
    ref,_=a.source(54139,"box","oblique");tr,va,he,_,_,_=a.observe(d.depths(ref),54139+37,"clear")
    assert d.digest({"train":tr,"validation":va})=="650644641279c75ddfa24f4ad8ff4181aebaee0918229046615c1e26b5590f41"
    v=a.raster(OLD_RECIPE);assert raw(v)[2]["bad_edges"]==2
    old=case(root/"prior-cell-03",v,ref,tr,va,he,"prior-cell-03",OLD_RECIPE)
    # Verify original provider OBJ bytes from the archived exact recipe.
    d.write_obj(root/"prior-cell-03"/"donor-replay.obj",v)
    old["donor_obj_sha256"]=hashlib.sha256((root/"prior-cell-03"/"donor-replay.obj").read_bytes()).hexdigest()
    assert old["donor_obj_sha256"]=="a9026272d4c5b6f0fc4c80fbb3f44bd99fbdd1474a1bcafd6783450e9e50dc39"
    d.save(root/"prior-result.json",old)
    for seed,f,pose in itertools.product(SEEDS,a.FAMILIES,a.POSES):
        truth,_=a.source(seed,f,pose);ds=d.depths(truth);prior=None
        for regime in a.REGIMES:
            tr,va,he,_,_,_=a.observe(ds,seed+503*a.FAMILIES.index(f)+37*a.POSES.index(pose),regime)
            ids=([x[:2] for x in tr],[x[:2] for x in va],he)
            if regime=="stripe":prior=ids
            if regime=="stripe_outlier":assert prior==ids
            recipe=fit_pick(tr,va);v=a.raster(recipe)
            row=case(root/f"cell-{len(rows):02d}",v,truth,tr,va,he,f"{seed}-{f}-{pose}-{regime}",recipe)
            row.update({"seed":seed,"family":f,"pose":pose,"regime":regime});rows.append(row)
    assert len(rows)==36
    defective=[r for r in rows if defect(r["raw"])>0]
    summary={"fresh_cells":len(rows),"initial_defective":len(defective),
        "split_index_valid_among_defective":sum(defect(r["split"])==0 for r in defective),
        "split_coincident_among_defective":sum(r["split"]["duplicate_coordinates"]>0 for r in defective),
        "strict_repairs_among_defective":sum(r["repair"]["status"]=="REPAIRED" for r in defective),
        "held_among_defective":sum(r["repair"]["status"]=="HELD_NO_ADMISSIBLE_REPAIR" for r in defective),
        "exact_observed_signature_all":sum(r["observed_signature_equal"] for r in rows),
        "mean_original_iou":sum(r["original_iou"] for r in rows)/len(rows),"mean_selected_iou":sum(r["selected_iou"] for r in rows)/len(rows),
        "mean_original_held_l1":sum(r["original_held_l1"] for r in rows)/len(rows),"mean_selected_held_l1":sum(r["selected_held_l1"] for r in rows)/len(rows),
        "proposals_attempted":sum(r["repair"]["attempts"] for r in rows),"selected_voxel_edits":sum(r["repair"]["selected_edit_count"] for r in rows)}
    report={"scope":"finite cubical boundary indexing and bounded occupancy edits, exact coordinate surface for split only; coincident sheets not embedded validity; strict repair is only a cubical edge and vertex-link screen",
        "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"source_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        "anchor_sha256":PIN_A,"donor_sha256":a.PIN,"seeds":SEEDS,"groups":12,"cells":36,"max_edits":EDITS,"proposal_cap_per_step":CAP,
        "prior_case":old,"summary":summary,"wall_seconds":time.monotonic()-start,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"results":rows}
    d.save(root/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
if __name__=="__main__":main(pathlib.Path(sys.argv[1]))
