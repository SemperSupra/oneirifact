import json,math,pathlib,sys,collections
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());a=r['records']
assert len(a)==len(r['poses'])*len(r['methods'])==90
assert len({(x['pose'],x['method']) for x in a})==len(a)
for x in a:
 g=x['target_min_m']-x['tongue_max_m']; assert abs(g-x['signed_gap_m'])<1e-12
 cert=g>=x['margin_m']-1e-12;assert cert==x['certified_sampled_plane']
 if cert:assert x['aabb_gap_m']>=x['margin_m']-1e-12
 eligible=cert and not x['held'] and x['norm_ratio'] is not None and x['norm_ratio']>=.90 and x['cosine'] is not None and x['cosine']>=.98 and x['top_quartile_ratio']>=.90 and not x['new_edge_ids'] and not x['new_area_ids'] and x['degenerate_faces']==0 and x['seam_max_m']<1e-12
 assert bool(eligible)==x['eligible']
 assert x['correction_rms_m']>=0 and x['seam_max_m']>=0
s=[]
for method in r['methods']:
 for split in ('train','held','control'):
  v=[x for x in a if x['method']==method and x['split']==split]
  active=[x for x in v if x['norm_ratio'] is not None]
  s.append(dict(method=method,split=split,n=len(v),certified=sum(x['certified_sampled_plane'] for x in v),eligible=sum(x['eligible'] for x in v),min_retention=min((x['norm_ratio'] for x in active),default=None),min_local_retention=min((x['top_quartile_ratio'] for x in active),default=None),min_cosine=min((x['cosine'] for x in active),default=None),max_new_edge=max(len(x['new_edge_ids']) for x in v),max_new_area=max(len(x['new_area_ids']) for x in v),max_degenerate=max(x['degenerate_faces'] for x in v),max_fixed_point_residual=max((x['graph_fixed_point_residual_m'] or 0) for x in v)))
neg=next(x for x in a if x['pose']=='train-up-0.8' and x['method']=='gauss20');assert not neg['certified_sampled_plane']
summary=dict(scope=r['scope'],records=len(a),plane=r['plane'],strict_vertex_checks=r['strictVertexChecks'],groups=r['groups'],coincident_groups=r['coincident_groups'],cells=s,limits=r['limits'])
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
