#!/usr/bin/env python3
"""Independent stdlib evidence checks. Historical regressions, not validation of a new policy."""
import argparse, csv, hashlib, io, json, math, pathlib, struct, zipfile
from collections import Counter

SEARCH = {
    15694848075: (2173136, "18f6834918e90dab90b50caf57e8e0dc2a695baf234c81a11f78d1f815bd7c87", "library"),
    15694396959: (183526, "0a1fd72cda748e339a5b68028146b0d7d61d1f869157d1449b20ccfc25c0008c", "carve"),
    15694384644: (2365975, "a78d3802cf22f91c31dc0bfa4061781ce8402f85243681c678d38e1631215b7e", "library"),
    15693618341: (160565, "1b9d6f93eec2b34a6b81515733d54af8a9ef82652d3ef09bef557c245209ffff", "carve"),
}
RISK = {
    15689723081: (199508, "b3f1ae8454fbee2e4aa0da64a0c45c9bd536174fd0349374de2db8b8169864c4", 1301),
    15689678121: (228917, "5ce9b366a548352da52ab9810459bb04b896db21bce037363dbbba03f9ceacb9", 1049),
}
SEARCH_HEAD = "9cc0c28066d6926d3147cd454ef5ffeb9198f7a9"
RISK_HEAD = "ae2d7b5893595e0afd5ee038f0e49bf2248fbe91"
def sha(b):
    return hashlib.sha256(b).hexdigest()

def verified_zip(path, spec, head):
    raw = path.read_bytes()
    assert len(raw) == spec[0] and sha(raw) == spec[1], "archive identity mismatch"
    z = zipfile.ZipFile(io.BytesIO(raw))
    infos = z.infolist()
    assert 0 < len(infos) <= 500 and sum(i.file_size for i in infos) <= 64_000_000
    assert len({i.filename for i in infos}) == len(infos)
    for i in infos:
        q = pathlib.PurePosixPath(i.filename)
        assert not q.is_absolute() and ".." not in q.parts and "\\" not in i.filename
        assert i.file_size <= 16_000_000
    assert z.testzip() is None
    assert z.read("source-commit.txt").decode().strip() == head
    return z

def finite_number(x):
    return isinstance(x, (float, int)) and not isinstance(x,bool) and math.isfinite(x)

def checked_unit(x):
    assert finite_number(x) and 0 <= x <= 1
    return float(x)

def glb_arrays(raw):
    assert len(raw) >= 28
    magic, version, n = struct.unpack_from("<4sII", raw)
    assert magic == b"glTF" and version == 2 and n == len(raw)
    jlen, jtyp = struct.unpack_from("<I4s", raw, 12)
    assert jtyp == b"JSON" and jlen % 4 == 0 and 20 + jlen + 8 <= n
    doc = json.loads(raw[20:20+jlen])
    blen, btyp = struct.unpack_from("<I4s", raw, 20+jlen)
    assert btyp == b"BIN\0" and blen % 4 == 0 and 28+jlen+blen == n
    buf = raw[28+jlen:]
    assert len(doc["buffers"]) == 1 and "uri" not in doc["buffers"][0]
    assert 0 <= blen-doc["buffers"][0]["byteLength"] <= 3
    assert len(doc["meshes"]) == 1 and len(doc["meshes"][0]["primitives"]) == 1
    prim = doc["meshes"][0]["primitives"][0]
    assert prim.get("mode",4) == 4
    def acc(i, kind, components, formats):
        a=doc["accessors"][i]; v=doc["bufferViews"][a["bufferView"]]
        assert a["type"]==kind and a["componentType"] in formats
        assert not a.get("sparse") and v["buffer"]==0 and 0<a["count"]<=2_000_000
        fmt="<"+formats[a["componentType"]]*components
        width=struct.calcsize(fmt); stride=v.get("byteStride",width)
        start=v.get("byteOffset",0)+a.get("byteOffset",0)
        end=start+(a["count"]-1)*stride+width
        assert stride>=width and start>=v.get("byteOffset",0) and end<=v.get("byteOffset",0)+v["byteLength"]<=len(buf)
        return [struct.unpack_from(fmt,buf,start+k*stride) for k in range(a["count"])]
    verts=acc(prim["attributes"]["POSITION"],"VEC3",3,{5126:"f"})
    ix=[r[0] for r in acc(prim["indices"],"SCALAR",1,{5121:"B",5123:"H",5125:"I"})]
    assert all(all(math.isfinite(v) for v in x) for x in verts)
    assert len(ix)%3==0 and min(ix)>=0 and max(ix)<len(verts)
    return verts,ix

