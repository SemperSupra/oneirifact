#!/usr/bin/env python3
"""Exact continuous-time AABB contact witness; not mesh/rig collision qualification."""
import argparse
import json
import random
from fractions import Fraction as F
from pathlib import Path

def box(lo, hi, velocity):
    if not all(a<b for a,b in zip(lo,hi)):
        raise ValueError("nonpositive extent")
    return tuple(lo),tuple(hi),tuple(velocity)

def inequalities(a,b):
    # Positive means strictly overlapping on that side of an axis.
    for k in range(3):
        yield F(a[1][k]-b[0][k]),F(a[2][k]-b[2][k])
        yield F(b[1][k]-a[0][k]),F(b[2][k]-a[2][k])

def clip(a,b,strict):
    lo,hi,li,ri=F(0),F(1),True,True
    for c,m in inequalities(a,b):
        if m==0:
            if c<0 or (strict and c==0):return None
            continue
        r=-c/m
        if m>0:
            if r>lo:lo,li=r,not strict
            elif r==lo:li=li and not strict
        else:
            if r<hi:hi,ri=r,not strict
            elif r==hi:ri=ri and not strict
        if lo>hi or (lo==hi and not (li and ri)):return None
    return lo,hi,li,ri

def contains(interval,t):
    if interval is None:return False
    lo,hi,li,ri=interval
    return (t>lo or (t==lo and li)) and (t<hi or (t==hi and ri))

def direct(a,b,t,strict):
    # Independent direct interval overlap test at a single time.
    extents=[]
    for k in range(3):
        alo,ahi=a[0][k]+t*a[2][k],a[1][k]+t*a[2][k]
        blo,bhi=b[0][k]+t*b[2][k],b[1][k]+t*b[2][k]
        extents.append(min(ahi,bhi)-max(alo,blo))
    return min(extents)>0 if strict else min(extents)>=0

def partition_points(a,b):
    # Independent event-partition oracle: enumerate all pairs of endpoints,
    # including same-side ordering changes, then test roots and midpoints.
    roots={F(0),F(1)}
    for k in range(3):
        speed=a[2][k]-b[2][k]
        if speed:
            for i in (0,1):
                for j in (0,1):
                    t=F(b[j][k]-a[i][k],speed)
                    if 0<t<1:roots.add(t)
    roots=sorted(roots)
    return roots+[(x+y)/2 for x,y in zip(roots,roots[1:])]

def serialize(interval):
    if interval is None:return None
    a,b,c,d=interval
    return {"start":str(a),"end":str(b),"start_included":c,"end_included":d}

def check(a,b):
    points=partition_points(a,b)
    for strict in (True,False):
        i=clip(a,b,strict)
        for t in points:
            if contains(i,t)!=direct(a,b,t,strict):
                raise AssertionError((a,b,strict,t,serialize(i)))
        if bool(i)!=any(direct(a,b,t,strict) for t in points):
            raise AssertionError("event existence mismatch")
    return clip(a,b,True),clip(a,b,False),len(points)

def fixed():
    def b(x0,x1,vx=0,y0=0,y1=1,vy=0):
        return box((x0,y0,0),(x1,y1,1),(vx,vy,0))
    return [
        ("transient_crossing",b(-5,-4,10),b(0,1), (F(2,5),F(3,5),False,False),(F(2,5),F(3,5),True,True)),
        ("stationary_gap",b(-3,-2),b(0,1),None,None),
        ("face_touch_only",b(-1,0),b(0,1),None,(F(0),F(1),True,True)),
        ("endpoint_touch",b(-3,-2,2),b(0,1),None,(F(1),F(1),True,True)),
        ("initial_penetration_resolves",b(0,2,-2),b(1,3),(F(0),F(1,2),True,False),(F(0),F(1,2),True,True)),
        ("co_moving_overlap",b(0,2,3),b(1,3,3),(F(0),F(1),True,True),(F(0),F(1),True,True)),
        ("single_instant_graze",b(-2,-1,2,0,1,2),b(0,1),None,(F(1,2),F(1,2),True,True)),
    ]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    cases=[]
    point_count=0
    for name,x,y,expected_strict,expected_closed in fixed():
        strict,closed,n=check(x,y)
        point_count+=n
        assert strict==expected_strict and closed==expected_closed,name
        frame_collision=any(direct(x,y,t,True) for t in (F(0),F(1)))
        cases.append({"id":name,"boxes":[x,y],"penetration":serialize(strict),
                      "intersection_or_touch":serialize(closed),
                      "endpoint_sample_detected_penetration":frame_collision})
    assert cases[0]["penetration"] is not None and not cases[0]["endpoint_sample_detected_penetration"]
    rng=random.Random(7361)
    def sample():
        lo=[rng.randint(-8,8) for _ in range(3)]
        return box(lo,[v+rng.randint(1,5) for v in lo],[rng.randint(-12,12) for _ in lo])
    for _ in range(2000):
        _,_,n=check(sample(),sample())
        point_count+=n
    result={"scope":"translation-only exact AABB, normalized time [0,1]; no mesh or anatomy claim",
            "authored_cases":cases,"authored_count":len(cases),"randomized_pairs":2000,
            "partition_points_checked_per_predicate":point_count,
            "oracle_disagreements":0,"endpoint_sampling_counterexample":True}
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k!="authored_cases"},sort_keys=True))

if __name__=="__main__":main()
