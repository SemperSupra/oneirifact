import json,sys,pathlib,collections
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());a=r['partRows'];b=r['patchRows']
assert len(a)==7 and len({x['id'] for x in a})==7 and len(b)==5
for x in a:
 for k in ('native','registered_neutral'):
  t=x[k];h={int(k):v for k,v in t['edge_incidence_histogram'].items()}
  assert sum(i*v for i,v in h.items())==3*x['triangles']
  assert h.get(1,0)==t['boundary_edges'] and sum(v for i,v in h.items() if i>2)==t['nonmanifold_edges']
  assert t['closed_oriented_single_component']==(t['component_count']==1 and not any(t[j] for j in ('boundary_edges','nonmanifold_edges','inconsistent_winding_edges','degenerate_triangles')))
 assert x['attachment']['actual_positive_influence_occurrences']
for x in b:
 assert len(x['witnesses'])<=x['crossings']
 for w in x['witnesses']:
  for k in ('tongue','palate','native_tongue','native_palate'):
   z=w[k];assert len(z['vertex_ids'])==len(z['edge_incidence'])==len(z['edge_balance'])==3
   assert z['triangle'] in z['one_ring_faces'] and min(z['edge_incidence'])>=1
  assert w['tongue']['vertex_ids']==w['native_tongue']['vertex_ids'] and w['palate']['vertex_ids']==w['native_palate']['vertex_ids'] and w['intersection_length_m']>1e-4
assert b[0]['status']==b[1]['status']=='AABB_SEPARATED' and b[2]['crossings']>0
s={'scope':r['scope'],'registration_status':r['registration_status'],'parts':len(a),'closed_native':sum(x['native']['closed_oriented_single_component'] for x in a),'closed_registered':sum(x['registered_neutral']['closed_oriented_single_component'] for x in a),'attachment_status':dict(collections.Counter(x['attachment']['anatomical_attachment'] for x in a)),'part_summary':[dict(id=x['id'],native_boundary=x['native']['boundary_edges'],neutral_boundary=x['registered_neutral']['boundary_edges'],native_nonmanifold=x['native']['nonmanifold_edges'],neutral_nonmanifold=x['registered_neutral']['nonmanifold_edges'],host=x['attachment']['actual_positive_influence_occurrences'],method=x['attachment']['method']) for x in a],'poses':[dict(id=x['id'],status=x['status'],crossings=x['crossings'],witnesses=len(x['witnesses']),patch_boundary_or_nonmanifold=sum(any(i!=2 for k in ('tongue','palate') for i in w[k]['edge_incidence']) for w in x['witnesses'])) for x in b]}
(p/'independent-audit.json').write_text(json.dumps(s,indent=2)+'\n');print(json.dumps(s))
