import json,math,pathlib,sys,collections
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());a=r['records'];assert len(a)==len(r['parts'])*len(r['targets'])*35
by={(x['config'],x['tongue'],x['target']):x for x in a};assert len(by)==len(a)
for x in a:
 A,B=x['box_a'],x['box_b'];gap=math.sqrt(sum(max(0.,B['lo'][i]-A['hi'][i],A['lo'][i]-B['hi'][i])**2 for i in range(3)));assert abs(gap-x['gap'])<1e-12
 if x['status']=='AABB_SEPARATED':assert gap>x['tol'] and x['complete'] and x['crossings']==0
 if x['status']=='OBSERVED_INTERSECTION':assert x['crossings'] or x['inside']
 assert x['verified']==len(x['witness_pairs']) and x['verified']<=x['crossings']
 assert all(isinstance(z,int) and z>=0 for y in x['witness_pairs'] for z in y)
assert sum(x['verified'] for x in a)==r['checksTotal']
for v in r['attribution']:
 def get(c):return by[c,v['tongue'],v['target']]
 x,s,n=map(get,['native','shared-seed','registered-neutral'])
 assert v['similarityAgreement']==(x['status']==s['status'] and x['crossings']==s['crossings'] and x['inside']==s['inside'])
 if v['registration']=='REGISTERED_OBSERVED_NATIVE_AABB_SEPARATED':assert n['status']=='OBSERVED_INTERSECTION' and x['status']==s['status']=='AABB_SEPARATED'
 for m in v['motion']:
  z=get(m['config']);assert z['status']==m['status']
  if m['origin']=='POSE_OBSERVED_NEUTRAL_AABB_SEPARATED':assert z['status']=='OBSERVED_INTERSECTION' and n['status']=='AABB_SEPARATED'
summary={'scope':r['scope'],'dataset':r['dataset'],'records':len(a),'pairs':len(r['attribution']),'similarity_agreement':sum(x['similarityAgreement'] for x in r['attribution']),'verified_witness_pairs':r['checksTotal'],'per_config':{c:dict(collections.Counter(x['status'] for x in a if x['config']==c)) for c in r['configurations']},'registration':dict(collections.Counter(x['registration'] for x in r['attribution'])),'motion':dict(collections.Counter(z['origin'] for x in r['attribution'] for z in x['motion']))}
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))

assert r['dataset']=='female' and len(r['parts'])==len(r['targets'])==1
assert r['parts'][0]['id']=='hra_0945_VH_F_ventral_tongue' and r['targets'][0]['id']=='hra_0435_VH_F_hard_palate'
assert a[2]['status']=='AABB_SEPARATED', 'previous neutral separation must reproduce'
curves={}
for method in ('original','gauss'):
 rows=[{'amplitude':i/20,'status':by[(f'up-{i/20:.2f}-{method}',r['parts'][0]['id'],r['targets'][0]['id'])]['status']} for i in range(1,17)]
 first=next((x for x in rows if x['status']=='OBSERVED_INTERSECTION'),None)
 separated=[x['amplitude'] for x in rows if x['status']=='AABB_SEPARATED' and (first is None or x['amplitude']<first['amplitude'])]
 curves[method]={'samples':rows,'first_observed_amplitude':first['amplitude'] if first else None,'last_earlier_sampled_aabb_separation':max(separated+[0]),'intervening_unknowns':[x for x in rows if (first is not None and max(separated+[0])<x['amplitude']<first['amplitude'])],'continuous_event':'NOT_CERTIFIED'}
assert curves['gauss']['samples'][-1]['status']=='OBSERVED_INTERSECTION','prior observed endpoint must reproduce'
(p/'event-audit.json').write_text(json.dumps(curves,indent=2)+'\n');print(json.dumps(curves))
