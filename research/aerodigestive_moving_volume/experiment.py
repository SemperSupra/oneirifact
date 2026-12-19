"""Prescribed moving-volume incompressible bookkeeping, not fluid mechanics."""
import itertools,math,json,pathlib,sys,random
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
def V(t,d):
 x=min(1.,max(0.,(t-40)/80));return 1-d*(3*x*x-2*x*x*x)
def q(t,d):
 x=(t-40)/80;return d*6*x*(1-x)/.4 if 0<x<1 else 0.
def gates(t,late,ratio):return (1.,ratio if late and 40<=t<80 else 0.)
def solve(d,late,ratio,step,method):
 m=1.;outlet=[0.,0.];trace=[]
 for t in range(0,200,step):
  g=gates(t,late,ratio);assert all(gates(u,late,ratio)==g for u in range(t,t+step))
  flux=V(t,d)-V(t+step,d) if method=='exact_swept_volume' else q(t,d)*step/200
  assert flux>=-1e-15 and flux<=m
  amount=[flux*x/sum(g) for x in g];assert abs(sum(amount)-flux)<1e-12
  m-=sum(amount);outlet=[a+b for a,b in zip(outlet,amount)]
  assert abs(m+sum(outlet)-1)<1e-12 and m>=0
  if (t+step)%40==0:trace.append({'tick':t+step,'inventory':[m,*outlet],'geometric_volume':V(t+step,d)})
 return {'trace':trace,'max_geometry_residual':max(abs(x['inventory'][0]-x['geometric_volume']) for x in trace),'airway_route_fault':outlet[1]>1e-10}
def reference(d,late,ratio):
 # Independent analytic integral of volume change, split exactly at gate events.
 a=d*.5*ratio/(1+ratio) if late else 0.
 return [[1.,0.,0.],[1-d*.5,d*.5-a,a],[1-d,d-a,a],[1-d,d-a,a],[1-d,d-a,a]]
design=list(itertools.product((.2,.4),(False,True),(.25,1.5)));random.Random(24288).shuffle(design);design +=[design[0],design[-1]]
rows=[]
for d,late,r in design:
 ref=reference(d,late,r);trials=[]
 for step in (4,2,1):
  a=solve(d,late,r,step,'exact_swept_volume');b=solve(d,late,r,step,'left_euler')
  def err(v):return max(abs(x-y) for a,b in zip(v['trace'],ref) for x,y in zip(a['inventory'],b))
  ea,eb=err(a),err(b);assert ea<1e-12 and a['max_geometry_residual']<1e-12
  assert a['airway_route_fault']==b['airway_route_fault']==late
  trials.append({'step_ticks':step,'swept':a,'euler':b,'swept_error':ea,'euler_error':eb})
 assert trials[2]['euler_error']<=trials[1]['euler_error']+1e-12<=trials[0]['euler_error']+2e-12
 rows.append({'displacement':d,'late_airway':late,'conductance_ratio':r,'reference':ref,'trials':trials})
assert rows[0]==rows[8] and rows[7]==rows[9]
def admissible(delta,g,inventory):
 if not math.isfinite(delta) or delta<0:return 'HELD_REVERSE_OR_NONFINITE'
 if delta>inventory:return 'HELD_CAPACITY'
 if delta>0 and sum(g)==0:return 'HELD_BLOCKED_PISTON'
 return 'ADMITTED_PRESCRIBED_FLOW_ONLY'
negative={'blocked':admissible(.1,(0,0),1),'reverse':admissible(-.1,(1,0),1),'capacity':admissible(1.1,(1,0),1),'leak_detected':any(g==0 and flow>1e-12 for g,flow in zip((1,0),(.09,.01))),'mass_loss_detected':abs(sum([.5,.4,0])-1)>1e-12}
assert negative=={'blocked':'HELD_BLOCKED_PISTON','reverse':'HELD_REVERSE_OR_NONFINITE','capacity':'HELD_CAPACITY','leak_detected':True,'mass_loss_detected':True}
report={'scope':'PRESCRIBED_MOVING_VOLUME_CONSERVATIVE_FLUX_ONLY','seed':24288,'cells':rows,'negative_controls':negative,'limits':['Unitless smooth prescribed chamber volume, conductance partition and filled incompressible inventory; no pressure calibration, particle transport, actual anatomy, contact, viscosity or clinical validity.','Exact swept flux is a finite-volume geometric conservation witness, not a FSI solver.']}
(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'scope':report['scope'],'cells':len(rows),'paired_trials':len(rows)*3,'swept_max_error':max(x['swept_error'] for r in rows for x in r['trials']),'euler_max_errors':[max(r['trials'][i]['euler_error'] for r in rows) for i in range(3)],'airway_fault_cells':sum(r['late_airway'] for r in rows),'negative_controls':negative}))
