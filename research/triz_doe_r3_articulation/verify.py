"""Independent stdlib observations readback; use known manufactured solutions."""
import hashlib,json,math,os,collections
from pathlib import Path
P=Path("evidence")
def read(n):return json.loads((P/(n+".json")).read_text())
d=read("design");o=read("observations");r=read("receipt");assert r["source_sha"]==os.environ["SOURCE_REVISION"]
for f in ["design","observations"]:assert hashlib.sha256((P/(f+".json")).read_bytes()).hexdigest()==r[f+"_sha256"]
fs={f["id"]:f for f in d["cases"]};assert len(fs)==len(d["cases"]);assert len(o)==len(fs)*len(d["methods"]) and len({(x["case"],x["method"]) for x in o})==len(o)
tol=d["tolerance"];assert tol==1e-6
if r["cell"]=="graph":
    def target(n,q):
        if q%3==0:return [(.5+.03*q) if i==(q*17+3)%n else 0. for i in range(n)]
        if q%3==1:return [.15*math.sin((i+1)*(q+1)/n*math.pi)+.03*q for i in range(n)]
        return [((i*13+q*7)%29-14)/40 for i in range(n)]
    def apply(f,x):
        terms=[[a*v] for a,v in zip(f["anchor"],x)]
        for i,j,w in f["edges"]:
            z=w*(x[i]-x[j]);terms[i].append(z);terms[j].append(-z)
        return [math.fsum(t) for t in terms]
    total=passed=part=0;worst=0.
    for f in fs.values():assert (len(set(f["anchor"]))>1)==(f["anchor_mode"]=="varied")
    for row in o:
        f=fs[row["case"]];assert len(row["rows"])==12 and row["peak_process_rss_kib"]>0 and row["retained_array_bytes"]>0
        if row["method"]=="schur":
            # Independently reconstruct components after eliminating the declared separator.
            sep=set(f["separator"]);adj={i:set() for i in range(f["n"]) if i not in sep}
            for i,j,w in f["edges"]:
                if i in adj and j in adj:adj[i].add(j);adj[j].add(i)
            unseen=set(adj);sizes=[]
            while unseen:
                a=[unseen.pop()];count=0
                while a:
                    k=a.pop();count+=1
                    for v in adj[k]&unseen:unseen.remove(v);a.append(v)
                sizes.append(count)
            assert len(sep)==row["separator_dof"]>0 and sorted(sizes)==sorted(row["component_sizes"]) and len(sizes)>=2;part+=1
        else:assert row["separator_dof"]==0
        for v in row["rows"]:
            q=v["rhs"];x=v["vector"];n=f["n"];assert len(x)==n and all(map(math.isfinite,x))
            ref=target(n,q);b=apply(f,ref);a=apply(f,x);err=max(abs(u-w) for u,w in zip(x,ref));res=max(abs(u-w) for u,w in zip(a,b))
            assert abs(err-v["error"])<1e-10 and abs(res-v["residual"])<1e-8
            ok=err<=tol and res<=tol;assert ok==v["pass_gate"];passed+=ok;total+=1;worst=max(worst,err)
    neg=read("negative");assert hashlib.sha256((P/"negative.json").read_bytes()).hexdigest()==r["negative_sha256"];f=fs[neg["case"]]
    res=max(abs(a-b) for a,b in zip(apply(f,neg["vector"]),apply(f,target(f["n"],neg["rhs"]))))
    assert res>tol and abs(res-neg["global_residual"])<1e-8
    report=dict(rows=total,passed=passed,actual_partition_groups=part,worst_error=worst,negative_detected=True,scope="manufactured reference plus independent graph traversal/operator")
else:
    counts=collections.Counter();worst=0.
    for row in o:
        f=fs[row["case"]];mode=f["mode"];expected_rank=f["n"]-1
        assert row["rank"]==expected_rank
        if mode=="inconsistent":
            assert row["status"]=="INCONSISTENT" and row["pass_gate"] and abs(sum(f["d"][:-1])-f["d"][-1])>.019
        elif row["method"]=="direct_kkt" and mode=="redundant":assert row["status"]=="HELD_RANK_DEFICIENT" and not row["pass_gate"]
        else:
            assert row["status"]=="SOLVED";x=row["x"];lm=row["lam"];n=f["n"]
            cr=max(abs(math.fsum(c*v for c,v in zip(cc,x))-z) for cc,z in zip(f["C"],f["d"]))
            sr=max(abs(math.fsum([f["diag"][i]*x[i],-f["b"][i]]+[c[i]*l for c,l in zip(f["C"],lm)])) for i in range(n))
            err=max(abs(a-b) for a,b in zip(x,f["x_reference"]))
            assert abs(cr-row["constraint_residual"])<1e-8 and abs(sr-row["stationarity_residual"])<1e-8 and abs(err-row["error"])<1e-10
            assert row["pass_gate"]==(max(cr,sr,err)<=tol);worst=max(worst,err)
        counts[row["status"]]+=1
    report=dict(rows=len(o),status_counts=dict(counts),passed=sum(x["pass_gate"] for x in o),worst_solved_error=worst,scope="independent cycle consistency and stationarity/equality verification")
(P/"independent-verification.json").write_text(json.dumps(report,indent=2,sort_keys=True));print("INDEPENDENT",json.dumps(report,sort_keys=True))
