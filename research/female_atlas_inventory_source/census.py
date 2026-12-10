#!/usr/bin/env python3
"""Pinned public atlas source census; no anatomical matching or raw-data export."""
import argparse, collections, copy, hashlib, io, json, re, unicodedata, urllib.request, zipfile
from pathlib import Path, PurePosixPath

BASE="0efd5aaa9ca570eda1ef16967b9bdd41cbeb4af5"
PACK_URL="https://github.com/SemperSupra/oneirifact/releases/download/anatomy-display-r257-v4/anatomy-display-r257-v4.zip"
TAX_URL="https://raw.githubusercontent.com/SemperSupra/oneirifact/"+BASE+"/site/human/anatomy-taxonomy.json"
PACK_SHA="98c4a5345b07733d1d54da4bc3ce9f937cdcb4e5b37d4e1cb6c8549f2ed2db7d"
TAX_BLOB="9890886ea5b445d007527ec4fce6326fd0b76392"
CAT_SHA="8e0399d46622e83cd93297c74c85bb580ebbba0ce0ed92521e3e80af6896f95e"
INV_SHA="d4e10c1e6cb0e8bf4896a6870f9a3f05c5e148a9793af748fd213db784865269"
def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def blob(b): return hashlib.sha1(("blob %d\0"%len(b)).encode()+b).hexdigest()
def fetch(url,cap):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Oneirifact-public-source-census/1"}),timeout=45) as r: b=r.read(cap+1)
    require(len(b)<=cap,"download cap")
    return b
def norm(s): return " ".join(unicodedata.normalize("NFKC",s).casefold().split())
def namespace(s):
    if s.startswith("VH_F_"): return "VH_F"
    if s.startswith("Allen_"): return "Allen"
    return "OTHER"
def side_status(s):
    t=re.findall(r"[a-z0-9]+",norm(s))
    sides={"left" if x=="left" else "right" for x in t if x in {"left","right"}}
    # Single-character suffix is explicit only in the documented name namespaces.
    if namespace(s)!="OTHER" and t and t[-1] in {"l","r"}:
        sides.add("left" if t[-1]=="l" else "right")
    return "CONFLICT" if len(sides)>1 else next(iter(sides)).upper() if sides else "UNMARKED"
def counter(xs): return dict(sorted(collections.Counter(xs).items()))
def census(rows,rule):
    require(isinstance(rows,list) and len(rows)==rule["source_nodes"],"source count")
    ids={}
    for x in rows:
        require(isinstance(x,dict) and isinstance(x.get("id"),str) and x["id"] and x["id"] not in ids,"duplicate or missing occurrence")
        require(isinstance(x.get("category"),str) and x["category"],"missing category")
        require(isinstance(x.get("names"),list) and x["names"] and all(isinstance(n,str) and norm(n) for n in x["names"]),"missing alias")
        ids[x["id"]]=x
    excluded=rule["excluded_from_adult_motion"]
    require(len(set(excluded))==len(excluded) and set(excluded)<=ids.keys(),"invalid exclusion identity")
    corrections=rule.get("corrections",{})
    for k,c in corrections.items():
        require(k in ids and ids[k]["category"]==c["source_category"] and ids[k]["names"]==c["source_names"],"correction source mismatch")
    raw=counter(x["category"] for x in rows)
    primary=counter(corrections.get(x["id"],{}).get("primary_system",x["category"]) for x in rows)
    require(raw==rule["source_category_counts"] and primary==rule["primary_category_counts"],"category census mismatch")
    adult=[x for x in rows if x["id"] not in set(excluded)]
    require(len(adult)==rule["adult_motion_source_nodes"],"adult count")
    def occurrence_ns(x):
        k={namespace(n) for n in x["names"]}
        return next(iter(k)) if len(k)==1 else "MIXED"
    def occurrence_side(x):
        k={side_status(n) for n in x["names"]}
        if "CONFLICT" in k or {"LEFT","RIGHT"}<=k: return "CONFLICT"
        k.discard("UNMARKED")
        return next(iter(k)) if k else "UNMARKED"
    ontology_fields=("fma","fma_id","uberon","uberon_id","ontology","ontology_id","ontology_ids","ontology_uri","ontology_terms","asctb_id","concept_id","concepts","iri")
    fields=counter(k for x in adult for k,v in x.items() if v is not None)
    ns=counter(occurrence_ns(x) for x in adult); sides=counter(occurrence_side(x) for x in adult)
    by_system={}
    for system in sorted(set(corrections.get(x["id"],{}).get("primary_system",x["category"]) for x in adult)):
        group=[x for x in adult if corrections.get(x["id"],{}).get("primary_system",x["category"])==system]
        by_system[system]={"count":len(group),"namespace":counter(occurrence_ns(x) for x in group),"explicit_name_side":counter(occurrence_side(x) for x in group)}
    require(sum(ns.values())==sum(sides.values())==len(adult)==sum(x["count"] for x in by_system.values()),"incomplete partition")
    return {"source_count":len(rows),"adult_count":len(adult),"excluded_count":len(excluded),"corrections":len(corrections),"raw_systems":raw,"primary_systems":primary,"adult_namespace":ns,"adult_explicit_name_side":sides,"adult_by_system":by_system,"adult_field_presence":fields,"ontology_field_presence":{k:fields.get(k,0) for k in ontology_fields},"ontology_authority":"UNQUALIFIED; names/field presence are not ontology identity","accepted_mappings":0}
