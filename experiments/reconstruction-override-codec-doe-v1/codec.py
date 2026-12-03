#!/usr/bin/env python3
"""DOE-ENC-01: lossless variant recipe transport, fixed semantics and bounded decoders."""
import argparse,copy,hashlib,itertools,json,math,statistics,struct,sys,time,zipfile,zlib,io
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"reconstruction-parameter-equivalence-v1"))
import experiment as pe
m=pe.m;p=m.p
PINS={61937:(15709774514,2215537,"329fbf3b071ff25e535ec96bdb8dfa24a644cb27fe338678c8a44ec8de9df5e2"),34321:(15708484821,2237151,"2fda98299096ae5c437c3cb4483c5f27d72577273d4501a351845ceb1cab08e2")}
HEAD="45707c4f164356ea47b5c3edee9b6f2dda4ff4c5"
SCHEMA="oneirifact.public-rdte.approximate-variant-assembly/v1"
SEM="approximate family; absolute instance radii override; not exact identity"
LIMIT=2*1024*1024
MAGIC=b"OIV1"
def sha(b):return hashlib.sha256(b).hexdigest()
def raw(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def write(path,d):path.write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n")
def require(x,msg):
    if not x:raise ValueError(msg)
def pairs(rows):
    d={}
    for k,v in rows:
        require(k not in d,"duplicate key");d[k]=v
    return d
def loads(b):
    require(isinstance(b,bytes) and 0<len(b)<=LIMIT,"invalid payload size")
    return json.loads(b,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("nonfinite")))
def scalar(x):
    return type(x) in (float,int) and math.isfinite(x) and abs(x)<=1e5
def vector(x,n,positive=False):
    return isinstance(x,list) and len(x)==n and all(scalar(v) and (not positive or v>0) for v in x)
def valid_id(x):return isinstance(x,str) and 0<len(x)<=64 and all(c.isascii() and (c.isalnum() or c in "_-") for c in x)
def validate(d):
    require(isinstance(d,dict) and set(d)=={"schema","definitions","instances","unknown_hidden_geometry","not_native_graph","definition_semantics"},"schema fields")
    require(d["schema"]==SCHEMA and d["definition_semantics"]==SEM and d["unknown_hidden_geometry"] is True and d["not_native_graph"] is True,"schema semantics")
    defs=d["definitions"];inst=d["instances"]
    require(isinstance(defs,list) and isinstance(inst,list) and 0<len(defs)<=1024 and 0<len(inst)<=1024,"count bounds")
    ids=set()
    for q in defs:
        require(isinstance(q,dict) and set(q)=={"id","radii","power"},"definition fields")
        require(valid_id(q["id"]) and q["id"] not in ids and vector(q["radii"],3,True) and scalar(q["power"]) and 2<=q["power"]<=4,"definition value")
        ids.add(q["id"])
    seen=set()
    for q in inst:
        require(isinstance(q,dict) and set(q) in ({"id","definition","center","basis"},{"id","definition","center","basis","radii_override"}),"instance fields")
        require(valid_id(q["id"]) and q["id"] not in seen and q["definition"] in ids and vector(q["center"],3),"instance value")
        require(isinstance(q["basis"],list) and len(q["basis"])==3 and all(vector(r,3) for r in q["basis"]),"basis shape")
        R=np.asarray(q["basis"],float);require(np.allclose(R.T@R,np.eye(3),atol=1e-6) and np.linalg.det(R)>.999,"basis")
        require("radii_override" not in q or vector(q["radii_override"],3,True),"override")
        seen.add(q["id"])
    return d
def encode_json(d):return raw(validate(d))
def decode_json(b):return validate(loads(b))
def compact(d):
    validate(d);ix={q["id"]:i for i,q in enumerate(d["definitions"])}
    defs=[[q["id"],q["radii"],q["power"]] for q in d["definitions"]]
    rows=[]
    for q in d["instances"]:
        r=[q["id"],ix[q["definition"]],q["center"],q["basis"]]
        if "radii_override" in q:r.append(q["radii_override"])
        rows.append(r)
    return raw({"v":1,"d":defs,"i":rows})
