"""Independent exact piecewise linear matrix exponential oracle."""
import json,math,pathlib,sys,collections,numpy as np
from scipy.linalg import expm
P=pathlib.Path(sys.argv[1]);d=json.loads((P/'traces.json').read_text());rows=d['rows'];assert len(rows)==36
def matrix(C,L,R,opened):
 B=np.array([[1.,1.],[-1.,0.],[0.,-1.]])
 if not opened:B[:,1]=0.
 I=np.diag(1/np.array(L));K=np.diag(1/np.array(C));A=np.zeros((5,5));A[:3,3:]=-B@I;A[3:,:3]=B.T@K;A[3:,3:]=-np.diag(np.array(R)/np.array(L))
 if not opened:A[4,:]=0.
 return A
def H(z,C,L):return .5*(sum(z[:3]**2/np.array(C))+sum(z[3:]**2/np.array(L)))
def exact(row,times,clocks):
 C,L,R=row['C'],row['L'],row['R'];z=np.array([1.,.2,.35,.1,row['flow']]);opened=True;t=0;ref={}
 wanted=set(times);schedule=sorted(set(t for t,_ in times)|set(clocks))
 for k in schedule:
  if k>t:z=expm(matrix(C,L,R,opened)*(k-t)/1000)@z;t=k
  if k in clocks:
   ref[k,'pre']=z.copy()
   if k==clocks[0]:z[4]=0.;opened=False
   else:opened=True
   ref[k,'post']=z.copy()
   # regular samples exactly at an event use post-event state
   if (k,'regular') in wanted:ref[k,'regular']=z.copy()
  elif (k,'regular') in wanted:ref[k,'regular']=z.copy()
 return ref
groups=collections.defaultdict(list);max_mass=max_energy=0.
for x in rows:
 C,L,R=x['C'],x['L'],x['R'];assert len(x['events'])==2
 clocks=[e['t_ms'] for e in x['events']];assert clocks==([237,613] if x['mode']=='aligned' else [math.ceil(t/x['step_ms'])*x['step_ms'] for t in (237,613)])
 times=[(v['t_ms'],v['phase']) for v in x['trace']];ref=exact(x,times,clocks)
 err=0.;neg=x['events'][0];pre,post=np.array(neg['pre']),np.array(neg['post'])
 assert np.array_equal(pre[:4],post[:4]) and post[4]==0 and abs(neg['loss']-pre[4]**2/(2*L[1]))<1e-12
 assert x['events'][1]['loss']==0 and x['events'][1]['pre']==x['events'][1]['post']
 for v in x['trace']:
  z=np.array(v['z']);err=max(err,float(np.max(np.abs(z-ref[v['t_ms'],v['phase']]))))
  e=H(z,C,L);assert abs(e-v['H'])<1e-12
  max_mass=max(max_mass,abs(sum(z[:3])-x['M0']));max_energy=max(max_energy,abs(e-x['H0']+v['resistive_loss']+v['closure_loss']))
  if not v['opened']:assert z[4]==0
 # independent exact schedule comparator at regular clocks
 actual=exact(x,[(v,'regular') for v in range(0,1001,100)],[237,613])
 snapped=exact(x,[(v,'regular') for v in range(0,1001,100)],clocks)
 timing=max(float(np.max(np.abs(actual[k]-snapped[k]))) for k in actual if k[1]=='regular' and k in snapped)
 groups[x['c'],x['flow'],x['mode']].append((x['step_ms'],err,timing,x['omitted_reset_loss_error']))
assert max_mass<1e-11 and max_energy<1e-11
s=[]
for k,v in sorted(groups.items()):
 v.sort(reverse=True);errors=[z[1] for z in v];s.append(dict(c=k[0],flow=k[1],mode=k[2],steps=[z[0] for z in v],state_max_errors=errors,exact_timing_errors=[z[2] for z in v],omitted_reset_loss_relative=[z[3] for z in v],status='PASS' if errors[0]>errors[1]>errors[2] else 'HELD_REFINEMENT'))
assert len(s)==12 and any(max(x['exact_timing_errors'])>1e-3 for x in s if x['mode']=='snapped')
out=dict(scope=d['scope'],trials=len(rows),groups=len(s),refinement_holds=sum(x['status']!='PASS' for x in s),max_mass_residual=max_mass,max_energy_residual=max_energy,max_omitted_reset_loss=max(x['omitted_reset_loss_error'] for x in rows),max_snapped_event_error=max(max(x['exact_timing_errors']) for x in s),cases=s,limits=['Normalized fixed-coefficient linear 3-compliance hybrid graph only. Absorbing closure loss is a declared hypothetical boundary transition; no actual valve impact, trapped fluid, tissue, airway or physiology.'])
(P/'independent-audit.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
