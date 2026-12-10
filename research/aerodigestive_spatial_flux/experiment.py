"""Two prescribed moving control volumes, not a physiological pressure model."""
import itertools,math,json,pathlib,sys,random
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
def V(t,d):
 x=min(1.,max(0.,(t-40)/80));return 1-d*(3*x*x-2*x*x*x)
def q(t,d):
 x=(t-40)/80;return d*6*x*(1-x)/.4 if 0<x<1 else 0.
def gates(t,late,ratio):return (1.,ratio if late and 40<=t<80 else 0.)
def port(q1,q2,R,g):
 if not all(math.isfinite(x) for x in (q1,q2,R,*g)) or min(q1,q2,R,*g)<0:raise ValueError('invalid signed flux/parameters')
 total=q1+q2
 if total>0 and sum(g)==0:raise ValueError('blocked moving chamber')
 p2=total/sum(g) if sum(g)>0 else 0.;p1=p2+R*q1
 return p1,p2,tuple(p2*x for x in g)
def solve(d,late,ratio,step,method):
 d1,d2=d,d/2;R=2.;m1=m2=1.;outlet=[0.,0.];trace=[];work=0.;maxmass=maxwork=0.
 for t in range(0,200,step):
  g=gates(t,late,ratio);assert all(gates(u,late,ratio)==g for u in range(t,t+step))
  dt=step/200
  f1,f2=(V(t,d1)-V(t+step,d1),V(t,d2)-V(t+step,d2)) if method=='swept' else (q(t,d1)*dt,q(t,d2)*dt)
  u,v=f1/dt,f2/dt;p1,p2,exits=port(u,v,R,g)
  # Prescribed incompressible geometry: chamber 1 outflow feeds chamber 2.
  m1-=f1;m2+=f1-sum(exits)*dt
  for i,e in enumerate(exits):outlet[i]+=e*dt
  assert min(m1,m2,*outlet)>=0 and all(e==0 for e,k in zip(exits,g) if k==0)
  mass=abs(m1+m2+sum(outlet)-2);maxmass=max(maxmass,mass)
  w=(p1*u+p2*v)*dt;loss=(R*u*u+sum(e*e/k for e,k in zip(exits,g) if k>0))*dt
  maxwork=max(maxwork,abs(w-loss));work+=w
  assert mass<1e-12 and abs(w-loss)<1e-12
  if (t+step)%40==0:trace.append({'tick':t+step,'inventory':[m1,m2,*outlet],'geometry':[V(t+step,d1),V(t+step,d2)],'work':work})
 return {'trace':trace,'work':work,'max_mass_residual':maxmass,'max_step_work_residual':maxwork}
def reference(d,late,ratio):
 d2=d/2;total=d+d2;g=1+ratio if late else 1.;a=total*.5*ratio/g if late else 0.
 # Integral of squared unit volume-rate over each half of smoothstep = 1.5
 w1=1.5*(2*d*d+total*total/g);w2=1.5*(2*d*d+total*total)
 return [[1.,1.,0.,0.,0.],[1-d*.5,1-d2*.5,total*.5-a,a,w1],[1-d,1-d2,total-a,a,w1+w2],[1-d,1-d2,total-a,a,w1+w2],[1-d,1-d2,total-a,a,w1+w2]]
design=list(itertools.product((.2,.4),(False,True),(.25,1.5)));random.Random(24288).shuffle(design);design +=[design[0],design[-1]]
rows=[]
for d,late,r in design:
 ref=reference(d,late,r);trials=[]
 for step in (4,2,1):
  a=solve(d,late,r,step,'swept');b=solve(d,late,r,step,'euler')
  def err(v):return max(abs(x-y) for a,b in zip(v['trace'],ref) for x,y in zip(a['inventory'],b[:4]))
  ea,eb=err(a),err(b);we=abs(a['work']-ref[-1][-1]);assert ea<1e-12 and we>=0 and a['work']<=ref[-1][-1]+1e-12
  assert (a['trace'][-1]['inventory'][3]>1e-10)==late
  trials.append({'step_ticks':step,'swept':a,'euler':b,'swept_error':ea,'euler_error':eb,'swept_work_error':we})
 assert trials[2]['euler_error']<=trials[1]['euler_error']+1e-12<=trials[0]['euler_error']+2e-12
 assert trials[2]['swept_work_error']<=trials[1]['swept_work_error']+1e-12<=trials[0]['swept_work_error']+2e-12
 rows.append({'displacement':d,'late_airway':late,'conductance_ratio':r,'reference':ref,'trials':trials})
assert rows[0]==rows[8] and rows[7]==rows[9]
negative={}
for label,args in [('blocked',(.1,.2,2.,(0.,0.))),('reverse',(-.1,.2,2.,(1.,0.))),('negative_conductance',(.1,.2,2.,(1.,-1.))),('nonfinite',(.1,math.inf,2.,(1.,0.)))]:
 try:port(*args)
 except ValueError:negative[label]='HELD'
 else:raise AssertionError(label)
try:solve(.2,True,1.,3,'swept')
except AssertionError:negative['off_grid_event']='HELD'
else:raise AssertionError('off-grid event accepted')
report={'scope':'PRESCRIBED_TWO_CHAMBER_SPATIAL_FLUX_RESISTIVE_WORK_ONLY','seed':24288,'cells':rows,'negative_controls':negative,'limits':['Normalized two fully filled prescribed moving control volumes with fixed positive resistance and outlet conductance. No inertia, spatial velocity field, tissue, viscosity or clinical validity.','Pressure is a quasi-static algebraic conjugate to imposed swept flow, not an independently predicted pressure-driven physiological solution.']}
(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