def expand(b):
    x=loads(b);require(isinstance(x,dict) and set(x)=={"v","d","i"} and type(x["v"]) is int and x["v"]==1,"codec version")
    require(isinstance(x["d"],list) and isinstance(x["i"],list) and 0<len(x["d"])<=1024 and 0<len(x["i"])<=1024,"row counts")
    defs=[];inst=[]
    for r in x["d"]:
        require(isinstance(r,list) and len(r)==3,"definition row")
        defs.append({"id":r[0],"radii":r[1],"power":r[2]})
    for r in x["i"]:
        require(isinstance(r,list) and len(r) in (4,5) and type(r[1]) is int and 0<=r[1]<len(defs),"instance row")
        q={"id":r[0],"definition":defs[r[1]]["id"],"center":r[2],"basis":r[3]}
        if len(r)==5:q["radii_override"]=r[4]
        inst.append(q)
    return validate({"schema":SCHEMA,"definitions":defs,"instances":inst,"unknown_hidden_geometry":True,"not_native_graph":True,"definition_semantics":SEM})
def frame(b):
    require(0<len(b)<=LIMIT,"frame payload")
    return MAGIC+struct.pack(">I",len(b))+hashlib.sha256(b).digest()+zlib.compress(b,9)
def unframe(b):
    require(isinstance(b,bytes) and 41<=len(b)<=LIMIT+65536 and b[:4]==MAGIC,"frame header")
    n=struct.unpack_from(">I",b,4)[0];require(0<n<=LIMIT,"frame declared length")
    z=zlib.decompressobj()
    try:out=z.decompress(b[40:],n+1)
    except zlib.error as e:raise ValueError("invalid deflate") from e
    require(len(out)==n and z.eof and not z.unconsumed_tail and not z.unused_data,"frame length/trailing bytes")
    require(hashlib.sha256(out).digest()==b[8:40],"frame digest")
    return out
CODECS={"canonical":(encode_json,decode_json),"row_json":(compact,expand),"canonical_deflate":(lambda d:frame(encode_json(d)),lambda b:decode_json(unframe(b))),"row_deflate":(lambda d:frame(compact(d)),lambda b:expand(unframe(b)))}
def check_reject(fn,x):
    try:fn(x)
    except (ValueError,TypeError,KeyError,OverflowError,UnicodeDecodeError):return
    raise AssertionError("malformed input admitted")
def controls(d):
    b=compact(d);x=loads(b);bad=copy.deepcopy(x);bad["v"]=2;check_reject(expand,raw(bad))
    bad=copy.deepcopy(x);bad["i"][0][1]=len(x["d"]);check_reject(expand,raw(bad))
    bad=copy.deepcopy(x);bad["i"].append(bad["i"][0]);check_reject(expand,raw(bad))
    bad=copy.deepcopy(x);bad["d"][0][1][0]=0;check_reject(expand,raw(bad))
    bad=copy.deepcopy(x);bad["i"][0][3][0][0]=99;check_reject(expand,raw(bad))
    check_reject(expand,b'{"v":1,"v":1,"d":[],"i":[]}')
    check_reject(expand,b'{"v":NaN,"d":[],"i":[]}')
    f=frame(b)
    for q in (f[:-1],f+b"x",f[:8]+bytes([f[8]^1])+f[9:],MAGIC+struct.pack(">I",LIMIT+1)+f[8:]):check_reject(unframe,q)
    # Explicit override equal to default MUST remain explicit, not collapse into inheritance.
    q=copy.deepcopy(d);x=q["instances"][0];x["radii_override"]=copy.deepcopy(next(r for r in q["definitions"] if r["id"]==x["definition"])["radii"])
    for enc,dec in CODECS.values():assert raw(dec(enc(q)))==raw(q) and "radii_override" in dec(enc(q))["instances"][0]
    return {"malformed_controls":11,"explicit_equal_override_retained":True}
def timing(fn,x,n=7):
    times=[]
    for _ in range(3):
        start=time.perf_counter_ns()
        for i in range(n):fn(x)
        times.append((time.perf_counter_ns()-start)/n)
    return float(statistics.median(times)/1000.)
def measure(d,mesh_digest=None,edit_digest=None):
    canonical=encode_json(d);rows={}
    for tag,(enc,dec) in CODECS.items():
        b=enc(d);q=dec(b);assert raw(q)==canonical and enc(q)==b
        if mesh_digest is not None:
            v,f=pe.compile_variant(q);assert sha(p.glb(v,f))==mesh_digest
            edited=copy.deepcopy(q);edited["instances"][0]["radii_override"][0]*=1.1
            v,f=pe.compile_variant(edited);assert sha(p.glb(v,f))==edit_digest
        rows[tag]={"bytes":len(b),"sha256":sha(b),"encode_us":timing(enc,d),"decode_us":timing(dec,b),"exact_canonical_replay":True,"mesh_and_local_edit_exact":mesh_digest is not None}
    return rows
