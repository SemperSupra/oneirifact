#!/usr/bin/env python3
"""Read-only lexical correspondence screen; no anatomical identity acceptance."""
import argparse, collections, hashlib, io, json, os, re, unicodedata, urllib.request, zipfile
from pathlib import Path

DONOR_REV = "320805e06aee51e2e6f6b22533eb2a59d43f2d4d"
ATLAS_REV = "0efd5aaa9ca570eda1ef16967b9bdd41cbeb4af5"
DONOR_BLOB = "4c44735860291cf97f02bef1ec3c55773d0e6f6a"
TAX_BLOB = "9890886ea5b445d007527ec4fce6326fd0b76392"
PACK_SHA = "98c4a5345b07733d1d54da4bc3ce9f937cdcb4e5b37d4e1cb6c8549f2ed2db7d"
RAW = "https://raw.githubusercontent.com/"
PACK = "https://github.com/SemperSupra/oneirifact/releases/download/anatomy-display-r257-v4/anatomy-display-r257-v4.zip"
LIMIT = 3 << 20

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(b): return hashlib.sha256(b).hexdigest()
def blob(b): return hashlib.sha1(("blob %d\0" % len(b)).encode() + b).hexdigest()
def canonical(x): return " ".join(unicodedata.normalize("NFKC", x).casefold().split())
def key(x, arm):
    n = canonical(x)
    return n if arm == "exact" else " ".join(sorted(re.findall(r"\w+|[^\w\s]", n)))
def sides(x):
    return set(re.findall(r"\b(?:left|right)\b", canonical(x)))
def download(url, limit):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent":"Oneirifact-public-research/1"}), timeout=45) as r:
        data = r.read(limit + 1)
    require(len(data) <= limit, "download limit")
    return data

def donor_rows(rows):
    require(isinstance(rows,list) and rows, "donor inventory absent")
    seen=set()
    for r in rows:
        require(isinstance(r,dict) and isinstance(r.get("name"),str) and bool(canonical(r["name"])), "bad donor name")
        n=canonical(r["name"])
        require(n not in seen, "duplicate donor occurrence name")
        seen.add(n)
        require(r.get("side") in {"left","right","midline"}, "invalid donor side")
        require(r.get("source") in {"BodyParts3D","Z-Anatomy"}, "invalid source")
        require(r.get("layer") in {"skeleton","deep muscles","superficial muscles"}, "invalid donor layer")
        require("fma" not in r or (isinstance(r["fma"],str) and re.fullmatch(r"FMA[0-9]+",r["fma"])), "invalid concept")
    return rows

def allowed(r):
    if r["layer"]!="skeleton": return {"muscular","connective"}
    return {"bone":{"skeletal"},"cartilage":{"skeletal","connective"},"tooth":{"digestive","skeletal","sensory"},"eye":{"sensory"}}.get(r.get("tissue"),set())

def atlas_rows(rows, rule):
    require(isinstance(rows,list) and len(rows)==rule["source_nodes"], "atlas census mismatch")
    by={}
    for r in rows:
        require(isinstance(r,dict) and isinstance(r.get("id"),str) and bool(r["id"]) and r["id"] not in by,"invalid/duplicate atlas occurrence")
        require(isinstance(r.get("names"),list) and r["names"] and all(isinstance(x,str) and bool(canonical(x)) for x in r["names"]),"invalid alias inventory")
        require(isinstance(r.get("category"),str),"invalid category")
        by[r["id"]]=r
    corrections=rule.get("corrections",{})
    for i,c in corrections.items():
        require(i in by and by[i]["category"]==c["source_category"] and by[i]["names"]==c["source_names"],"correction identity mismatch")
    excluded=set(rule.get("excluded_from_adult_motion",[]))
    require(excluded<=by.keys(),"unknown excluded ID")
    out={}
    for i,r in by.items():
        if i not in excluded:
            out[i]={"names":r["names"],"category":corrections.get(i,{}).get("primary_system",r["category"])}
    require(len(out)==rule["adult_motion_source_nodes"],"adult atlas census mismatch")
    return out

def screen(donor, atlas, arm):
    fma=collections.Counter(r.get("fma") for r in donor if r.get("fma"))
    ix=collections.defaultdict(set)
    for i,r in atlas.items():
        for n in r["names"]: ix[key(n,arm)].add(i)
    result=[]
    for r in donor:
        raw=ix[key(r["name"],arm)]
        wanted={r["side"]} if r["side"]!="midline" else set()
        side_ok={i for i in raw if set().union(*(sides(n) for n in atlas[i]["names"]))==wanted}
        good={i for i in side_ok if atlas[i]["category"] in allowed(r)}
        if sides(r["name"])!=wanted: status="HOLD_DONOR_SIDE_CONFLICT"
        elif not r.get("fma"): status="HOLD_UNTAGGED"
        elif fma[r["fma"]]>1: status="HOLD_MULTIPART_CONCEPT"
        elif not raw: status="NO_LEXICAL_CANDIDATE"
        elif not side_ok: status="HOLD_SIDE"
        elif not good: status="HOLD_SYSTEM"
        elif len(good)>1: status="HOLD_AMBIGUOUS"
        else: status="UNIQUE_LEXICAL_CANDIDATE_ONLY"
        result.append((r["name"],status,sorted(raw),sorted(good)))
    # Repeated target use is a separate explicit hold; one name is not an ontology mapping.
    used=collections.Counter(t[3][0] for t in result if t[1]=="UNIQUE_LEXICAL_CANDIDATE_ONLY")
    return [(n,"HOLD_TARGET_REUSE" if s=="UNIQUE_LEXICAL_CANDIDATE_ONLY" and used[g[0]]>1 else s,raw,g) for n,s,raw,g in result]

