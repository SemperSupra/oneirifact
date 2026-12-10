import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());a=r['partRows'];records=r['records']
assert len(a)==3 and len(records)==16
maps={}
for x in a:
 for frame in ('native','registered'):
  rows=x[frame+'_components'];m={}
  for c in rows:
   assert c['id']==min(c['faces']) and c['triangles']==len(c['faces'])
   assert c['edge_closed_candidate']==(not any(c[k] for k in ('boundary','nonmanifold','winding','duplicates','degenerates')))
   for f in c['faces']:assert f not in m;m[f]=c['id']
  assert set(m)==set(range(x['triangles']));maps[x['id'],frame]=m
 assert x['component_membership_equal']==(maps[x['id'],'native']==maps[x['id'],'registered'])
for z in records:
 assert len(z['witnesses'])<=z['crossings']
 for w in z['witnesses']:
  for j,id in enumerate(z['pair']):
   assert w['components'][j]==maps[id,'native'][w['triangles'][j]] and w['registered_components'][j]==maps[id,'registered'][w['triangles'][j]]
  assert w['intersection_length']>z['tolerance']
 if z['status']=='AABB_SEPARATED':assert z['gap']>z['tolerance'] and not z['crossings']
summary={'scope':r['scope'],'parts':[dict(id=x['id'],native_components=len(x['native_components']),registered_components=len(x['registered_components']),native_edge_closed=sum(y['edge_closed_candidate'] for y in x['native_components']),registered_edge_closed=sum(y['edge_closed_candidate'] for y in x['registered_components']),registration=x['registration']) for x in a],'records':[dict(config=z['config'],pair=z['pair'],status=z['status'],crossings=z['crossings'],retained=len(z['witnesses']),complete=z['complete']) for z in records],'comparisons':r['comparisons'],'witnesses':sum(len(z['witnesses']) for z in records)}
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