def geometry(raw):
    verts,ix=glb_arrays(raw)
    # Numeric weld diagnostic only: rounded 7 decimals in normalized units.
    # This can also merge distinct coincident part boundaries; no repair performed.
    weld={}; ids=[]
    for p in verts:
        key=tuple(round(v,7) for v in p)
        if key not in weld: weld[key]=len(weld)
        ids.append(weld[key])
    raw_edges=Counter(); weld_edges=Counter(); collapsed=deg=0; face_n=len(ix)//3
    for i in range(0,len(ix),3):
        a,b,c=ix[i:i+3]; pa,pb,pc=verts[a],verts[b],verts[c]
        u=[pb[k]-pa[k] for k in range(3)];v=[pc[k]-pa[k] for k in range(3)]
        cr=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        if sum(x*x for x in cr)<=1e-24: deg+=1
        for x,y in ((a,b),(b,c),(c,a)): raw_edges[tuple(sorted((x,y)))]+=1
        wa,wb,wc=(ids[k] for k in (a,b,c))
        if len({wa,wb,wc})<3: collapsed+=1; continue
        for x,y in ((wa,wb),(wb,wc),(wc,wa)): weld_edges[tuple(sorted((x,y)))]+=1
    return {"vertices":len(verts),"triangles":face_n,"zero_or_near_zero_area_faces":deg,
            "weld_collapsed_faces":collapsed,"weld_duplicate_vertices":len(verts)-len(weld),
            "raw_boundary_edges":sum(n==1 for n in raw_edges.values()),
            "raw_nonmanifold_edges":sum(n>2 for n in raw_edges.values()),
            "weld_boundary_edges":sum(n==1 for n in weld_edges.values()),
            "weld_nonmanifold_edges":sum(n>2 for n in weld_edges.values())}

def check_basis(part):
    assert part["kind"] in ("box","superellipsoid")
    assert len(part["center"])==len(part["radii"])==3
    assert all(finite_number(x) for x in part["center"]+part["radii"])
    assert min(part["radii"])>0
    R=part["basis"]
    assert len(R)==3 and all(len(r)==3 and all(finite_number(x) for x in r) for r in R)
    for i in range(3):
        for j in range(3):
            assert abs(sum(R[k][i]*R[k][j] for k in range(3))-(i==j))<1e-6
    det=R[0][0]*(R[1][1]*R[2][2]-R[1][2]*R[2][1])-R[0][1]*(R[1][0]*R[2][2]-R[1][2]*R[2][0])+R[0][2]*(R[1][0]*R[2][1]-R[1][1]*R[2][0])
    assert abs(det-1)<1e-6 and 2<=part["power"]<=4

def aggregate_held(h):
    rows=h["views"]
    assert len(rows)==4
    avg=sum(checked_unit(r["silhouette_iou"]) for r in rows)/4
    assert abs(avg-h["mean_held_silhouette_iou"])<1e-9
    d=[r["overlap_depth_mae_normalized_units"] for r in rows if r["overlap_depth_mae_normalized_units"] is not None]
    assert all(finite_number(x) and x>=0 for x in d)
    dep=sum(d)/len(d) if d else None
    assert (dep is None and h["mean_overlap_depth_mae_normalized_units"] is None) or abs(dep-h["mean_overlap_depth_mae_normalized_units"])<1e-9
    return avg,dep

def dominance(rows, axes):
    def vals(row): return [row[a]*sgn for a,sgn in axes]
    def dominates(a,b):
        x,y=vals(a),vals(b)
        return all(i<=j for i,j in zip(x,y)) and any(i<j for i,j in zip(x,y))
    return sorted(r["tag"] for r in rows if not any(dominates(q,r) for q in rows if q is not r))