def report(rows):
    counts=dict(sorted(collections.Counter(r[1] for r in rows).items()))
    require(sum(counts.values())==len(rows),"incomplete partition")
    return {"rows":len(rows),"classification":counts,"candidate_rows_digest":sha(json.dumps(sorted(rows),ensure_ascii=False,separators=(",",":")).encode()),"accepted_anatomical_mappings":0}

def self_test():
    def d(name,fma="FMA1",side="left",layer="skeleton",tissue="bone"):
        r=dict(name=name,side=side,source="BodyParts3D",layer=layer,tissue=tissue)
        if fma is not None:r["fma"]=fma
        return r
    def a(names,category="skeletal"):return dict(names=names,category=category)
    def one(ds,atlas,expected,arm="exact"):
        actual=[x[1] for x in screen(donor_rows(ds),atlas,arm)]
        require(actual==expected,repr((actual,expected)))
    U="UNIQUE_LEXICAL_CANDIDATE_ONLY"
    one([d("Left femur")],{"a":a(["left femur"])},[U])
    one([d("Left femur")],{"a":a(["left femur","right femur"])},["HOLD_SIDE"])
    one([d("Left femur")],{"a":a(["left femur"],"vascular")},["HOLD_SYSTEM"])
    one([d("Left femur")],{"a":a(["left femur"]),"b":a(["left femur"])},["HOLD_AMBIGUOUS"])
    one([d("Left femur",None)],{"a":a(["left femur"])},["HOLD_UNTAGGED"])
    one([d("Left femur"),d("Left femur (2)")],{"a":a(["left femur"])},["HOLD_MULTIPART_CONCEPT"]*2)
    one([d("Left femur")],{"a":a(["right femur"])},["NO_LEXICAL_CANDIDATE"])
    one([d("Left femur")],{"a":a(["femur left"])},["NO_LEXICAL_CANDIDATE"])
    one([d("Left femur")],{"a":a(["femur left"])},[U],"token_order")
    one([d("Left femur"),d("Left thigh bone","FMA2")],{"a":a(["left femur","left thigh bone"])},["HOLD_TARGET_REUSE"]*2)
    one([d("Right femur")],{"a":a(["right femur"])},["HOLD_DONOR_SIDE_CONFLICT"])
    neg=0
    for ds in ([d("Left femur",side="invalid")],[d("Left femur"),d("Left femur","FMA2")],[d("Left femur","invalid")]):
        try:donor_rows(ds)
        except ValueError:neg+=1
    require(neg==3,"negative admission regression")
    print("14 synthetic controls PASS")

def main(out):
    self_test()
    db=download(RAW+"Charleeh/ecorche/"+DONOR_REV+"/model/ecorche.structures.json",LIMIT)
    tb=download(RAW+"SemperSupra/oneirifact/"+ATLAS_REV+"/site/human/anatomy-taxonomy.json",LIMIT)
    pack=download(PACK,40<<20)
    require(blob(db)==DONOR_BLOB and blob(tb)==TAX_BLOB and sha(pack)==PACK_SHA,"source pin mismatch")
    donor=donor_rows(json.loads(db)); tax=json.loads(tb)
    require(len(donor)==634,"unexpected donor count")
    result={"scope":"LEXICAL_CANDIDATES_ONLY_NOT_ANATOMICAL_CORRESPONDENCE","pins":{"donor_revision":DONOR_REV,"donor_blob":DONOR_BLOB,"donor_sha256":sha(db),"taxonomy_blob":TAX_BLOB,"atlas_revision":ATLAS_REV,"pack_sha256":PACK_SHA},"source_count":len(donor),"datasets":{}}
    with zipfile.ZipFile(io.BytesIO(pack)) as z:
        jsons=[i for i in z.infolist() if i.filename.endswith(".json") and 0<i.file_size<=LIMIT]
        require(len(jsons)<=200,"archive JSON census cap")
        data=[(i.filename,z.read(i)) for i in jsons]
        for ds,rule in sorted(tax["datasets"].items()):
            matches=[b for _,b in data if sha(b)==rule["inventory_sha256"]]
            require(len(matches)==1,"inventory hash missing or nonunique: "+ds)
            atlas=atlas_rows(json.loads(matches[0]),rule)
            arms={}
            for arm in ("exact","token_order"):
                a=screen(donor,atlas,arm); b=screen(list(reversed(donor)),dict(reversed(list(atlas.items()))),arm)
                require(report(a)==report(b),"order-dependent classification")
                arms[arm]=report(a)
            result["datasets"][ds]={"inventory_sha256":rule["inventory_sha256"],"adult_source_count":len(atlas),"arms":arms}
    result["limitations"]=["No ontology equivalence, geometry, registration, anatomical coverage delta, physiology, or product acceptance.","Only aggregate counts and digest of ephemeral candidate matrix are retained; no source mesh or per-occurrence catalog redistributed."]
    out.mkdir(parents=True,exist_ok=True)
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);args=p.parse_args()
    if args.self_test:self_test()
    elif args.out:main(args.out)
    else:p.error("choose --self-test or --out")
