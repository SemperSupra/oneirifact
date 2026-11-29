"""Original public synthetic containment experiment, not Foundry.
Selection uses observed validation and explicit supplied complete topology prior only.
AABB proof is conservative for this restricted axis-aligned CSG grammar.
"""
import sys,json,time,resource,hashlib
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from PIL import Image,ImageDraw
from skimage.measure import marching_cubes
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"inverse-spatial-cv"))
import priors as prev
base=prev.base
old=prev.old
LIMIT=1.
MARGIN=.025
PIN="c9943a8d9c3f548c10e3e2f0575d35ed40aef153689068b8c99cb82d9b20671c"
# Byte-derived numerical values from official archived public PR143 offset-bore-frozen.json.
REG=[{"combine":"root","primitive":{"op":"box","center":[-0.0029377354955825055,-0.16268927597252325,-0.003726078529079023],"dims":[1.345071053152046,1.1002483167456933,1.0104782932865501]}},{"combine":"union","primitive":{"op":"cylinder","center":[-0.0068660231121101065,0.5443166959950252,-0.09832723436598478],"dims":[0.7369687751357084,0.8212449259898378]}},{"combine":"difference","primitive":{"op":"cylinder","center":[0.0806316230663636,-0.2510183111042594,0.0005369059365752217],"dims":[0.2704223295926512,1.9038744862723846]}}]
def fixtures():
    e,p=old.entry,old.primitive
    return {
      "shifted-bore":[e(p("box",(.03,.14,.02),(1.46,1.58,1.16))),e(p("cylinder",(.19,-.17,0),(.28,2.15)),"difference")],
      "disjoint-offset":[e(p("sphere",(-.47,-.06,.05),(.39,))),e(p("sphere",(.53,.12,-.08),(.40,)),"union")],
      "clipped-round":[e(p("sphere",(0,.09,0),(.91,))),e(p("box",(.06,.08,.15),(1.52,1.75,.99)),"intersection")]
    }
def extent(p):
    d=np.asarray(p["dims"])
    return d/2 if p["op"]=="box" else np.repeat(d[0],3) if p["op"]=="sphere" else np.array([d[0],d[0],d[1]/2])
def bounds(prog):
    lo=hi=None
    for s in prog:
        p=s["primitive"];c=np.asarray(p["center"]);ex=extent(p);a,b=c-ex,c+ex
        if s["combine"]=="root":lo,hi=a,b
        elif s["combine"]=="union":lo,hi=np.minimum(lo,a),np.maximum(hi,b)
        elif s["combine"]=="intersection":lo,hi=np.maximum(lo,a),np.minimum(hi,b)
        elif s["combine"]=="difference":pass
        else:raise ValueError("operator")
    return lo,hi
def containment(p,limit=LIMIT):
    lo,hi=bounds(p)
    proven=bool(np.all(lo>=-limit) and np.all(hi<=limit) and np.all(lo<hi))
    # Independent exterior lattice and exact contract faces. Finite sample is not a proof.
    q=np.linspace(-1.65,1.65,49);g=np.stack(np.meshgrid(q,q,q,indexing="ij"),-1).reshape(-1,3)
    g=g[np.max(np.abs(g),axis=1)>=limit]
    z=np.linspace(-limit,limit,73);uv=np.stack(np.meshgrid(z,z,indexing="ij"),-1).reshape(-1,2)
    faces=[]
    for ax in range(3):
        for side in (-limit,limit):
            f=np.zeros((len(uv),3));f[:,ax]=side;f[:,[i for i in range(3) if i!=ax]]=uv;faces.append(f)
    g=np.concatenate([g,*faces]);field=old.eval_program(p,g);i=int(field.argmin())
    return {"aabb_lo":lo.tolist(),"aabb_hi":hi.tolist(),"interval_proven":proven,"outside_samples":len(g),"outside_occupied":int((field<0).sum()),"min_exterior_field":float(field[i]),"witness":g[i].tolist(),"sample_clear":bool(field[i]>0)}
def constrained(prog,x,y):
    # Root and union primitives bounded by construction; cutting/intersection tools
    # may protrude. More conservative than final-program interval reasoning.
    layout=[];params=[];lim=LIMIT-MARGIN
    for s in prog:
        p=s["primitive"];k=p["op"];n=len(p["dims"]);positive=s["combine"] in ("root","union")
        layout.append((k,s["combine"],n,positive))
        c=np.clip(np.asarray(p["center"]),-.85,.85)
        if positive:
            room=lim-np.abs(c)
            maxd=2*room if k=="box" else np.array([room.min()]) if k=="sphere" else np.array([room[:2].min(),2*room[2]])
            ratios=np.clip(np.asarray(p["dims"])/maxd,.06,1.)
        else:ratios=np.clip(np.asarray(p["dims"])/2.2,.04,1.)
        params+=list(c)+list(ratios)
    limits=[]
    for k,op,n,positive in layout:limits += [(-.85,.85)]*3+[(.04,1.)]*n
    def unpack(a):
        out=[];i=0
        for k,op,n,positive in layout:
            c=a[i:i+3];r=a[i+3:i+3+n];room=lim-np.abs(c)
            m=2*room if k=="box" else np.array([room.min()]) if k=="sphere" else np.array([room[:2].min(),2*room[2]])
            d=r*m if positive else r*2.2
            out.append(old.entry(old.primitive(k,c,d),op));i+=3+n
        return out
    sign=np.where(y,-1.,1.)
    def loss(a):return float(np.mean(np.logaddexp(0,-sign*old.eval_program(unpack(a),x)/.025)))
    opt=minimize(loss,np.array(params),method="Powell",bounds=limits,options={"maxfev":650,"ftol":1e-5})
    return unpack(opt.x)
