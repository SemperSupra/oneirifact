"""Independent measurement of immutable published source GLBs; no Blender targets."""
import copy, hashlib, importlib.util, json, math, sys
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
SITE=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'site'
OUTPUT=Path(sys.argv[2]) if len(sys.argv)>2 else None
sys.path.insert(0,str(ROOT/'experiments/r255/extensions/vendor/r246_native'))
from gltf import parse,read,worlds
spec=importlib.util.spec_from_file_location('oracle',ROOT/'tests/motion_reference.py')
oracle=importlib.util.module_from_spec(spec);spec.loader.exec_module(oracle)

def posed_world(d,b,a,t):
    out=copy.deepcopy(d)
    for channel in a['channels']:
        sampler=a['samplers'][channel['sampler']];times=read(d,b,sampler['input'])[:,0]
        values=read(d,b,sampler['output']);i=max(0,min(len(times)-1,np.searchsorted(times,t,side='right')-1));j=min(i+1,len(times)-1);v=values[i].astype(float)
        if i!=j:
            f=float(np.clip((t-times[i])/(times[j]-times[i]),0,1));u=values[j].astype(float)
            if channel['target']['path']=='rotation':
                dot=float(v@u)
                if dot<0:u=-u;dot=-dot
                if dot>.9995:v=v+f*(u-v)
                else:
                    angle=math.acos(min(1,dot));v=(math.sin((1-f)*angle)*v+math.sin(f*angle)*u)/math.sin(angle)
                v/=np.linalg.norm(v)
            else:v=v+f*(u-v)
        out['nodes'][channel['target']['node']][channel['target']['path']]=v.tolist()
    return worlds(out)[0]

def unit(v):return v/np.linalg.norm(v)

report={'schema':'oneirifact.r260.published-technique-diagnosis/v1','source':'actual saved GLB animation and named source joints','products':[]}
for file,clip in [('r255-exercise-dance-v2/push_up/motion.glb','push_up'),('motion-r253-v2/r246-male155flat/model.glb','swimming_front_crawl'),('motion-r253-v2/r246-female185flat/model.glb','swimming_front_crawl')]:
    path=SITE/'motion/data'/file;raw=path.read_bytes();d,b=parse(raw);a=next(a for a in d['animations'] if a['name']==clip)
    names=[n['name'].split('__')[-1] for n in d['nodes'][:163]];I=lambda n:names.index(n)
    duration=max(float(read(d,b,s['input'])[-1,0]) for s in a['samplers']);rows=[]
    for t in np.linspace(0,duration,49):
        W=posed_world(d,b,a,t);P=lambda n:W[I(n),:3,3];sides={}
        for s,sign in [('L',1),('R',-1)]:
            wrist=P('wrist.'+s);shoulder=P('upperarm01.'+s);elbow=P('lowerarm01.'+s)
            forward=unit(P('finger3-1.'+s)-wrist);across=unit(P('finger2-1.'+s)-P('finger5-1.'+s));normal=sign*unit(np.cross(forward,across))
            sides[s]={'wrist_m':wrist.tolist(),'shoulder_m':shoulder.tolist(),'elbow_m':elbow.tolist(),'forward':forward.tolist(),'palmar_normal':normal.tolist(),'palm_down_cosine':float(normal@[0,-1,0]),'shoulder_wrist_m':float(np.linalg.norm(wrist-shoulder)),'elbow_flexion_deg':float(180-math.degrees(math.acos(np.clip(unit(shoulder-elbow)@unit(wrist-elbow),-1,1))))}
        rows.append({'time_s':float(t),'sides':sides})
    summary={}
    for s in ['L','R']:
        wrist=np.array([r['sides'][s]['wrist_m'] for r in rows]);shoulder=np.array([r['sides'][s]['shoulder_m'] for r in rows]);offset=wrist-shoulder
        summary[s]={'palmar_down_cosine_range':[min(r['sides'][s]['palm_down_cosine'] for r in rows),max(r['sides'][s]['palm_down_cosine'] for r in rows)],'wrist_relative_to_shoulder_axis_ranges_m':np.ptp(offset,axis=0).tolist(),'reach_distance_range_m':[min(r['sides'][s]['shoulder_wrist_m'] for r in rows),max(r['sides'][s]['shoulder_wrist_m'] for r in rows)],'elbow_flexion_range_deg':[min(r['sides'][s]['elbow_flexion_deg'] for r in rows),max(r['sides'][s]['elbow_flexion_deg'] for r in rows)]}
    report['products'].append({'path':file,'sha256':hashlib.sha256(raw).hexdigest(),'clip':clip,'duration_s':duration,'summary':summary,'samples':rows})
if OUTPUT:
    OUTPUT.parent.mkdir(parents=True,exist_ok=True);OUTPUT.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps([{k:v for k,v in p.items() if k!='samples'} for p in report['products']],indent=2))
