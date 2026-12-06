import json,pathlib,sys,collections,math
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());s=r['scale'];counts={k:collections.Counter() for k in ('native','similarity','registered')};total=agree=scalecheck=0;err=0.
assert abs(r['controls']['nested']['parity_area']-3)<1e-12 and abs(r['controls']['disjoint']['parity_area']-8)<1e-12
parts=[]
def check(z):
 if z['segments']:
  assert sum(int(k)*v for k,v in z['degree_histogram'].items())==2*z['segments']
 if z['status'].startswith('GEOMETRIC_'):
  a=z['loops'];assert len(a)==len(z['component_sizes'])
  assert z['duplicate_segments']==0 and z['degree_histogram']=={'2':z['nodes']}
  assert len(z['relations'])==len(a)*(len(a)-1)//2
  depth=[0]*len(a)
  for t in z['relations']:
   i,j=t['a'],t['b'];assert i<j
   if t['relation']=='A_INSIDE_B':depth[i]+=1;assert a[i]['area']<a[j]['area']
   elif t['relation']=='B_INSIDE_A':depth[j]+=1;assert a[j]['area']<a[i]['area']
   else:assert t['relation']=='DISJOINT'
  assert depth==[v['depth'] for v in a]
  assert abs(sum(v['area']*(-1 if depth[i]%2 else 1) for i,v in enumerate(a))-z['parity_area'])<1e-12
  for v in a:assert v['area']>0 and v['perimeter']>0 and v['area']<=v['perimeter']**2/(4*math.pi)+1e-10
 else:assert z['parity_area'] is None
 assert z['semantics'].startswith('HELD')
for x in r['selected']:
 assert len(x['sections'])==5 and x['lumen_admission'].startswith('HELD')
 part={k:collections.Counter() for k in counts}
 for y in x['sections']:
  total+=1;agree+=y['status_agreement'];n,z,b=(y[k] for k in counts)
  assert y['status_agreement']==(n['status']==z['status'])
  for k,v in zip(counts,(n,z,b)):
   check(v);counts[k][v['status']]+=1;part[k][v['status']]+=1
  if y['area_scale_error'] is not None:
   scalecheck+=1;d=abs(z['parity_area']-n['parity_area']*s*s);assert abs(d-y['area_scale_error'])<1e-15;err=max(err,d)
 parts.append(dict(id=x['id'],names=x['names'],status_counts={k:dict(v) for k,v in part.items()}))
summary=dict(scope=r['scope'],dataset=r['dataset'],parts=parts,locations=total,frame_observations=3*total,status_agreement_native_similarity=agree,area_scale_checks=scalecheck,max_area_scale_error=err,status_counts={k:dict(v) for k,v in counts.items()},semantic_lumen_admissions=0,limits=r['limits'])
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
