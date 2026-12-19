"""Original voxel-lumen analytic oracle. No anatomical reconstruction claim."""
import itertools,json,pathlib,sys,random,collections,math
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
N=12; dirs=((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1))
def nbr(p):
    for d in dirs:yield tuple(x+y for x,y in zip(p,d))
def bfs(cells):
    todo=set(cells);groups=[]
    while todo:
        q=[todo.pop()];c=set(q)
        for p in q:
            for n in nbr(p):
                if n in todo:todo.remove(n);q.append(n);c.add(n)
        groups.append(c)
    return {frozenset(c) for c in groups}
def union(cells):
    # Independent ordered scan with disjoint-set equivalence.
    parents={}
    def root(a):
        while parents[a]!=a:a=parents[a]
        return a
    for p in sorted(cells):
        parents[p]=p
        for axis in range(3):
            q=list(p);q[axis]-=1;q=tuple(q)
            if q in parents:parents[root(q)]=root(p)
    g=collections.defaultdict(set)
    for p in parents:g[root(p)].add(p)
    return {frozenset(c) for c in g.values()}
def fixture(w,branch,closure,leak=False,uncertain=False):
    main={(x,y,z) for x in range(N) for y in range(3,3+w) for z in range(3,3+w) if not(closure and x==5)}
    side={(x,y,z) for x in (7,8) for y in range(3+w,N) for z in range(3,3+w)} if branch else set()
    gap={(2,y,3) for y in range(3)} if leak else set()
    cells=main|side|gap
    expected=(N-int(closure))*w*w+(2*(N-3-w)*w if branch else 0)+(3 if leak else 0)
    assert len(cells)==expected
    groups=bfs(cells);assert groups==union(cells)
    assert len(groups)==1+int(closure)
    def ports(c):
        return sorted(k for k,test in [
          ('inlet',lambda x,y,z:x==0 and 3<=y<3+w and 3<=z<3+w),
          ('mouth',lambda x,y,z:x==N-1 and 3<=y<3+w and 3<=z<3+w),
          ('nasal_branch',lambda x,y,z:y==N-1 and x in (7,8) and 3<=z<3+w),
        ] if any(test(*p) for p in c))
    portsets=sorted(ports(c) for c in groups)
    exp=[['inlet'],sorted(['mouth']+(['nasal_branch'] if branch else []))] if closure else [sorted(['inlet','mouth']+(['nasal_branch'] if branch else []))]
    assert portsets==sorted(exp)
    areas=[]
    for x in range(N):
        a=sum(p[0]==x and 3<=p[1]<3+w for p in cells)
        assert a==(0 if closure and x==5 else w*w)
        areas.append(a)
    exterior={(x,y,z) for x,y,z in cells if any(i in (0,N-1) for i in (x,y,z))}
    unexpected={p for p in exterior if p[1]==0 or p[2] in (0,N-1)}
    assert bool(unexpected)==leak
    status='HELD_UNCERTAIN_BOUNDARY' if uncertain else 'HELD_UNEXPECTED_EXTERIOR' if unexpected else 'SCOPED_EXACT_SYNTHETIC_LUMEN'
    return {'width_cells':w,'branch':branch,'closure':closure,'leak':leak,'unknown_boundary':uncertain,'volume_cells':len(cells),'expected_volume_cells':expected,'component_port_sets':portsets,'main_section_cells':areas,'unexpected_boundary_voxels':len(unexpected),'status':status}
design=list(itertools.product((2,4),(False,True),(False,True)));random.Random(24288).shuffle(design)
rows=[fixture(*x) for x in design]+[fixture(*design[0]),fixture(*design[-1]),fixture(2,True,False,True),fixture(4,False,False,False,True)]
assert rows[0]==rows[8] and rows[7]==rows[9]
assert rows[-2]['status']=='HELD_UNEXPECTED_EXTERIOR' and rows[-1]['status']=='HELD_UNCERTAIN_BOUNDARY'
r={'scope':'SYNTHETIC_GRID_TOPOLOGY_ONLY','seed':24288,'cells':rows,'limits':['Rectilinear known void voxels, not automatic extraction from tissue triangles, continuous geometry, contact or anatomical cavity.','BFS and disjoint set agree on same discrete input; input truth is authored and independently counted. Unknown boundary remains held.']}
(out/'receipt.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps({'scope':r['scope'],'cells':len(rows),'eligible':sum(x['status'].startswith('SCOPED') for x in rows),'held':[x['status'] for x in rows if x['status'].startswith('HELD')],'volume_range':[min(x['volume_cells'] for x in rows),max(x['volume_cells'] for x in rows)]}))