def sampled(rng,n,held):
    p=rng.uniform(-1.15,1.15,(n,3));p[:,1]=rng.uniform(.18,1.15,n) if held else rng.uniform(-1.15,.18,n)
    return p
def extended_mesh(p,n):
    # One common enlarged domain so failed geometry is preserved, not silently clipped.
    lo,hi=bounds(p);span=max(1.65,float(np.max(np.abs(np.r_[lo,hi])))+.10)
    q=np.linspace(-span,span,n);xyz=np.stack(np.meshgrid(q,q,q,indexing="ij"),-1).reshape(-1,3)
    a=old.eval_program(p,xyz).reshape(n,n,n)
    if not a.min()<0<a.max():raise ValueError("empty")
    if min(a[0].min(),a[-1].min(),a[:,0].min(),a[:,-1].min(),a[:,:,0].min(),a[:,:,-1].min())<=0:raise ValueError("not enclosed")
    v,f,_,_=marching_cubes(a,0,spacing=(2*span/(n-1),)*3,allow_degenerate=False);v-=span
    ed=np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1);_,c=np.unique(ed,axis=0,return_counts=True)
    return v,f,{"vertices":len(v),"triangles":len(f),"boundary_edges":int((c==1).sum()),"nonmanifold_edges":int((c>2).sum()),"euler":len(v)-len(c)+len(f),"grid_half_width":span}
def slice_img(p,truth):
    q=np.linspace(-1.65,1.65,160);x,y=np.meshgrid(q,q);pts=np.stack([x,y,np.zeros_like(x)],-1).reshape(-1,3)
    a=(old.eval_program(p,pts)<0).reshape(160,160);b=(old.eval_program(truth,pts)<0).reshape(160,160)
    rgb=np.zeros((160,160,3),np.uint8);rgb[:]=[23,35,47];rgb[a&b]=[145,205,218];rgb[a&~b]=[230,111,75];rgb[b&~a]=[244,210,106]
    im=Image.fromarray(rgb);d=ImageDraw.Draw(im);l=int(round((1.65-LIMIT)/3.3*159));h=159-l;d.rectangle((l,l,h,h),outline="white");return im
