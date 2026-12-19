import json,pathlib,sys,collections,math
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());a=r['partRows'];b=r['pairRows']
assert len(a)==185 and len(b)==3330
parts={(x['config'],x['id']):x for x in a};assert len(parts)==len(a)
groups=collections.defaultdict(list);seen=set();witnesses=inside_checks=0
for x in a:assert x['eligible']==(x['closed_vertex_link'] and x['self_complete'] and not x['self_crossings'] and not x['self_coplanar'])
for x in b:
 k=x['config'],x['a'],x['b'];assert k not in seen;seen.add(k);u,v=parts[k[0],k[1]],parts[k[0],k[2]]
 assert x['eligible_targets']==[u['eligible'],v['eligible']]
 assert len(x['witnesses'])<=x['crossings']
 for w in x['witnesses']:
  assert w['triangles'][0] in u['source_faces'] and w['triangles'][1] in v['source_faces'] and w['length']>x['tolerance']
  witnesses+=1
 if x['status']=='AABB_SEPARATED':assert x['gap']>x['tolerance'] and not x['crossings']
 for c in x['containment']:
  if c['status']=='SAMPLED_INTERIOR_ONLY':assert parts[k[0],c['target']]['eligible'] and c['inside']<=c['samples']
  for w in c['positive_witnesses']:
   assert w['independent_positive']==(w['solid_angle_abs_turns'] is not None and abs(w['solid_angle_abs_turns']-1)<1e-5);inside_checks+=1
 assert x['positive_interior_samples']==sum(c['inside'] for c in x['containment'])
 groups[k[0]].append(x)
summary=[]
for k,v in sorted(groups.items()):
 assert len(v)==666
 summary.append(dict(config=k,records=len(v),status_counts=dict(collections.Counter(x['status'] for x in v)),strict_crossings=sum(x['crossings'] for x in v),positive_interior_samples=sum(x['positive_interior_samples'] for x in v),interior_oracle_disagreements=sum(x['independent_disagreement'] for x in v),eligible_components=sum(x['eligible'] for x in a if x['config']==k),by_pair=[dict(part_a=i,part_b=j,records=len(z),strict_crossings=sum(x['crossings'] for x in z),positive_interior_samples=sum(x['positive_interior_samples'] for x in z)) for (i,j),z in sorted(((q,[x for x in v if (x['part_a'],x['part_b'])==q]) for q in set((x['part_a'],x['part_b']) for x in v))) ]))
s={'scope':r['scope'],'component_records':len(a),'pair_records':len(b),'strict_witnesses':witnesses,'independent_positive_interior_checks':inside_checks,'configs':summary,'physical_solid_admissions':0,'limits':r['limits']};(p/'independent-audit.json').write_text(json.dumps(s,indent=2)+'\n');print(json.dumps(s))
