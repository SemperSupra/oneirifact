"""Independent continuous RK4 reference, including explicit parameter power."""
import math,json,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text())
rho=r['rho_kg_m3'];c=r['c_m_s'];ell=r['length_m'];A=r['area_m2'];T=r['duration_s'];K0=rho*c*c/(A*ell);M0=A/(rho*ell);H0=.5/K0
def coeff(t,a,period):
 w=2*math.pi/period;ratio=1+a*math.sin(w*t);relative=a*w*math.cos(w*t)/ratio
 return K0/ratio,M0*ratio,relative
def rhs(t,x,a,period,R):
 q,b,f,w,d=x;k,m,h=coeff(t,a,period);Q=m*f
 return (-Q,Q,k*q-K0*b-R*Q,.5*h*(-k*q*q+m*f*f),R*Q*Q)
def reference(a,period,damping,rate):
 R=damping*math.sqrt(2*K0/M0);h=1/rate;x=(1/K0,0.,0.,0.,0.);trace=[]
 def plus(x,k,s):return tuple(v+s*d for v,d in zip(x,k))
 for i in range(round(T*rate)):
  t=i*h;k1=rhs(t,x,a,period,R);k2=rhs(t+h/2,plus(x,k1,h/2),a,period,R);k3=rhs(t+h/2,plus(x,k2,h/2),a,period,R);k4=rhs(t+h,plus(x,k3,h),a,period,R)
  x=tuple(v+h*(a1+2*a2+2*a3+a4)/6 for v,a1,a2,a3,a4 in zip(x,k1,k2,k3,k4))
  if (i+1)%(rate//48000)==0:trace.append(x)
 return trace
def norm(a,b):return math.sqrt(K0*((a[0]-b[0])**2+(a[1]-b[1])**2)+M0*(a[2]-b[2])**2)/math.sqrt(2*H0)
def error(x,y):return math.sqrt(sum(norm(a,b)**2 for a,b in zip(x,y))/len(x))
summ=[]
cache={}
for row in r['cells']:
 key=(row['area_fraction'],row['period_s'],row['resistance_fraction'])
 if key not in cache:cache[key]=(reference(*key,384000),reference(*key,768000))
 coarse,fine=cache[key];referr=error(coarse,fine);assert referr<1e-4
 errs=[];workerrs=[];balances=[]
 for z in row['trials']:
  trace=z['trace'];assert len(trace)==len(fine)==round(T*48000);xs=[]
  for j,v in enumerate(trace):
   t=(j+1)/48000;k,m,_=coeff(t,key[0],key[1]);H=.5*(k*v['q1']**2+K0*v['q2']**2+m*v['phi']**2)
   assert abs(H-v['energy_j'])/H0<1e-10 and abs(H+v['loss_j']-v['work_j']-H0)/H0<1e-10
   assert abs(v['q1']+v['q2']-1/K0)*K0<1e-10
   xs.append((v['q1'],v['q2'],v['phi']))
  errs.append(error(xs,fine))
  workerrs.append(max(abs(v['work_j']-f[3])/H0 for v,f in zip(trace,fine)))
  balances.append(z['max_step_energy_residual'])
 assert errs[2]<errs[1]<errs[0]
 if key[0]>0:assert workerrs[2]<workerrs[1]<workerrs[0]
 summ.append({'factors':key,'state_rms_errors':errs,'work_errors_relative_H0':workerrs,'rk4_refinement_error':referr,'max_discrete_residual':max(balances)})
summary={'scope':r['scope'],'cells':len(summ),'trials':len(summ)*3,'max_state_rms_by_rate':[max(x['state_rms_errors'][i] for x in summ) for i in range(3)],'max_work_error_by_rate':[max(x['work_errors_relative_H0'][i] for x in summ) for i in range(3)],'max_refinement_reference_error':max(x['rk4_refinement_error'] for x in summ),'max_discrete_energy_residual':max(x['max_discrete_residual'] for x in summ),'max_omitted_work_residual':max(z['max_omitted_work_residual'] for x in r['cells'] for z in x['trials']),'negative_controls':r['negative_controls'],'results':summ}
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='results'}))