def run(out):
    t=time.monotonic();out.mkdir(parents=True,exist_ok=False)
    regress=containment(REG,1.15)
    e,p=old.entry,old.primitive
    cutting=[e(p("box",(0,0,0),(1.5,1.5,1.5))),e(p("cylinder",(0,0,0),(.3,2.4)),"difference")]
    clipped=[e(p("sphere",(0,0,0),(1.4,))),e(p("box",(0,0,0),(1.4,1.4,1.4)),"intersection")]
    controls={"immutable_prior_offset_bore":{"source_artifact_sha256":PIN,"program":REG,"domain":regress},"protruding_subtractor":{"program":cutting,"domain":containment(cutting)},"clipped_large_root":{"program":clipped,"domain":containment(clipped)}}
    (out/"controls.json").write_text(json.dumps(controls,indent=2))
    assert not regress["interval_proven"] and not regress["sample_clear"]
    assert all(controls[n]["domain"]["interval_proven"] and controls[n]["domain"]["sample_clear"] for n in ("protruding_subtractor","clipped_large_root"))
    v,f,m=extended_mesh(REG,64);base.export(out/"immutable-offset-bore-rejected-64.obj",v,f)
    rng=np.random.default_rng(291129);tr=sampled(rng,7200,False);va=sampled(rng,12000,False);te=sampled(rng,40000,True)
    pool=prev.library();rows=[];tags=["reference","observed-score","topology-only","sample-gated","interval-gated","constrained"]
    canvas=Image.new("RGB",(160+180*len(tags),40+380*len(fixtures())),"#17232f");d=ImageDraw.Draw(canvas)
    d.text((8,8),"Actual 64-grid views + z=0 slice: cyan overlap / orange excess / yellow missing / white domain",fill="white")
    for i,(name,truth) in enumerate(fixtures().items()):
        y=old.eval_program(truth,tr)<0;yv=old.eval_program(truth,va)<0
        assert containment(truth)["interval_proven"]
        single=old.search(tr,y,pool,1,1);two=old.search(tr,y,pool,8,2);beam=old.search(tr,y,pool,8,3)
        progs={"single":single,"two":two,"beam":beam,"single-refine":old.refine(single,tr,y),"two-refine":old.refine(two,tr,y),"beam-refine":old.refine(beam,tr,y)}
        progs.update({k+"-constrained":constrained(v,tr,y) for k,v in (("single",single),("two",two),("beam",beam))})
        top=base.topology(truth)
        candidates={k:{"program":v,"validation":base.metrics(v,va,yv),"domain":containment(v),"topology":base.topology(v)} for k,v in progs.items()}
        def rank(k):return (candidates[k]["validation"]["iou"],-len(progs[k]),k)
        def pick(keys):return max(keys,key=rank) if keys else None
        free=[k for k in progs if not k.endswith("-constrained")]
        topok=[k for k in free if candidates[k]["topology"]==top]
        sampledok=[k for k in topok if candidates[k]["domain"]["sample_clear"]]
        intervalok=[k for k in sampledok if candidates[k]["domain"]["interval_proven"]]
        constr=[k for k in progs if candidates[k]["topology"]==top and candidates[k]["domain"]["interval_proven"] and candidates[k]["domain"]["sample_clear"]]
        selected={"observed-score":pick(free),"topology-only":pick(topok),"sample-gated":pick(sampledok),"interval-gated":pick(intervalok),"constrained":pick(constr)}
        frozen={"fixture":name,"reference_program":truth,"explicit_topology_oracle":top,"candidates":candidates,"choices":selected}
        fp=out/(name+"-frozen.json");fp.write_text(json.dumps(frozen,indent=2))
        # Never optimize or select using the test labels.
        yt=old.eval_program(truth,te)<0
        test={k:base.metrics(v,te,yt) for k,v in progs.items()}
        meshrows={}
        for j,tag in enumerate(tags):
            left=160+180*j;top_y=40+380*i;key=selected.get(tag)
            if tag!="reference" and key is None:
                d.text((left+8,top_y+75),"HELD - NO ELIGIBLE",fill="white");continue
            p=truth if tag=="reference" else progs[key];domain=containment(p)
            try:
                if domain["sample_clear"] and domain["interval_proven"]:v,f,m=base.mesh(p,64);v32,f32,m32=base.mesh(p,32)
                else:v,f,m=extended_mesh(p,64);v32,f32,m32=extended_mesh(p,32)
                base.export(out/f"{name}-{tag}-64.obj",v,f);base.export(out/f"{name}-{tag}-32.obj",v32,f32)
                canvas.paste(base.render(v,f,(.56,.34)),(left,top_y));canvas.paste(slice_img(p,truth),(left+10,top_y+172))
                meshrows[tag]={"grid64":m,"grid32":m32,"domain":domain}
            except (ValueError,AssertionError) as exc:
                meshrows[tag]={"status":"HELD_EMPTY_OR_MESH","error":str(exc),"domain":domain};canvas.paste(slice_img(p,truth),(left+10,top_y+172))
            score=1. if tag=="reference" else test[key]["iou"]
            d.text((left+5,top_y+334),tag+"\n"+("original" if key is None else key)+"\nIoU "+format(score,".4f"),fill="white")
        d.text((5,top_y+25),name+"\nnew fixture\ny>.18 hidden",fill="white")
        qualifications={}
        for tag,key in selected.items():
            m=meshrows.get(tag,{});clean=all(m.get("grid"+str(n),{}).get("boundary_edges")==0 and m.get("grid"+str(n),{}).get("nonmanifold_edges")==0 for n in (32,64))
            qualifications[tag]=bool(key is not None and candidates[key]["topology"]==top and candidates[key]["domain"]["interval_proven"] and candidates[key]["domain"]["sample_clear"] and clean and test[key]["iou"]>=.95)
        row={"fixture":name,"choices":selected,"test":test,"qualification":qualifications,"mesh":meshrows,"frozen_sha256":hashlib.sha256(fp.read_bytes()).hexdigest()}
        rows.append(row);(out/(name+"-result.json")).write_text(json.dumps(row,indent=2))
    canvas.save(out/"comparison.png")
    receipt={"schema":"oneirifact.inverse-domain/v1","scope":"original synthetic; supplied full-reference topology oracle; no native or real-scan qualification","baseline_archive_sha256":PIN,"seed":291129,"holdout":"y>.18","train":7200,"validation":12000,"test":40000,"known_domain":[-LIMIT,LIMIT],"constraint_margin":MARGIN,"pool":len(pool),"controls":controls,"regression_mesh":m if False else "immutable-offset-bore-rejected-64.obj","results":rows,"elapsed_s":time.monotonic()-t,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2))
    print("DOMAIN_RESULT",json.dumps({"elapsed_s":receipt["elapsed_s"],"peak_rss_kib":receipt["peak_rss_kib"],"results":[{"fixture":r["fixture"],"choices":r["choices"],"scores":{k:None if v is None else round(r["test"][v]["iou"],5) for k,v in r["choices"].items()},"qualification":r["qualification"]} for r in rows]}))
if __name__=="__main__":run(Path(sys.argv[1]))
