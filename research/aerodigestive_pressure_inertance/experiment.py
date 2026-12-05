"""Original fixed-coefficient linear pressure-driven RLC benchmark.
R and L are lumped idealizations, not measured human airway parameters."""
import itertools,json,math,pathlib,sys,random
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
C=2e-8;rho=1000.;radius=.0012;length=.05;area=math.pi*radius**2;L=rho*length/area
w0=1/math.sqrt(L*C);V0=.003;duration=4.
def params(zeta):
 if not math.isfinite(zeta) or zeta<=0:raise ValueError('damping')
 R=2*zeta*math.sqrt(L/C);mu=R*math.pi*radius**4/(8*length)
 return R,mu
def sim(zeta,p0,rate):
 R,mu=params(zeta);dt=1/rate;P=p0;Q=0.;mass=loss=0.;H0=.5*C*p0*p0;trace=[];maxres=maxmass=0.;reverse=0;maxre=0.
 for i in range(round(duration*rate)):
  mid=(Q+dt*P/(2*L))/(1+dt*R/(2*L)+dt*dt/(4*L*C));nP=P-dt*mid/C;nQ=2*mid-Q
  mass+=dt*mid;d=R*mid*mid*dt;loss+=d;P,Q=nP,nQ;H=.5*(C*P*P+L*Q*Q)
  e=abs(H+loss-H0)/H0;b=abs(C*(P-p0)+mass);maxres=max(maxres,e);maxmass=max(maxmass,b)
  assert e<1e-10 and b<1e-15 and V0+C*P>0 and d>=0 and all(map(math.isfinite,(P,Q)))
  reverse+=int(Q<0);maxre=max(maxre,2*rho*abs(Q)/(math.pi*radius*mu))
  if (i+1)%(rate//25)==0:trace.append({'tick':(i+1)//(rate//25),'P_pa':P,'Q_m3_s':Q,'net_outflow_m3':mass,'loss_j':loss})
 return {'rate':rate,'trace':trace,'reverse_steps':reverse,'max_energy_residual_relative':maxres,'max_mass_residual_m3':maxmass,'max_re':maxre}
rows=[]
for z,p in itertools.product((.25,1.,2.),(30.,90.)):
 R,mu=params(z);trials=[sim(z,p,r) for r in (25,50,100)]
 if z<1:assert all(x['reverse_steps']>0 for x in trials)
 else:assert all(x['reverse_steps']==0 for x in trials)
 rows.append({'zeta':z,'p0_pa':p,'R_pa_s_m3':R,'mu_pa_s':mu,'trials':trials})
for z in (0,-1.,math.nan):
 try:params(z)
 except ValueError:pass
 else:raise AssertionError('invalid damping accepted')
report={'scope':'SYNTHETIC_SI_LINEAR_PRESSURE_INERTANCE_ONLY','C_m3_pa':C,'L_pa_s2_m3':L,'length_m':length,'radius_m':radius,'density_kg_m3':rho,'duration_s':duration,'cells':rows,'negative_controls':{'nonpositive_or_nonfinite_damping':'HELD','negative_gauge_and_reverse_flow':'SIGNED_STATE_NOT_SILENTLY_CLAMPED'},'limits':['Linear resistance/compliance/inertance with fixed cylindrical parameterization. Quasi-steady friction approximation, no real anatomy, fluid viscosity calibration or valve impacts. Signed gauge pressure permitted in bounded synthetic model.']}
(out/'receipt.json').write_text(json.dumps(report,separators=(',',':'))+'\n')
