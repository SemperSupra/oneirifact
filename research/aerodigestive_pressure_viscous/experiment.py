"""Pressure-driven linear compliant reservoir / laminar resistance reference."""
import itertools,math,json,pathlib,sys,random
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
C=2e-8;rho=1000.
def resistance(mu,L,r):
 if not all(math.isfinite(x) and x>0 for x in (mu,L,r)):raise ValueError('invalid resistance domain')
 return 8*mu*L/(math.pi*r**4)
def network(r,mu,gate):
 rt=resistance(mu,.05,r);a=resistance(mu,.04,r);b=resistance(mu,.06,.8*r)
 g=[(1/a if gate[0] else 0.),(1/b if gate[1] else 0.)]
 return (rt+1/sum(g) if sum(g)>0 else math.inf,g,rt,a,b)
def route(t):return (1,0) if t<60 else (1,1) if t<120 else (0,0) if t<160 else (0,1)
def flows(p,r,mu,gate):
 if not math.isfinite(p) or p<0:raise ValueError('invalid gauge pressure')
 R,g,*_=network(r,mu,gate);q=p/R;out=[q*x/sum(g) if sum(g)>0 else 0 for x in g]
 re=[2*rho*abs(q)/(math.pi*mu*r),2*rho*abs(out[0])/(math.pi*mu*r),2*rho*abs(out[1])/(math.pi*mu*.8*r)]
 if max(re)>1000:raise ValueError('held laminar model domain')
 return R,g,q,out,max(re)
def sim(r,mu,p0,step,method):
 p=p0;exits=[0.,0.];loss=nd=0.;trace=[];maxmass=maxenergy=maxre=0.
 for t in range(0,200,step):
  gate=route(t);assert all(route(u)==gate for u in range(t,t+step))
  R,g,q,_,re=flows(p,r,mu,gate);maxre=max(maxre,re);dt=step/200;z=dt/(R*C);new=p*math.exp(-z) if method=='exact' else p/(1+z)
  moved=C*(p-new);s=sum(g)
  for i,gi in enumerate(g):exits[i]+=moved*gi/s if s else 0.
  e=.5*C*(p*p-new*new)
  dissip=e if method=='exact' else new*new*dt/R
  numerical=0. if method=='exact' else .5*C*(p-new)**2
  loss+=dissip;nd+=numerical;p=new
  mass=abs(C*p+sum(exits)-C*p0);energy=abs(.5*C*p*p+loss+nd-.5*C*p0*p0)
  assert p>=0 and mass<1e-15 and energy<1e-14 and dissip>=0
  maxmass=max(maxmass,mass);maxenergy=max(maxenergy,energy)
  if t+step in (60,120,160,200):trace.append({'tick':t+step,'pressure_pa':p,'exit_m3':list(exits),'loss_j':loss,'numerical_loss_j':nd})
 return {'trace':trace,'max_mass_residual_m3':maxmass,'max_energy_residual_j':maxenergy,'max_re':maxre}
design=list(itertools.product((.0008,.0012),(.001,.004),(30.,90.)));random.Random(24288).shuffle(design);design +=[design[0],design[-1]]
rows=[]
for r,mu,p in design:
 trials=[]
 for step in (4,2,1):
  a=sim(r,mu,p,step,'exact');b=sim(r,mu,p,step,'backward_euler');err=max(abs(x['pressure_pa']-y['pressure_pa']) for x,y in zip(a['trace'],b['trace']));trials.append({'step_ticks':step,'exact':a,'backward_euler':b,'pressure_error_pa':err})
 assert trials[2]['pressure_error_pa']<=trials[1]['pressure_error_pa']+1e-12<=trials[0]['pressure_error_pa']+2e-12
 rows.append({'radius_m':r,'viscosity_pa_s':mu,'initial_pressure_pa':p,'trials':trials})
assert rows[0]==rows[8] and rows[7]==rows[9]
negative={}
for label,args in [('high_re',(1e7,.001,.001,(1,1))),('negative_pressure',(-1,.001,.001,(1,0))),('negative_radius',(30,-.001,.001,(1,0))),('nonfinite',(math.inf,.001,.001,(1,0)))]:
 try:flows(*args)
 except ValueError:negative[label]='HELD'
 else:raise AssertionError(label)
R,g,q,exits,re=flows(30,.001,.001,(0,0));assert math.isinf(R) and q==0 and exits==[0,0];negative['blocked_zero_flow']='PASS'
report={'scope':'SYNTHETIC_SI_PRESSURE_DRIVEN_LAMINAR_RC_ONLY','compliance_m3_pa':C,'density_kg_m3':rho,'cells':rows,'negative_controls':negative,'limits':['Fixed rigid cylinders, quasi-steady fully developed Newtonian flow, one compliant reservoir, ideal switches. Reynolds screen is a conservative numerical domain gate, not a medical threshold. No actual anatomical geometry or pressure calibration.']}
(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