def audit_search(root):
    rows=[]; baselines={}; archive_receipts=[]
    for aid,spec in SEARCH.items():
        z=verified_zip(root/(str(aid)+".zip"),spec,SEARCH_HEAD)
        reports=sorted(n for n in z.namelist() if n.endswith("/report.json"))
        assert len(reports)==2
        for name in reports:
            prefix=name.removesuffix("report.json")
            r=json.loads(z.read(name))
            assert r["algorithm"]==spec[2] and all(r["gates"].values())
            b,_=aggregate_held(r["original_baseline"])
            subject=r["subject"]
            assert prefix==subject+"/"
            if subject in baselines: assert abs(baselines[subject]-b)<1e-9
            baselines[subject]=b
            frozen_raw=z.read(prefix+"frozen-candidates.json")
            assert sha(frozen_raw)==r["freeze_sha256"]
            frozen=json.loads(frozen_raw)
            assert set(frozen)==set(r["results"])
            for tag,f in sorted(frozen.items()):
                rr=r["results"][tag]
                assert all(rr[k]==v for k,v in f.items())
                recipe=z.read(prefix+tag+"-recipe.json");raw=z.read(prefix+tag+"-candidate.glb")
                assert sha(recipe)==f["recipe_sha256"] and len(recipe)==f["recipe_bytes"] and sha(raw)==f["candidate_sha256"]
                obj=json.loads(recipe); parts=obj["parts"]
                assert obj["unknown_hidden_geometry"] and obj["not_native_graph"] and len(parts)==f["parts"]>0
                budget=int(tag.split("-")[1])
                assert len(parts)<=budget
                for part in parts: check_basis(part)
                g=geometry(raw)
                obs=rr["observed"];held,depth=aggregate_held(rr["held"])
                assert g["triangles"]==obs["triangles"] and obs["parts"]==len(parts)
                assert finite_number(obs["objective"]) and obs["objective"]>=0
                rows.append({"subject":subject,"tag":tag,"parts":len(parts),"nominal_budget":budget,
                    "held_iou":held,"held_depth_mae":depth,"baseline_iou":b,"delta_iou":held-b,
                    "observed_loss":obs["objective"],"observed_iou":checked_unit(obs["silhouette_iou"]),
                    "recipe_bytes":len(recipe),"glb_bytes":len(raw),**g})
            edit=z.read(prefix+"edited-example.glb")
            tag="mixed-32-rewrite" if spec[2]=="library" else "carve-32"
            assert sha(edit)!=frozen[tag]["candidate_sha256"];geometry(edit)
        archive_receipts.append({"artifact_id":aid,"sha256":spec[1],"bytes":spec[0],"zip_entries":len(z.namelist())})
    assert len(baselines)==4 and len(rows)==52
    summary={}
    for subject,b in sorted(baselines.items()):
        r=[x for x in rows if x["subject"]==subject]
        assert len({x["tag"] for x in r})==13
        best=max(r,key=lambda x:(x["held_iou"],-x["parts"],x["tag"]))
        best32=max((x for x in r if x["parts"]<=32),key=lambda x:(x["held_iou"],-x["parts"],x["tag"]))
        # Held-view Pareto curves are descriptive only; never choose a promotion on this reused test.
        summary[subject]={"baseline_iou":b,"best_historical":best,"best_at_most_32_parts":best32,
            "historical_iou_part_pareto":dominance(r,[("held_iou",-1),("parts",1)]),
            "observation_loss_part_bytes_pareto":dominance(r,[("observed_loss",1),("parts",1),("recipe_bytes",1)]),
            "historical_candidates_above_0_80":sum(x["held_iou"]>=.80 for x in r),
            "candidates_with_degenerate_faces":sum(x["zero_or_near_zero_area_faces"]>0 for x in r)}
    return {"scope":"Independent historical aggregate and GLB structure audit; not rerender, fresh holdout, native graph, watertightness or physical quality claim.",
        "archive_receipts":archive_receipts,"candidate_count":len(rows),"subjects":summary,
        "candidates_with_degenerate_faces":sum(x["zero_or_near_zero_area_faces"]>0 for x in rows),
        "rows":rows}

def one_sided_binomial_upper(k,n,alpha=.05):
    # Clopper-Pearson one-sided bound under independent Bernoulli assumptions.
    if n==0: return None
    if k==n: return 1.0
    lo,hi=0.,1.
    for _ in range(70):
        p=(lo+hi)/2
        cdf=sum(math.comb(n,i)*p**i*(1-p)**(n-i) for i in range(k+1))
        if cdf>alpha: lo=p
        else: hi=p
    return (lo+hi)/2

def decision(row,policy):
    h=row["hybrid"]
    return bool(policy is not None and h["selected"] is not None
        and h["distinct_equal_residual_volumes_found"]==1
        and h["coverage"]>=policy["min_coverage"]
        and h["normalized_observed_residual"]<=policy["max_residual"])

