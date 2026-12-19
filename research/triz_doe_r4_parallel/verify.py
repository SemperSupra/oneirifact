import json,math,os,hashlib,itertools,collections
from pathlib import Path
P=Path("evidence");rd=lambda n:json.loads((P/(n+".json")).read_text());d,o,r=rd("design"),rd("observations"),rd("receipt");assert r["source_sha"]==os.environ["SOURCE_REVISION"]
for n in ["design","observations"]:assert hashlib.sha256((P/(n+".json")).read_bytes()).hexdigest()==r[n+"_sha256"]
fs={f["id"]:f for f in d["cases"]};assert len(fs)==10 and len(o)==80 and len({(x["case"],x["method"],x["rep"]) for x in o})==80
total=passed=part=over=0;worst=0.;by=collections.Counter()
for row in o:
    f=fs[row["case"]];sh=f["shape"];coords=list(itertools.product(*[range(x) for x in sh]));ix={c:i for i,c in enumerate(coords)};n=len(coords);edges=[]
    for i,c in enumerate(coords):
        for k in range(len(sh)):
            if c[k]+1<sh[k]:
                z=list(c);z[k]+=1;edges.append((i,ix[tuple(z)],(30. if f["strong"] else .3)*(.6+.1*((len(edges)*7+1)%9))))
    a=[.2+.13*((i*5+3)%11) for i in range(n)]
    def op(x):
        y=[v*w for v,w in zip(a,x)]
        for i,j,w in edges:v=w*(x[i]-x[j]);y[i]+=v;y[j]-=v
        return y
    if row["method"]!="full_sparse":
        sep={i for i,c in enumerate(coords) if c[0] in [sh[0]//4,sh[0]//2,3*sh[0]//4]}
        # Independent actual connected components after removing separator.
        adj={i:set() for i in range(n) if i not in sep}
        for i,j,w in edges:
            if i in adj and j in adj:adj[i].add(j);adj[j].add(i)
        unseen=set(adj);sizes=[]
        while unseen:
            stack=[unseen.pop()];count=0
            while stack:
                k=stack.pop();count+=1
                for v in adj[k]&unseen:unseen.remove(v);stack.append(v)
            sizes.append(count)
        assert len(sizes)==4 and sorted(sizes)==sorted(row["components"]) and len(sep)==row["separator_dof"]>0
        assert len(row["events"])==8 and {e["stage"] for e in row["events"]}=={"factor","interior_solve"}
        part+=1
    else:assert row["separator_dof"]==0 and not row["events"]
    overlap=any(a["stage"]==b["stage"] and a["thread"]!=b["thread"] and min(a["end"],b["end"])>max(a["start"],b["start"]) for a,b in itertools.combinations(row["events"],2));over+=overlap;by[(row["method"],"overlap")]+=overlap
    if row["method"] in ["full_sparse","schur1"]:assert not overlap
    assert len(row["rows"])==12 and row["peak_rss_kib"]>0
    for v in row["rows"]:
        k=v["rhs"];x=v["vector"];ref=[.2*math.sin((i+1)*(k+1)/n*math.pi)+.01*k if k%2 else ((i*13+k*7)%29-14)/40 for i in range(n)]
        assert len(x)==n and all(map(math.isfinite,x));err=max(abs(a-b) for a,b in zip(x,ref));res=max(abs(a-b) for a,b in zip(op(x),op(ref)))
        assert abs(err-v["error"])<1e-10 and abs(res-v["residual"])<1e-8
        ok=err<=1e-6 and res<=1e-6;assert ok==v["passed"];total+=1;passed+=ok;worst=max(worst,err);by[(row["method"],"pass")]+=ok
for s in r["summary"]:assert s["passed"]==by[(s["method"],"pass")] and s["observed_thread_overlap_groups"]==by[(s["method"],"overlap")]
report=dict(rows=total,passed=passed,actual_partition_groups=part,thread_overlap_groups=over,max_error=worst,scope="independent grid operator, components and recorded thread interval verification")
(P/"independent-verification.json").write_text(json.dumps(report,sort_keys=True));print("INDEPENDENT",json.dumps(report,sort_keys=True))
