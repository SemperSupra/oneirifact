"""Independent closed-form damped oscillator solutions and Simpson loss."""
import json,math,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());C=r['C_m3_pa'];L=r['L_pa_s2_m3'];w0=1/math.sqrt(L*C)
def state(t,z,p0):
 alpha=z*w0
 if z<1:
  w=w0*math.sqrt(1-z*z);e=math.exp(-alpha*t);return p0*e*(math.cos(w*t)+alpha/w*math.sin(w*t)),p0*e*math.sin(w*t)/(L*w)
 if z==1:
  e=math.exp(-alpha*t);return p0*e*(1+alpha*t),p0*e*t/L
 w=w0*math.sqrt(z*z-1);a,b=-alpha+w,-alpha-w
 return p0*(-b*math.exp(a*t)+a*math.exp(b*t))/(a-b),p0*(math.exp(a*t)-math.exp(b*t))/(L*(a-b))
summ=[]
for x in r['cells']:
 z=x['zeta'];p0=x['p0_pa'];R=x['R_pa_s_m3'];H0=.5*C*p0*p0
 assert abs(R-2*z*math.sqrt(L/C))/R<1e-12
 # Independent quadrature of continuous dissipation.
 n=4000;T=r['duration_s'];h=T/n
 integral=R*h/3*sum((1 if i in (0,n) else 4 if i%2 else 2)*state(i*h,z,p0)[1]**2 for i in range(n+1))
 P,Q=state(T,z,p0);assert abs(H0-integral-.5*(C*P*P+L*Q*Q))/H0<1e-8
 pe=[];qe=[];er=[];rcp=0.;rcq=0.;reverse=0
 for a in x['trials']:
  e1=e2=0.;prev=0.
  for v in a['trace']:
   t=v['tick']/25;P,Q=state(t,z,p0);e1=max(e1,abs(P-v['P_pa']));e2=max(e2,abs(Q-v['Q_m3_s']))
   rcp=max(rcp,abs(P-p0*math.exp(-t/(R*C))));rcq=max(rcq,abs(Q-p0*math.exp(-t/(R*C))/R))
   pp,qq=v['P_pa'],v['Q_m3_s'];loss=v['loss_j']
   assert loss>=prev-1e-16 and abs(H0-loss-.5*(C*pp*pp+L*qq*qq))/H0<1e-10
   assert abs(C*(pp-p0)+v['net_outflow_m3'])<1e-15;prev=loss
  pe.append(e1);qe.append(e2);er.append(a['max_energy_residual_relative']);reverse+=a['reverse_steps']
 assert pe[2]<pe[1]<pe[0] and qe[2]<qe[1]<qe[0]
 summ.append({'zeta':z,'p0_pa':p0,'pressure_errors_pa':pe,'flow_errors_m3_s':qe,'rc_pressure_error_pa':rcp,'rc_flow_error_m3_s':rcq,'max_energy_residual_relative':max(er),'reverse_steps_total':reverse})
summary={'scope':r['scope'],'cells':len(summ),'trials':3*len(summ),'max_pressure_errors_pa':[max(x['pressure_errors_pa'][i] for x in summ) for i in range(3)],'max_flow_errors_m3_s':[max(x['flow_errors_m3_s'][i] for x in summ) for i in range(3)],'max_rc_pressure_error_pa':max(x['rc_pressure_error_pa'] for x in summ),'max_rc_flow_error_m3_s':max(x['rc_flow_error_m3_s'] for x in summ),'max_energy_residual_relative':max(x['max_energy_residual_relative'] for x in summ),'max_mass_residual_m3':max(t['max_mass_residual_m3'] for x in r['cells'] for t in x['trials']),'reverse_cells':sum(x['reverse_steps_total']>0 for x in summ),'negative_controls':r['negative_controls'],'results':summ}
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='results'}))
