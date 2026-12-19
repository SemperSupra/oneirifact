import json,math,pathlib,sys,collections
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());rows=r['records'];assert len(rows)==len(r['parts'])*len(r['targets'])*18
assert len({(x['pose'],x['method'],x['tongue'],x['target']) for x in rows})==len(rows)
for x in rows:
 a,b=x['box_a'],x['box_b'];gap=math.sqrt(sum((max(0.,b['lo'][i]-a['hi'][i],a['lo'][i]-b['hi'][i]))**2 for i in range(3)));assert abs(gap-x['gap'])<1e-12
 if x['status']=='AABB_SEPARATED_AT_SAMPLE':assert gap>1e-4 and not x['crossings'] and not x['inside']
 if x['status']=='OBSERVED_INTERSECTION':assert x['crossings'] or x['inside']
 if x['verified_witnesses']:assert 0<x['verified_witnesses']<=x['crossings'] and x['max_witness_plane_distance_m']<1e-8
assert sum(x['verified_witnesses'] for x in rows)==r['verifiedWitnesses']
summary={m:dict(collections.Counter(x['status'] for x in rows if x['method']==m)) for m in ['original','blend','gauss20']}
(p/'independent-audit.json').write_text(json.dumps({'scope':r['scope'],'dataset':r['dataset'],'records':len(rows),'summary':summary,'witnesses':r['verifiedWitnesses'],'limits':'Independent receipt bounds and disposition; witness coordinates checked on runner by producer, no independent full triangle replay.'},indent=2)+'\n')