def selftest():
    rows=[{"id":"a","names":["VH_F_femur_L"],"category":"skeletal"},{"id":"b","names":["VH_F_right_femur"],"category":"other"},{"id":"c","names":["VH_F_amnion"],"category":"pregnancy_reference"}]
    rule={"source_nodes":3,"adult_motion_source_nodes":2,"excluded_from_adult_motion":["c"],"corrections":{"b":{"source_category":"other","source_names":["VH_F_right_femur"],"primary_system":"skeletal"}},"source_category_counts":{"skeletal":1,"other":1,"pregnancy_reference":1},"primary_category_counts":{"skeletal":2,"pregnancy_reference":1}}
    a=census(rows,rule)
    require(a==census(list(reversed(rows)),rule) and a["adult_explicit_name_side"]=={"LEFT":1,"RIGHT":1},"positive/reversal")
    require(side_status("VH_F_left_femur_R")=="CONFLICT" and namespace("OTHER_femur_L")=="OTHER" and side_status("OTHER_femur_L")=="UNMARKED" and side_status("VH_F_femur")=="UNMARKED","namespace/side controls")
    tests=[]
    r=copy.deepcopy(rows);r[1]["id"]="a";tests.append((r,rule))
    r=copy.deepcopy(rows);r[0]["names"]=[];tests.append((r,rule))
    r=copy.deepcopy(rows);r[1]["names"]=["changed"];tests.append((r,rule))
    q=copy.deepcopy(rule);q["excluded_from_adult_motion"]=["absent"];tests.append((rows,q))
    q=copy.deepcopy(rule);q["primary_category_counts"]={"skeletal":3};tests.append((rows,q))
    for r,q in tests:
        try: census(r,q)
        except ValueError: continue
        raise AssertionError("negative accepted")
    return {"positive_reversal":1,"side_namespace":4,"expected_rejections":len(tests)}
def main(out):
    controls=selftest(); tb=fetch(TAX_URL,3<<20); pb=fetch(PACK_URL,40<<20)
    require(blob(tb)==TAX_BLOB and sha(pb)==PACK_SHA and len(pb)==32366323,"pinned source mismatch")
    tax=json.loads(tb); rule=tax["datasets"]["female"]
    require(tax["source_catalog_sha256"]==CAT_SHA and rule["inventory_sha256"]==INV_SHA,"taxonomy pin")
    with zipfile.ZipFile(io.BytesIO(pb)) as z:
        infos=z.infolist()
        names=[i.filename for i in infos]
        require(len(infos)==81 and len(set(names))==81 and "pack-manifest.json" in names and sum(i.file_size for i in infos)<=72<<20,"archive census or size")
        require(z.getinfo("pack-manifest.json").file_size<=1<<20,"manifest size")
        raw_manifest=z.read("pack-manifest.json"); manifest=json.loads(raw_manifest)
        require(manifest["schema"]=="oneirifact.browser-display-pack/v1","manifest schema")
        entries={x["name"]:{"bytes":x["bytes"],"sha256":x["sha256"]} for x in manifest["files"]}
        canonical=json.dumps({"schema":"oneirifact.browser-display-pack/v1","files":[{"name":n,**entries[n]} for n in sorted(entries)]},sort_keys=True,separators=(",",":")).encode()+b"\n"
        require(len(manifest["files"])==len(entries)==80 and set(entries)==set(names)-{"pack-manifest.json"} and canonical==raw_manifest,"manifest census or canonical bytes")
        require(sum(x["bytes"] for x in entries.values())==68131788,"release lock asset byte census")
        for n,x in entries.items():
            b=z.read(n)
            require(len(b)==x["bytes"] and sha(b)==x["sha256"],"manifest asset digest")
        require(z.testzip() is None,"archive CRC")
        def member(name,digest):
            m=[i for i in infos if PurePosixPath(i.filename).name==name]
            require(len(m)==1 and 0<m[0].file_size<=3<<20,"member identity/size")
            b=z.read(m[0]);require(sha(b)==digest,"member digest")
            return json.loads(b)
        catalog=member("catalog.json",CAT_SHA); rows=member("female-inventory.json",INV_SHA)
    require(catalog["schema"]=="oneirifact.reference-viewer/v1","catalog schema")
    female=[d for d in catalog["datasets"] if d["id"]=="female"]
    require(len(female)==1 and PurePosixPath(female[0]["inventory"]).name=="female-inventory.json","catalog identity")
    result=census(rows,rule)
    require(result==census(list(reversed(rows)),rule),"reversal drift")
    require((result["source_count"],result["adult_count"],result["excluded_count"])==(956,948,8),"exact adult cohort")
    # Key presence only. Do not copy upstream datasets, names, provenance text, or geometry into output.
    result.update({"scope":"PINNED_SOURCE_CENSUS_ONLY; NO ONTOLOGY MATCH, REGISTRATION, OR PRODUCT ACCEPTANCE","pins":{"pack_sha256":PACK_SHA,"pack_bytes":len(pb),"catalog_sha256":CAT_SHA,"inventory_sha256":INV_SHA,"taxonomy_blob":TAX_BLOB,"atlas_revision":BASE},"controls":controls,"order_reversal":"PASS","archive_crc_members":len(infos),"manifest_assets_verified":len(entries),"catalog_female_keys":sorted(female[0]),"catalog_provenance_fields":sorted(k for k in female[0] if any(word in k.lower() for word in ("source","license","rights","provenance","attribution","citation"))),"rights_scope":"Existing public display source only; no new derivative or redistribution grant"})
    out.mkdir(parents=True,exist_ok=True)
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test: print(json.dumps(selftest(),sort_keys=True))
    elif a.out: main(a.out)
    else: p.error("choose --self-test or --out")
