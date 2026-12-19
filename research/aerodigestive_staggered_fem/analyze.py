"""Independent aggregate completeness/response checks; no raw model coordinates."""
import csv,json,math,os,pathlib
base=pathlib.Path('response-evidence');p=base/'BadinJawTongueFaceDemo';step=float(os.environ['ONEIRIFACT_BILATERAL_STEP'])
def read(name):return list(csv.DictReader((p/(name+'.tsv')).open(),delimiter='\t'))
cases,elem,obs,ctrl=map(read,['cases','elements','response','controls'])
spec=[('rest',0.,0.),('left',.025,0.),('right',0.,.075),('both',.025,.075)]
assert 0<len(cases)<=4
assert [x['case'] for x in cases]==[x[0] for x in spec[:len(cases)]]
def f(x):v=float(x);assert math.isfinite(v);return v
def close(a,b,t=1e-8):assert abs(float(a)-float(b))<=t*max(1.,abs(float(a)),abs(float(b))),(a,b)
results=[]
for case,(name,l,r) in zip(cases,spec):
 close(case['left'],l);close(case['right'],r);close(case['step'],step);assert case['integrator']=='Trapezoidal'
 e,a,c=[[v for v in x if v['case']==name] for x in (elem,obs,ctrl)];frames=sorted({int(x['frame']) for x in e})
 assert frames and frames==list(range(len(frames))) and len(frames)<=4
 assert len(e)==3*len(frames) and len(a)==6*len(frames) and len(c)==2*len(frames)
 for i in frames:
  z=[x for x in e if int(x['frame'])==i];b=[x for x in a if int(x['frame'])==i];u=[x for x in c if int(x['frame'])==i]
  assert sum(int(x['elements']) for x in z)==7082 and sum(int(x['integration_points']) for x in z)==56020
  assert len({x['path'] for x in b})==6 and {x['bundle'] for x in u}=={'GGP_L','GGP_R'}
  assert all(f(x['max_relative_native_det_error'])<1e-6 and int(x['independent_checks'])>0 for x in z)
  for x in z+b+u:close(x['time_s'],i*.01)
  for x in u:
   cmd=(l if x['bundle']=='GGP_L' else r if i>=1 else 0.) if i<=2 else 0.
   close(x['command'],cmd);close(x['primary_excitation'],cmd,1e-7);f(x['net_excitation'])
  for x in b:
   assert f(x['rms_from_initial'])>=0 and f(x['rms_vs_rest'])>=0
   if name=='rest':close(x['rms_vs_rest'],0)
   if name=='both':
    v=[f(x[k]) for k in ('rms_interaction','rms_left','rms_right','rms_additive','rms_vs_rest')]
    if min(v)>=0:
     # Independent triangle/reverse-triangle norm bounds, not replay of raw vector coordinates.
     ir,lr,rr,ar,br=v
     assert abs(lr-rr)<=ar+1e-7 and ar<=lr+rr+1e-7
     assert abs(ar-br)<=ir+1e-7 and ir<=ar+br+1e-7
 mn=min(f(x['min_detF']) for x in e);bad=sum(int(x['nonpositive_points']) for x in e);close(mn,case['min_detF']);assert bad==int(case['nonpositive_points'])
 if case['status']=='POSITIVE_SAMPLED_COMPLETED':assert frames==[0,1,2,3] and bad==0 and mn>0;close(case['last_time_s'],.03)
 else:assert case['status'] in ('HELD_SOLVER_STOPPED','HELD_NONPOSITIVE_DETERMINANT')
 results.append({'case':name,'frames':len(frames),'observations':56020*len(frames),'status':case['status'],'min_detF':mn,'nonpositive':bad,'tongue':[x for x in a if x['path'].endswith(':tongue')]})
summary={'scope':'ACTUAL_STAGGERED_ASYMMETRIC_BILATERAL_FEM_AGGREGATE_ONLY','step_s':step,'cases':results,'observations':sum(x['observations'] for x in results),'status':'COMPLETE_SAMPLED' if len(results)==4 and all(x['status']=='POSITIVE_SAMPLED_COMPLETED' for x in results) else 'HELD_INCOMPLETE','limits':['Aggregate paired-rest vector norm and interaction only, native source units, no raw coordinates or patient calibration. No claim of continuous positivity or convergence from two steps.']}
(base/'receipt.json').write_text(json.dumps(summary,indent=2)+'\n');print('BILATERAL_AUDIT '+json.dumps(summary))
