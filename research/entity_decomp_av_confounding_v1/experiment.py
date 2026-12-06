"""Counterfactual identical mono/video inputs; an independent simulated stereo cue, not real source localization."""
import argparse,hashlib,importlib.util,json,math,pathlib,random,statistics,struct,wave
FPS,SR,T=20,8000,48;N=400;W,H=24,12
def save(p,x):p.write_text(json.dumps(x,separators=(',',':'))+'\n')
def load(p):return json.loads(p.read_text())
def wav(p,x,channels=1):
    with wave.open(str(p),'wb') as w:w.setparams((channels,2,SR,0,'NONE','not compressed'));w.writeframes(struct.pack('<'+'h'*len(x),*x))
def generate(root):
    for sub in ['input','oracle']:(root/sub).mkdir(parents=True,exist_ok=True)
    for seed in [18923,85781]:
        rng=random.Random(seed)
        factors=[(n,c) for n in [0,1] for c in ['reliable','absent','reversed']];rng.shuffle(factors)
        for k,(noise,cue) in enumerate(factors):
            group=f'{seed}-{k}'
            act=[rng.choice([0,1]) for _ in range(16) for __ in range(3)]
            other=[rng.choice([0,1]) for _ in range(16) for __ in range(3)]
            assert len(set(act))==len(set(other))==2
            frames=[];mono=[]
            for t in range(T):
                f=bytearray([25]*(W*H))
                for i,s in enumerate([act,other]):
                    for y in range(3,9):
                        for x in range(2+12*i,10+12*i):f[y*W+x]=60+140*s[t]+rng.randint(-9,9)
                frames.append(f'P5\n{W} {H}\n255\n'.encode()+f)
                mono.extend(int(3300*act[t]*math.sin(2*math.pi*300*j/SR))+rng.randint(-350*noise,350*noise) for j in range(N))
            for latent in [0,1]:
                key=f'{group}-{latent}';d=root/'input'/key;d.mkdir(exist_ok=True)
                for t,f in enumerate(frames):(d/f'{t:03d}.pgm').write_bytes(f)
                wav(d/'mix.wav',mono)
                # Same mono mean exactly, but simulated stereo contrast differs with the hidden source's side.
                sign=(1 if latent==0 else -1)*(1 if cue=='reliable' else -1 if cue=='reversed' else 0)
                lr=[]
                for v in mono:
                    delta=round(.55*sign*v);lr.extend([v+delta,v-delta])
                wav(d/'stereo.wav',lr,2)
                save(d/'clock.json',{'fps_num':FPS,'fps_den':1,'audio_rate':SR,'frame_count':T,'frame_pts':list(range(T)),'regions':[[2,3,10,9],[14,3,22,9]],'band_hz':[300,900]})
                save(root/'oracle'/f'{key}.json',{'group':group,'noise':noise,'cue':cue,'expected':[0,-1] if latent==0 else [-1,-1]})
def infer(root,baseline):
    spec=importlib.util.spec_from_file_location('frozen_av',baseline);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.infer(root)
    for d in sorted((root/'input').iterdir()):
        p=root/'pred'/f'{d.name}.json';z=load(p)
        with wave.open(str(d/'stereo.wav'),'rb') as w:
            assert (w.getnchannels(),w.getsampwidth(),w.getframerate())==(2,2,SR)
            b=w.readframes(w.getnframes());x=struct.unpack('<'+'h'*(len(b)//2),b)
        mono=m.read_wav(d/'mix.wav');assert len(x)==2*len(mono) and all(x[2*i]+x[2*i+1]==2*v for i,v in enumerate(mono))
        # Measure per-band energy for each channel; explicit calibrated left/right observation hypothesis.
        gated=[];contrasts=[]
        for i,f in enumerate([300,900]):
            energies=[]
            for channel in [0,1]:
                a=x[channel::2];e=0
                for t in range(T):
                    vals=a[t*N:(t+1)*N]
                    re=sum(v*math.cos(2*math.pi*f*j/SR) for j,v in enumerate(vals))
                    im=sum(v*math.sin(2*math.pi*f*j/SR) for j,v in enumerate(vals));e+=re*re+im*im
                energies.append(e)
            contrast=(energies[0]-energies[1])/max(1.,sum(energies));contrasts.append(contrast)
            proposed=z['gated'][i];direction=0 if contrast>.3 else 1 if contrast<-.3 else -1
            gated.append(proposed if proposed>=0 and proposed==direction else -1)
        z['stereo_gated']=gated;z['stereo_contrast']=contrasts;save(p,z)
def observed_hash(d):
    h=hashlib.sha256()
    for p in sorted(d.iterdir()):
        if p.name!='stereo.wav':h.update(p.name.encode()+b'\0'+p.read_bytes())
    return h.hexdigest()
def score(root):
    rows=[];groups={}
    for p in sorted((root/'oracle').glob('*.json')):
        d=load(p);q=load(root/'pred'/p.name);groups.setdefault(d['group'],[]).append((observed_hash(root/'input'/p.stem),q['gated'],d['expected']))
        for arm in ['forced','gated','stereo_gated']:
            a=d['expected'];b=q[arm];rows.append({'case':p.stem,'cue':d['cue'],'noise':d['noise'],'arm':arm,'tp':sum(x==y and x>=0 for x,y in zip(a,b)),'fp':sum(y>=0 and x!=y for x,y in zip(a,b)),'fn':sum(x>=0 and x!=y for x,y in zip(a,b)),'unknown':a.count(-1),'correct_unknown':sum(x==y==-1 for x,y in zip(a,b))})
    assert len(rows)==72 and len(groups)==12
    for g,v in groups.items():assert len(v)==2 and v[0][0]==v[1][0] and v[0][1]==v[1][1] and v[0][2]!=v[1][2],g
    def aggregate(r):
        out={k:sum(x[k] for x in r) for k in ['tp','fp','fn','unknown','correct_unknown']};out['f1']=2*out['tp']/max(1,2*out['tp']+out['fp']+out['fn']);out['unknown_rejection']=out['correct_unknown']/out['unknown'];return out
    summary={a:aggregate([r for r in rows if r['arm']==a]) for a in ['forced','gated','stereo_gated']}
    slices={c:{a:aggregate([r for r in rows if r['arm']==a and r['cue']==c]) for a in summary} for c in ['reliable','absent','reversed']}
    result={'scope':'synthetic counterfactual identical mono/video; simulated calibrated stereo side proxy, no actual 3D localization or real audio causality','identical_observation_pairs':len(groups),'rows':rows,'summary':summary,'slices':slices,'hard_gate':slices['reversed']['stereo_gated']['f1']>=.85 and slices['reversed']['stereo_gated']['unknown_rejection']>=.90}
    save(root/'results.json',result);print(json.dumps({k:v for k,v in result.items() if k!='rows'}),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['generate','infer','score']);p.add_argument('root',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path,default=pathlib.Path('baseline.py'));a=p.parse_args()
    if a.stage=='infer':infer(a.root,a.baseline)
    else:globals()[a.stage](a.root)
