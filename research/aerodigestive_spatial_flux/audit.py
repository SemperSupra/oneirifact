import json,math,pathlib,sys
from fractions import Fraction as F
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());assert len(r['cells'])==10
def val(x):return F(str(x))
def approx(a,b):assert abs(float(a)-float(b))<1e-12,(a,b)
def shape(t):
 x=max(F(0),min(F(1),F(t-40,80)));return x*x*(3-2*x)
for row in r['cells']:
 d=val(row['displacement']);ratio=val(row['conductance_ratio']);late=row['late_airway']
 for z in row['trials']:
  n=z['step_ticks'];dt=F(n,200);one=two=F(1);mouth=air=work=F(0);check=[]
  for t in range(0,200,n):
   h=shape(t+n)-shape(t);a=d*h;b=d*h/2;one-=a;two-=b;g=ratio if late and 40<=t<80 else F(0)
   q=a+b;air+=q*g/(1+g);mouth+=q/(1+g);work+=(2*a*a+q*q/(1+g))/dt
   if (t+n)%40==0:check.append((one,two,mouth,air,work))
  for x,y in zip(check,z['swept']['trace']):
   for u,v in zip(x[:4],y['inventory']):approx(u,v)
   approx(x[4],y['work']);approx(sum(x[:4]),2)
  approx(work,z['swept']['work'])
  exact=F(3,2)*(2*d*d+(3*d/2)**2/(1+(ratio if late else 0)))+F(3,2)*(2*d*d+(3*d/2)**2)
  approx(exact,row['reference'][-1][-1]);approx(exact-work,z['swept_work_error'])
summary={'scope':r['scope'],'cells':len(r['cells']),'paired_trials':30,'swept_max_error':max(x['swept_error'] for row in r['cells'] for x in row['trials']),'euler_max_errors':[max(row['trials'][i]['euler_error'] for row in r['cells']) for i in range(3)],'swept_work_errors':[max(row['trials'][i]['swept_work_error'] for row in r['cells']) for i in range(3)],'max_step_work_residual':max(x['swept']['max_step_work_residual'] for row in r['cells'] for x in row['trials']),'negative_controls':r['negative_controls'],'late_airway_cells':sum(row['late_airway'] for row in r['cells'])}
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
