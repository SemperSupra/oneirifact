"""Normalized dynamic bolus route reference. Not FSI or medical simulation."""
import itertools,math,json,pathlib,sys,random
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
# 200 integer ticks per second. Events aligned to 40 ticks. Initial unit
# inventory at pharynx. Active transport stops before post-phase reopen.
def gates(t,late,nasal):
 active=40<=t<120
 return (int(active),int(active and late and t<80),int(active and nasal))
def simulate(late,nasal,rate,step):
 m=[1.,0.,0.,0.];trace=[]
 for t in range(0,200,step):
  g=gates(t,late,nasal);assert all(gates(u,late,nasal)==g for u in range(t,t+step))
  d=[m[0]*rate*step/200*x for x in g];m[0]-=sum(d)
  for i,q in enumerate(d):m[i+1]+=q
  assert min(m)>=0 and abs(sum(m)-1)<1e-12
  assert all(x==0 for x,k in zip(d,g) if not k)
  if (t+step)%40==0:trace.append({'tick':t+step,'inventory':list(m)})
 return m,trace
def exact(late,nasal,rate):
 m=[1.,0.,0.,0.];trace=[]
 # Independent closed-form interval solution (matrix exponential for this
 # simple competing-first-order network), not Euler stepping.
 for t in (0,40,80,120,160):
  g=gates(t,late,nasal);total=sum(g)
  removed=m[0]*(-math.expm1(-rate*total*.2))
  if total:
   m[0]-=removed
   for j,k in enumerate(g):m[j+1]+=removed*k/total
  trace.append({'tick':t+40,'inventory':list(m)})
 return m,trace
def critic(m,late,nasal):
 f=[]
 if abs(sum(m)-1)>1e-10:f.append('MASS_DRIFT')
 if min(m)<0:f.append('NEGATIVE_INVENTORY')
 if m[2]>1e-10:f.append('AIRWAY_ROUTE_FAULT')
 if m[3]>1e-10:f.append('NASAL_ROUTE_FAULT')
 if not late and m[2]>1e-10 or not nasal and m[3]>1e-10:f.append('CLOSED_ROUTE_LEAK')
 if m[0]>1e-10:f.append('RESIDUAL_AT_REOPEN_UNQUALIFIED')
 return f
design=list(itertools.product((False,True),(False,True),(.4,1.2)));random.Random(24288).shuffle(design);design +=[design[0],design[-1]]
rows=[]
for late,nasal,rate in design:
 target,tx=exact(late,nasal,rate);trials=[]
 for step in (4,2,1):
  m,trace=simulate(late,nasal,rate,step);f=critic(m,late,nasal)
  assert ('AIRWAY_ROUTE_FAULT' in f)==late and ('NASAL_ROUTE_FAULT' in f)==nasal
  assert not any(k in f for k in ('MASS_DRIFT','NEGATIVE_INVENTORY','CLOSED_ROUTE_LEAK'))
  err=max(abs(x-y) for a,b in zip(trace,tx) for x,y in zip(a['inventory'],b['inventory']))
  trials.append({'step_ticks':step,'max_checkpoint_error':err,'inventory':m,'trace':trace,'flags':f})
 assert trials[2]['max_checkpoint_error']<=trials[1]['max_checkpoint_error']+1e-12<=trials[0]['max_checkpoint_error']+2e-12
 rows.append({'late_airway_closure':late,'nasal_leak':nasal,'rate':rate,'reference':target,'reference_trace':tx,'trials':trials})
assert rows[0]==rows[8] and rows[7]==rows[9]
neg={'bad_mass':critic([.4,.4,0,0],False,False),'closed_leak':critic([.4,.4,.2,0],False,False),'negative':critic([1.1,-.1,0,0],False,False)}
assert 'MASS_DRIFT' in neg['bad_mass'] and 'CLOSED_ROUTE_LEAK' in neg['closed_leak'] and 'NEGATIVE_INVENTORY' in neg['negative']
# Explicit phase event contract: no straddling a state transition.
try:simulate(True,True,1.2,3)
except AssertionError:neg['off_grid_event']='REJECTED'
else:raise AssertionError('off-grid event accepted')
r={'scope':'DYNAMIC_NORMALIZED_BOLUS_ROUTING_ONLY','seed':24288,'cells':rows,'negative_controls':neg,'limits':['Initial pharyngeal reservoir, imposed phase/gates, no oral chewing, actual laryngeal motion, viscosity, pressure-driven transport, contact or FSI. Residual mass at reopen is explicitly held. No clinical prediction.']}
(out/'receipt.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps({'scope':r['scope'],'cells':len(rows),'trials':3*len(rows),'airway_fault_cells':sum(x['late_airway_closure'] for x in rows),'nasal_fault_cells':sum(x['nasal_leak'] for x in rows),'max_fine_checkpoint_error':max(x['trials'][-1]['max_checkpoint_error'] for x in rows),'negative_controls':neg}))
