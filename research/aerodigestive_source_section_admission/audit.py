import json,pathlib,sys,collections,math
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());a=r['selected'];s=r['scale'];counts={k:collections.Counter() for k in ('native','similarity','registered')};valid={k:0 for k in counts};total=agree=scalecheck=0;err=0.
for x in a:
 assert x.get('lumen_admission','HELD').startswith('HELD')
 for y in x['sections']:
  total+=1;agree+=y['status_agreement'];n,z,b=(y[k] for k in counts)
  assert y['status_agreement']==(n['status']==z['status'])
  for k,v in zip(counts,(n,z,b)):
   counts[k][v['status']]+=1;assert v['semantics'].startswith('HELD')
   if v['status']=='GEOMETRIC_SINGLE_SIMPLE_SECTION_ONLY':
    assert v['area']>0 and v['perimeter']>0 and v['components']==1 and v['degree_histogram']=={'2':v['endpoint_nodes']}
    assert v['segments']==v['endpoint_nodes'] and v['area']<=v['perimeter']**2/(4*math.pi)+1e-10
    valid[k]+=1
   else:assert v['area'] is None
  if y['area_scale_error'] is not None:
   scalecheck+=1;d=abs(z['area']-n['area']*s*s);assert abs(d-y['area_scale_error'])<1e-15;err=max(err,d)
summary={'scope':r['scope'],'dataset':r['dataset'],'candidate_parts':len(a),'sampled_sections_per_frame':total,'status_agreement_native_similarity':agree,'area_scale_checks':scalecheck,'max_area_scale_error':err,'geometric_single_loop_counts':valid,'status_counts':{k:dict(v) for k,v in counts.items()},'semantic_lumen_admissions':0,'part_ids':[dict(id=x['id'],names=x['names'],category=x['category'],axis=x.get('axis'),closed_sections={k:sum(y[k]['status']=='GEOMETRIC_SINGLE_SIMPLE_SECTION_ONLY' for y in x['sections']) for k in counts}) for x in a]}
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
