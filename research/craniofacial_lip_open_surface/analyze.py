import csv,json,math,pathlib
base=pathlib.Path('audit-evidence');p=base/'BadinJawTongueFaceDemo'
def read(n):
    with (p/(n+'.tsv')).open() as f:return list(csv.DictReader(f,delimiter='\t'))
cases,elems,meshes,pairs=map(read,['cases','elements','mesh','pairs'])
assert [c['case'] for c in cases]==['rest','active','disabled']
summary=[];source={}
for c in cases:
    k=c['case'];e=[x for x in elems if x['case']==k];m=[x for x in meshes if x['case']==k];r=[x for x in pairs if x['case']==k]
    frames=sorted({int(x['frame']) for x in e})
    assert frames==list(range(len(frames))) and frames and len(m)==2*len(frames) and len(r)==len(frames)
    assert sum(int(x['nonpositive_points']) for x in e)==int(c['nonpositive_points'])
    assert abs(min(float(x['min_detF']) for x in e)-float(c['min_detF']))<1e-9
    for f in frames:
        z=[x for x in e if int(x['frame'])==f]
        assert len(z)==3 and sum(int(x['elements']) for x in z)==7082 and sum(int(x['integration_points']) for x in z)==56020
        assert all(float(x['max_relative_native_det_error'])<1e-6 for x in z)
    for x in m:
        v,f,ed=[int(x[n]) for n in ('vertices','faces','edges')]
        assert (v,f)==({'upper':(258,448),'lower':(274,479)}[x['mesh']])
        assert v-ed+f==int(x['euler'])
        assert int(x['boundary_components'])==int(x['boundary_loops'])+int(x['nonloop_boundary_components'])
        assert all(math.isfinite(float(x[n])) and float(x[n])>=0 for n in ('min_triangle_area','total_surface_area','boundary_length'))
        sig=tuple(x[n] for n in ('vertices','faces','edges','boundary_edges','nonmanifold_edges','winding_conflicts','duplicate_faces','components','isolated_vertices','boundary_components','boundary_loops','nonloop_boundary_components','bad_vertex_links','euler'))
        if x['mesh'] in source:assert source[x['mesh']]==sig
        else:source[x['mesh']]=sig
        if int(x['nonmanifold_edges'])==0:assert 3*f==2*ed-int(x['boundary_edges'])
    for x in r:
        n=int(x['triangle_pairs'])
        assert n==448*479 and n==sum(int(x[a]) for a in ('aabb_disjoint_pairs','strict_transverse_pairs','unresolved_box_overlap_pairs'))
        assert 0<=int(x['native_handlers'])<=1 and int(x['native_triangle_intersections'])>=-1
        if k=='disabled':assert int(x['native_handlers'])==int(x['native_in_contact'])==int(x['native_contact_records'])==0
    if c['status']=='POSITIVE_SAMPLED_COMPLETED':assert len(frames)==5 and int(c['nonpositive_points'])==0 and float(c['min_detF'])>0
    summary.append({**c,'frames':len(frames),'observations':56020*len(frames),'mesh_first':[x for x in m if int(x['frame'])==0],'pair_samples':r})
report={'scope':'ACTUAL_OPEN_LIP_SURFACE_TOPOLOGY_AND_STRICT_TRANSVERSE_WITNESS','status':'SCOPED_TOPOLOGY_DIAGNOSTIC' if all(c['status']=='POSITIVE_SAMPLED_COMPLETED' for c in summary) else 'HELD_INCOMPLETE','cases':summary,'limits':['Strict transverse pairs are positive open-surface crossing witnesses only. Remaining AABB overlaps unresolved, not proven contact or separation.','Native area/forces, solid penetration, continuous collision and clinical contact not qualified. No raw donor geometry, topology arrays or coordinates exported.']}
(base/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
print('OPEN_SURFACE_AUDIT '+json.dumps(report,sort_keys=True))
