#!/usr/bin/env python3
"""Independent synthetic holdout critic for frozen public R291 inverse candidate."""
import argparse, copy, importlib, json, math, os, random, sys
from pathlib import Path

PIN = "2c7f8bde27e24bd9b565b60af8bdc46f76f777ad"
CASES = ("permutation", "noise", "occlusion", "tilt", "scale", "ambiguity", "invalid")

def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")

def fixture(name, old):
    if name in ("permutation", "noise", "occlusion", "scale"):
        points, truth = old.fixture("transfer")
        if name == "permutation":
            random.Random(9202).shuffle(points)
        if name == "noise":
            rng = random.Random(9203)
            points = [[x+rng.uniform(-.002,.002) for x in p] for p in points]
        if name == "occlusion":
            points = [p for p in points if p[1] <= 1.0]
        if name == "scale":
            truth = [(k,[1.4*x for x in c],1.4*r,1.4*h) for k,c,r,h in truth]
            points = [p for i,(k,c,r,h) in enumerate(truth)
                      for p in old.cloud(k,c,r,h,911+i)]
            random.Random(9205).shuffle(points)
        return points, truth
    if name == "tilt":
        center = [-1.0,.5,0.]
        theta = math.radians(65)
        a,b = math.cos(theta), math.sin(theta)
        raw = old.cloud("cylinder",center,.33,1.05,9206)
        points = [[center[0]+a*(p[0]-center[0])+b*(p[2]-center[2]),
                   p[1], center[2]-b*(p[0]-center[0])+a*(p[2]-center[2])]
                  for p in raw]
        random.Random(9206).shuffle(points)
        return points, [("tilted-cylinder",center,.33,1.05)]
    if name == "ambiguity":
        near,_ = old.fixture("bridge")
        ring,_ = old.fixture("negative")
        points = list(near) + [[p[0]+3.,p[1],p[2]] for p in ring]
        random.Random(9207).shuffle(points)
        return points, [("near-touching-spheres",[0,0,0],.32,.64),
                        ("ring",[3.,0,0],.48,.14)]
    raise ValueError("unknown case")

def custody(result, n):
    owned = list(result["unknown_ids"])
    for c in result["instances"]:
        groups = [c[k] for k in ("fit_ids","validation_ids","reclaimed_ids")]
        if any(set(groups[i]) & set(groups[j]) for i in range(3) for j in range(i+1,3)):
            raise AssertionError("overlapping point custody")
        owned.extend(x for g in groups for x in g)
    if sorted(owned) != list(range(n)):
        raise AssertionError("unaccounted or duplicated points")

def invalid(mod, library):
    p = [0.,0.,0.]
    cases = [("empty",[]),("nonfinite",[[0.,0.,float("nan")]]),
             ("bool",[[0.,0.,True]]),("overflow",[[101.,0.,0.]]),
             ("wrong_width",[[0.,0.]]),("aliased",[p,p])]
    rows = []
    for name,points in cases:
        try: mod.discover(points,library)
        except (ValueError,TypeError,AssertionError) as exc:
            rows.append({"case":name,"rejected":True,"reason":type(exc).__name__})
        else: rows.append({"case":name,"rejected":False})
    return rows

def main(case, candidate, out):
    out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(candidate.resolve()))
    refine = importlib.import_module("refine")
    old = refine.old
    train,_ = old.fixture("train")
    library = refine.library_from(train)
    assert len(library)==2 and {v["family"] for v in library}=={"sphere","cylinder"}
    save(out/"library.json",library)
    report = {"schema":"oneirifact.inverse-holdout-critic/v1","case":case,
              "pinned_candidate_head":PIN,"runner_head":os.environ.get("GITHUB_SHA","local"),
              "library_sha256":old.digest(library),"native":"NOT_RUN",
              "real_observations":"NOT_RUN","solid_admission":False,
              "product_acceptance":False}
    if case=="invalid":
        report["tests"]=invalid(refine,library)
        report["status"]="NEGATIVE_CONTROLS_PASS" if all(x["rejected"] for x in report["tests"]) else "NEGATIVE_CONTROLS_RED"
        save(out/"receipt.json",report)
        (out/"comparison.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="550" height="70"><text x="10" y="35">Invalid source controls: receipt.json</text></svg>\n')
        print(json.dumps(report,sort_keys=True))
        if report["status"].endswith("RED"): raise AssertionError("invalid input admitted")
        return
    points,truth = fixture(case,old)
    snapshot = copy.deepcopy(points)
    source_sha = old.digest(points)
    save(out/"observations.json",points)
    try:
        result = refine.discover(points,library)
        error = None
    except (ValueError,AssertionError) as exc:
        result,error = None,type(exc).__name__+": "+str(exc)
    if old.digest(points)!=source_sha or snapshot!=points:
        raise AssertionError("candidate modified frozen source")
    if result is not None:
        assert result["source_sha256"]==source_sha
        assert result["solid_admission"] is False and result["native"]=="NOT_RUN"
        custody(result,len(points))
    save(out/"frozen.json",result)
    frozen = json.loads((out/"frozen.json").read_text())
    assert old.digest(frozen)==old.digest(result)
    # No synthetic reference consulted until after frozen candidate readback.
    save(out/"reference-after-freeze.json",
         [{"family":k,"center":c,"radius":r,"height":h} for k,c,r,h in truth])
    found = [] if result is None else result["instances"]
    errors = []
    for entry in found:
        g = entry["geometry"]
        k,c,r,h = min(truth,key=lambda t:math.dist(t[1],g["center"]))
        errors.append({"family_match":k==g["family"],
                       "center_m":round(math.dist(c,g["center"]),7),
                       "radius_m":round(abs(r-g["radius"]),7),
                       "extent_m":round(abs(h-g["height"]),7)})
    unknown = len(points) if result is None else len(result["unknown_ids"])
    report.update({"source_sha256":source_sha,"frozen_sha256":old.digest(result),
                   "points":len(points),"accepted":len(found),"unknown":unknown,
                   "reused":sum(x["reuse"] is not None for x in found),
                   "reference_errors":errors,"candidate_exception":error,
                   "truth_access":"POST_FROZEN_PROPOSAL_ONLY"})
    if case in ("tilt","ambiguity"):
        report["status"]="FAIL_CLOSED_ABSTAIN" if not found else "UNSUPPORTED_ACCEPTED_HOLD"
    else:
        okay=(len(found)==len(truth) and unknown==0 and all(
             e["family_match"] and e["center_m"]<.06 and e["radius_m"]<.04
             and e["extent_m"]<.06 for e in errors))
        report["status"]="SYNTHETIC_HOLDOUT_PASS" if okay else "SYNTHETIC_HOLDOUT_HELD"
    save(out/"receipt.json",report)
    (out/"comparison.svg").write_text(
       refine.preview(points,result) if result is not None else
       '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="80"><text x="12" y="35">Candidate exception: see receipt.json</text></svg>\n')
    print(json.dumps(report,sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--case",choices=CASES,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    main(a.case,a.candidate,a.out)
