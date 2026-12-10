"""Original linear two-compliance, one-inertance network with prescribed area.
Not moving-wall pressure calibration or a full acoustic wave solver."""
import itertools,json,math,pathlib,sys,random
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
rho=1.2;c=343.;length=.08;A0=1e-4;duration=.016
K0=rho*c*c/(A0*length);M0=A0/(rho*length);Z=math.sqrt(2*K0/M0)
def params(t,a,period):
 A=A0*(1+a*math.sin(2*math.pi*t/period))
 if not math.isfinite(A) or A<=0:raise ValueError('area')
 return rho*c*c/(A*length),A/(rho*length)
def energy(x,K,M):
 q,b,f=x;return .5*(K*q*q+K0*b*b+M*f*f)
def simulate(a,period,damping,rate):
 R=damping*Z;dt=1/rate;n=round(duration*rate);x=(1/K0,0.,0.);H0=energy(x,K0,M0)
 K,M=params(0,a,period);work=loss=0.;trace=[];maxres=maxmass=omit=0.
 for j in range(n):
  t=j*dt;km,mm=params(t+dt/2,a,period);k1,m1=params(t+dt,a,period)
  old=energy(x,K,M)
  w1=energy(x,km,mm)-old
  q,b,f=x;fm=(f+dt*(km*q-K0*b)/2)/(1+dt*R*mm/2+dt*dt*(km+K0)*mm/4);Q=mm*fm
  y=(q-dt*Q,b+dt*Q,2*fm-f);d=dt*R*Q*Q
  w2=energy(y,k1,m1)-energy(y,km,mm);w=w1+w2;new=energy(y,k1,m1)
  residual=abs(new-old-w+d)/H0;maxres=max(maxres,residual)
  assert residual<1e-12 and d>=0 and all(map(math.isfinite,y))
  work+=w;loss+=d;x=y;K,M=k1,m1
  mass=abs((x[0]+x[1]-1/K0)*K0);maxmass=max(maxmass,mass)
  omit=max(omit,abs(new+loss-H0)/H0)
  assert abs(new+loss-H0-work)/H0<1e-10
  if (j+1)%(rate//48000)==0:trace.append({'sample':(j+1)//(rate//48000),'q1':x[0],'q2':x[1],'phi':x[2],'work_j':work,'loss_j':loss,'energy_j':new})
 return {'rate':rate,'trace':trace,'max_step_energy_residual':maxres,'max_relative_inventory_residual':maxmass,'max_omitted_work_residual':omit}
design=list(itertools.product((0.,.25),(.008,.016),(0.,.08)));random.Random(24288).shuffle(design);design +=[design[0],design[-1]]
rows=[]
for a,T,d in design:
 trials=[simulate(a,T,d,r) for r in (48000,96000,192000)]
 if a==0:assert all(x['max_omitted_work_residual']<1e-10 for x in trials)
 else:assert all(x['max_omitted_work_residual']>1e-3 for x in trials)
 rows.append({'area_fraction':a,'period_s':T,'resistance_fraction':d,'trials':trials})
assert rows[0]==rows[8] and rows[7]==rows[9]
try:params(.006,1.1,.008)
except ValueError:pass
else:raise AssertionError('nonpositive area accepted')
report={'scope':'SYNTHETIC_VARIABLE_AREA_LUMPED_HAMILTONIAN_ENERGY_ONLY','rho_kg_m3':rho,'c_m_s':c,'length_m':length,'area_m2':A0,'duration_s':duration,'cells':rows,'negative_controls':{'nonpositive_area':'HELD','omitted_parameter_work':'DETECTED_ON_ALL_MOVING_AREA_CASES'},'limits':['Linear small-signal lumped network. Area is prescribed; coefficient work is the energy of this model, not measured moving tissue work. No distributed wave propagation, boundary impedance calibration or physiology.']}
(out/'receipt.json').write_text(json.dumps(report,separators=(',',':'))+'\n')
