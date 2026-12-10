import json,sys,pathlib,collections
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());parts=r['parts'];assert len(parts)==3
assert r['controls']['tetra']['closed_oriented_vertex_manifold']
assert r['controls']['bow_tie']['closed_edge_candidate'] and not r['controls']['bow_tie']['closed_oriented_vertex_manifold']
summary=[];total=0
for part in parts:
 for f in part['frames']:
  c=f['components'];total+=len(c);seen=set()
  for x in c:
   assert not seen.intersection(x['source_faces']);seen.update(x['source_faces'])
   assert x['euler_characteristic']==x['used_canonical_vertices']-x['edges']+x['faces']
   assert sum(x['link_component_histogram'].values())==x['used_canonical_vertices']
   assert x['closed_edge_candidate']==(not any(x[k] for k in ('edge_boundary','edge_nonmanifold','winding_conflicts','duplicate_faces','degenerate_faces')))
   assert x['closed_oriented_vertex_manifold']==(x['closed_edge_candidate'] and not x['bad_vertex_links'])
   if x['closed_oriented_vertex_manifold']:assert x['euler_characteristic']<=2 and x['euler_characteristic']%2==0
   s=x['self_screen'];assert len(s['witnesses'])<=s['crossings']
   assert all(set(w['source_triangles'])<=set(x['source_faces']) and w['intersection_length']>0 for w in s['witnesses'])
   assert (x['geometry_disposition']=='SCOPED_COMPONENT_TOPOLOGY_AND_SAMPLED_SELF_SCREEN_ONLY')==(x['closed_oriented_vertex_manifold'] and s['complete'] and not s['crossings'] and not s['coplanar'])
  summary.append(dict(id=part['id'],frame=f['frame'],components=len(c),closed_edge=sum(x['closed_edge_candidate'] for x in c),closed_vertex_link=sum(x['closed_oriented_vertex_manifold'] for x in c),scoped_pass=sum(x['geometry_disposition']=='SCOPED_COMPONENT_TOPOLOGY_AND_SAMPLED_SELF_SCREEN_ONLY' for x in c),bad_links=sum(len(x['bad_vertex_links']) for x in c),self_crossings=sum(x['self_screen']['crossings'] for x in c),coplanar=sum(x['self_screen']['coplanar'] for x in c),budget_holds=sum(not x['self_screen']['complete'] for x in c),strict_witnesses=sum(len(x['self_screen']['witnesses']) for x in c)))
s={'scope':r['scope'],'component_records':total,'results':summary,'physical_solid_admissions':0,'limits':r['limits']};(p/'independent-audit.json').write_text(json.dumps(s,indent=2)+'\n');print(json.dumps(s))