def stress_recipe(d,n,density,seed):
    rng=np.random.default_rng(seed);r=copy.deepcopy(d);r["instances"]=[]
    order=rng.permutation(n);over=set(order[:int(n*density)].tolist())
    for i in range(n):
        q=copy.deepcopy(d["instances"][i%len(d["instances"])]);q["id"]="i"+str(i)
        q["center"]=[q["center"][0]+(i//6)*.5,*q["center"][1:]]
        if i not in over:q.pop("radii_override",None)
        r["instances"].append(q)
    assert sum("radii_override" in q for q in r["instances"])==int(n*density)
    return validate(r)
def main():
    a=argparse.ArgumentParser();a.add_argument("--seed",type=int,choices=list(PINS),required=True);a.add_argument("--archive",type=Path,required=True);a.add_argument("--out",type=Path,required=True);a=a.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    assert p.blob(Path(pe.__file__).read_bytes())=="b836ab1a9357176977c8eb8f7bd40490a4b9bb9f"
    aid,size,digest=PINS[a.seed];b=a.archive.read_bytes();assert len(b)==size and sha(b)==digest
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        assert len(z.infolist())<=500 and sum(i.file_size for i in z.infolist())<=64_000_000 and z.testzip() is None
        assert z.read("source-commit.txt").decode().strip()==HEAD
        names=sorted(n for n in z.namelist() if n.endswith("/variant-recipe.json"));assert len(names)==12
        originals=[]
        for name in names:
            prefix=name.removesuffix("variant-recipe.json");frozen=z.read(prefix+"frozen.json");r=json.loads(z.read(prefix+"report.json"));assert sha(frozen)==r["freeze_sha256"]
            rr=json.loads(frozen)["recipes"]["variant"];rb=z.read(name);gb=z.read(prefix+"variant-candidate.glb");eb=z.read(prefix+"edited-example.glb")
            assert sha(rb)==rr["recipe_sha256"] and sha(gb)==rr["glb_sha256"]
            d=decode_json(rb);assert raw(d)==rb
            rows=measure(d,sha(gb),sha(eb));originals.append({"cell":prefix.rstrip("/"),"recipe_sha256":sha(rb),"mesh_sha256":sha(gb),"edit_sha256":sha(eb),"codecs":rows})
        base=decode_json(z.read(names[0]));ctrl=controls(base)
    factors={"instances":[6,24,96],"override_density":[0.,.5,1.]};design=list(itertools.product(*factors.values()));order=np.random.default_rng(a.seed+7).permutation(len(design))
    write(a.out/"design.json",{"design":"3x3 factorial transport stress, randomized order per archive block; four paired codecs; exact prior recipe replay separate","seed":a.seed,"factors":factors,"order":[list(design[i]) for i in order],"primary":"canonical semantic bytes and effective geometry/edit replay exact; serialized byte size","secondary":"median encode/decode microseconds on hosted CPU, not cross-host performance guarantee","bounds":{"payload_bytes":LIMIT,"instances":1024,"definitions":1024}})
    stress=[]
    for i in order:
        n,density=design[i];d=stress_recipe(base,n,density,a.seed+int(i))
        stress.append({"instances":n,"override_density":density,"recipe_sha256":sha(raw(d)),"codecs":measure(d)})
    def summary(rows):
        return {k:{field:float(np.mean([r["codecs"][k][field] for r in rows])) for field in ("bytes","encode_us","decode_us")} for k in CODECS}
    report={"seed":a.seed,"source_sha256":sha(Path(__file__).read_bytes()),"archive_id":aid,"archive_sha256":digest,"controls":ctrl,"original_count":len(originals),"stress_count":len(stress),"original_means":summary(originals),"stress_means":summary(stress),"originals":originals,"stress":stress,"scope":"Lossless transport for exact experimental schema, no native graph, authored identity or compression across other schema families."}
    write(a.out/"report.json",report);print(json.dumps({k:v for k,v in report.items() if k not in ("originals","stress")},sort_keys=True),flush=True)
if __name__=="__main__":main()
