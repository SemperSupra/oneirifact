import json,math,pathlib,sys
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());C=r['compliance_m3_pa'];assert len(r['cells'])==10
def close(a,b,tol=1e-12):assert abs(a-b)<tol*max(1.,abs(a),abs(b)),(a,b)
for row in r['cells']:
 radius=row['radius_m'];mu=row['viscosity_pa_s'];p0=row['initial_pressure_pa']
 def R(L,rad):return 8*math.pi*mu*L/(math.pi*rad*rad)**2
 g1=1/R(.04,radius);g2=1/R(.06,.8*radius);rt=R(.05,radius)
 intervals=[(60,g1,0.),(60,g1,g2),(40,0.,0.),(40,0.,g2)]
 for z in row['trials']:
  n=z['step_ticks']
  for name in ['exact','backward_euler']:
   old=p0;out=[0.,0.];loss=nd=0.;elapsed=0
   for (ticks,a,b),rec in zip(intervals,z[name]['trace']):
    elapsed+=ticks;assert rec['tick']==elapsed;G=a+b;totalR=rt+1/G if G else math.inf;alpha=n/(200*C*totalR)
    factor=math.exp(-ticks/(200*C*totalR)) if name=='exact' else (1+alpha)**(-ticks//n)
    new=old*factor;dv=C*(old-new)
    if G:out[0]+=dv*a/G;out[1]+=dv*b/G
    if name=='exact':loss+=.5*C*(old**2-new**2)
    else:
     pp=old
     for i in range(ticks//n):
      qq=pp/(1+alpha);loss+=qq*qq*(n/200)/totalR;nd+=.5*C*(pp-qq)**2;pp=qq
    close(new,rec['pressure_pa']);close(loss,rec['loss_j']);close(nd,rec['numerical_loss_j'])
    for a0,b0 in zip(out,rec['exit_m3']):close(a0,b0)
    close(C*new+sum(out),C*p0);old=new
summary={'scope':r['scope'],'cells':len(r['cells']),'paired_trials':len(r['cells'])*3,'max_pressure_error_pa':[max(x['trials'][i]['pressure_error_pa'] for x in r['cells']) for i in range(3)],'max_exact_mass_residual_m3':max(z['exact']['max_mass_residual_m3'] for x in r['cells'] for z in x['trials']),'max_exact_energy_residual_j':max(z['exact']['max_energy_residual_j'] for x in r['cells'] for z in x['trials']),'max_re':max(z['exact']['max_re'] for x in r['cells'] for z in x['trials']),'negative_controls':r['negative_controls']}
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
