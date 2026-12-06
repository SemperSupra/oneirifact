import json,pathlib,sys,collections,math
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());s=r['scale'];frames=('native','similarity','registered')
assert r['controls']['nested']['nested_orientation'][0]['relation']=='SAME_DIRECTION'
assert r['controls']['shell']['nested_orientation'][0]['relation']=='OPPOSITE_DIRECTION'
assert abs(r['controls']['shell']['oriented_area']-3)<1e-12 and abs(r['controls']['ySlice']['oriented_area']-4)<1e-12
assert r['controls']['mixed']['orientation_status']=='HELD_MIXED_OR_AMBIGUOUS_TRIANGLE_DIRECTIONS'
parts=[];n=0;scale_checks=0;maxerr=0.
for x in r['selected']:
 counts={k:collections.Counter() for k in frames};nested={k:collections.Counter() for k in frames}
 for y in x['sections']:
  n+=1
  for k in frames:
   z=y[k];assert z['semantics'].startswith('HELD')
   if not z['status'].startswith('GEOMETRIC_'):counts[k][z['status']]+=1;continue
   a=z['loops'];coherent=True
   for l in a:
    o=l['orientation'];assert o['forward']+o['reverse']+o['ambiguous']==l['vertices']
    assert o['coherent']==(not o['ambiguous'] and max(o['forward'],o['reverse'])==l['vertices'])
    coherent&=o['coherent']
    if o['coherent']:assert abs(abs(o['signed_area_right_handed'])-l['area'])<1e-12
    else:assert o['signed_area_right_handed'] is None
   assert coherent==(z['orientation_status']=='COHERENT_TRIANGLE_DIRECTIONS')
   if coherent:assert abs(sum(l['orientation']['signed_area_right_handed'] for l in a)-z['oriented_area'])<1e-12
   else:assert z['oriented_area'] is None
   counts[k][z['orientation_status']]+=1
   for t in z['nested_orientation']:
    u,v=a[t['a']]['orientation'],a[t['b']]['orientation'];expected='HELD_ORIENTATION' if not u['coherent'] or not v['coherent'] else 'SAME_DIRECTION' if u['signed_area_right_handed']*v['signed_area_right_handed']>0 else 'OPPOSITE_DIRECTION'
    assert t['relation']==expected;nested[k][expected]+=1
  a,b=y['native'],y['similarity']
  if a.get('oriented_area') is not None and b.get('oriented_area') is not None:
   scale_checks+=1;err=abs(b['oriented_area']-a['oriented_area']*s*s);assert err<max(1e-12,abs(a['oriented_area']*s*s)*1e-7);maxerr=max(maxerr,err)
 c={}
 for k in frames:
  q=x['continuity'][k];assert len(q)==4
  for t in q:assert t['status']==('HELD_UNQUALIFIED_STATION' if t['a'] is None or t['b'] is None else 'MATCHED_SAMPLED_COMPONENT_DEPTH_ORIENTATION_SIGNATURE' if t['a']==t['b'] else 'HELD_SIGNATURE_CHANGE')
  c[k]=dict(collections.Counter(t['status'] for t in q))
 parts.append(dict(id=x['id'],orientation={k:dict(v) for k,v in counts.items()},nested_direction={k:dict(v) for k,v in nested.items()},adjacent_sampled_signatures=c))
summary=dict(scope=r['scope'],dataset=r['dataset'],locations=n,frame_observations=3*n,oriented_area_scale_checks=scale_checks,max_oriented_area_scale_error=maxerr,parts=parts,semantic_lumen_admissions=0,limits=r['limits'])
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
