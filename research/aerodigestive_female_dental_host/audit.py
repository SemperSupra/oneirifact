import json,sys,pathlib,collections
P=pathlib.Path(sys.argv[1]);r=json.loads((P/'receipt.json').read_text());a=r['records'];assert len(a)==40 and len({(x['pose'],x['method']) for x in a})==40
eps=r['thresholds']['invariance_m'];mn=r['thresholds']['lower_motion_min_m']
for x in a:
 l,u,p=x['lower'],x['upper'],x['palate'];g=(l['head_relative_rms_m']>=mn if x['jaw_deg']>0 else l['head_relative_max_m']<=eps) and u['head_relative_max_m']<=eps and p['head_relative_max_m']<=eps and max(v['rigid_edge_error_m'] for v in (l,u,p))<=eps
 assert g==x['semantic_kinematic_gate']
 for k in ('cross_arch','upper_palate'):
  q=x[k];assert len(q['witnesses'])<=q['crossings']
  if q['status']=='AABB_SEPARATED':assert q['gap_m']>1e-4 and not q['crossings']
  if q['status']=='OBSERVED_INTERSECTION':assert q['crossings']>0
s=[]
for m in r['methods']:
 for split in ('control','train','held'):
  v=[x for x in a if x['method']==m and x['split']==split]
  s.append(dict(method=m,split=split,n=len(v),semantic_kinematic_passes=sum(x['semantic_kinematic_gate'] for x in v),lower_max_relative_rms=max(x['lower']['head_relative_rms_m'] for x in v),upper_max_relative_rms=max(x['upper']['head_relative_rms_m'] for x in v),max_rigid_edge_error=max(x[k]['rigid_edge_error_m'] for x in v for k in ('lower','upper','palate')),cross_arch_status=dict(collections.Counter(x['cross_arch']['status'] for x in v)),cross_arch_crossings=sum(x['cross_arch']['crossings'] for x in v),upper_palate_status=dict(collections.Counter(x['upper_palate']['status'] for x in v))))
summary=dict(scope=r['scope'],records=len(a),poses=len(r['configs']),topology=r['topology'],groups=s,strict_witnesses=sum(len(x[k]['witnesses']) for x in a for k in ('cross_arch','upper_palate')),limits=r['limits'])
(P/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