def risk_summary(rows,policy,target):
    accepted=[r for r in rows if decision(r,policy)]
    bad=[r for r in accepted if checked_unit(r["metrics"]["hybrid"]["iou"])<target]
    groups={tuple(r["group"]) for r in accepted}; badg={tuple(r["group"]) for r in bad}
    return {"cases":len(rows),"accepted":len(accepted),"below_target":len(bad),
        "accepted_groups":len(groups),"groups_with_any_failure":len(badg),
        "empirical_risk":len(bad)/len(accepted) if accepted else None,
        "group_any_failure_rate":len(badg)/len(groups) if groups else None,
        "illustrative_group_upper_95":one_sided_binomial_upper(len(badg),len(groups)),
        "illustrative_row_upper_95":one_sided_binomial_upper(len(bad),len(accepted))}

def audit_risk(root):
    results={}; pooled={c:Counter() for c in ("all","complete","partial","severe")}; receipts=[]
    for aid,spec in RISK.items():
        z=verified_zip(root/(str(aid)+".zip"),spec,RISK_HEAD)
        report=json.loads(z.read("report.json"))
        frozen=z.read("frozen-proposals.json")
        assert sha(frozen)==report["frozen_proposals_sha256"]
        proposals=json.loads(frozen)
        policy_record=json.loads(z.read("frozen-policy.json"))
        policy=policy_record["policy"]; target=policy_record["target_iou"]
        assert policy==report["policy"] and target==.90
        scored={s:json.loads(z.read("scored-"+s+".json")) for s in ("calibration","test")}
        for s,rows in scored.items():
            assert len(rows)==len(proposals[s])==96
            assert len({(r["id"],r["condition"]) for r in rows})==96
            assert [{k:v for k,v in r.items() if k not in ("target","group","metrics")} for r in rows]==proposals[s]
            assert all(r["hybrid"]["hidden_geometry_status"]=="UNKNOWN" for r in rows)
        assert not {tuple(r["group"]) for r in scored["calibration"]}&{tuple(r["group"]) for r in scored["test"]}
        by={}
        for condition in pooled:
            rows=[r for r in scored["test"] if condition=="all" or r["condition"]==condition]
            m=risk_summary(rows,policy,target)
            producer=report["test_metrics"][condition]["selective"]
            for k in ("cases","accepted","below_target","accepted_groups","empirical_risk"): assert m[k]==producer[k]
            by[condition]=m
            for k in ("cases","accepted","below_target"): pooled[condition][k]+=m[k]
        results[str(spec[2])]={"policy":policy,"test":by}
        receipts.append({"artifact_id":aid,"sha256":spec[1],"bytes":spec[0],"zip_entries":len(z.namelist())})
    assert sum(x["test"]["all"]["accepted"] for x in results.values())==93
    assert pooled["severe"]["accepted"]==12 and pooled["severe"]["below_target"]==4
    for v in pooled.values():
        v["empirical_risk"]=v["below_target"]/v["accepted"] if v["accepted"] else None
    return {"scope":"Historical frozen-policy audit; no tuning, independent new observations or population risk guarantee. Bounds are illustrative only: selection, within-group correlation and reuse violate naive row independence; even groups are not necessarily random independent draws. Never pool seeds as independent replicates.",
            "archive_receipts":receipts,"seeds":results,"pooled_descriptive":{k:dict(v) for k,v in pooled.items()},
            "severe_disposition":"HELD; operational default abstain pending independently qualified evidence"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--mode",choices=("search","risk"),required=True)
    p.add_argument("--archives",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
    # Analytic controls for the confidence routine and fail-closed unit parsing.
    assert abs(one_sided_binomial_upper(0,20)-(1-.05**(1/20)))<1e-12
    assert one_sided_binomial_upper(20,20)==1 and one_sided_binomial_upper(0,0) is None
    assert dominance([{"tag":"a","p":1,"q":2},{"tag":"b","p":2,"q":2}],[("p",1),("q",1)])==["a"]
    r=audit_search(a.archives) if a.mode=="search" else audit_risk(a.archives)
    a.out.mkdir(parents=True,exist_ok=True)
    r["audit_source_sha256"]=sha(pathlib.Path(__file__).read_bytes())
    (a.out/"report.json").write_text(json.dumps(r,indent=2,sort_keys=True,allow_nan=False)+"\n")
    if a.mode=="search":
        with (a.out/"candidates.csv").open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(r["rows"][0]));w.writeheader();w.writerows(r["rows"])
        print(json.dumps({k:v for k,v in r.items() if k!="rows"},sort_keys=True),flush=True)
    else: print(json.dumps(r,sort_keys=True),flush=True)

if __name__=="__main__": main()
