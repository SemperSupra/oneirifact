"""Original synthetic common-clock association; observed band activity, not learned audio/visual segmentation."""
import argparse,json,math,pathlib,random,statistics,struct,wave
FPS,SR,T=20,8000,48;N=SR//FPS;W,H=24,12
def save(p,x):p.write_text(json.dumps(x,separators=(',',':'))+'\n')
def load(p):return json.loads(p.read_text())
def write_wav(p,x):
    with wave.open(str(p),'wb') as w:w.setparams((1,2,SR,0,'NONE','not compressed'));w.writeframes(struct.pack('<'+'h'*len(x),*x))
def read_wav(p):
    with wave.open(str(p),'rb') as w:
        assert (w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,SR)
        b=w.readframes(w.getnframes())
    return struct.unpack('<'+'h'*(len(b)//2),b)
def generate(root):
    for sub in ['input','oracle']:(root/sub).mkdir(parents=True,exist_ok=True)
    cases=['single','dual','offscreen','lag','silence','ambiguous','dual_mixed']
    for seed in [51733,92551]:
        rng=random.Random(seed)
        for scenario in cases:
            key=f'{seed}-{scenario}';d=root/'input'/key;d.mkdir(exist_ok=True)
            a=[rng.choice([0,0,1,1]) for _ in range(T//3) for j in range(3)]
            b=[rng.choice([0,0,1,1]) for _ in range(T//3) for j in range(3)]
            c=[rng.choice([0,0,1,1]) for _ in range(T//3) for j in range(3)]
            # Generate independent control, disallow degenerate constant signals.
            assert len(set(a))==len(set(b))==len(set(c))==2
            vis=[a,b];aud=[a,[0]*T];truth=[0,-1]
            if scenario=='dual':aud=[a,b];truth=[0,1]
            if scenario=='offscreen':aud=[c,[0]*T];truth=[-1,-1]
            if scenario=='lag':aud=[[0]*3+a[:-3],[0]*T];truth=[-1,-1]
            if scenario=='silence':aud=[[0]*T,[0]*T];truth=[-1,-1]
            if scenario=='ambiguous':vis=[a,a];aud=[a,[0]*T];truth=[-1,-1]
            if scenario=='dual_mixed':aud=[a,c];truth=[0,-1]
            raw=[]
            for t in range(T):
                frame=bytearray([25]*(W*H))
                for i in range(2):
                    for y in range(3,9):
                        for x in range(2+12*i,10+12*i):
                            frame[y*W+x]=max(0,min(255,60+int(140*vis[i][t])+rng.randint(-9,9)))
                (d/f'{t:03d}.pgm').write_bytes(f'P5\n{W} {H}\n255\n'.encode()+frame)
                for j in range(N):
                    z=sum(int(3500*aud[i][t]*math.sin(2*math.pi*f*j/SR)) for i,f in enumerate([300,900]))+rng.randint(-200,200)
                    raw.append(z)
            write_wav(d/'mix.wav',raw)
            save(d/'clock.json',{'fps_num':FPS,'fps_den':1,'audio_rate':SR,'frame_count':T,'frame_pts':list(range(T)),'regions':[[2,3,10,9],[14,3,22,9]],'band_hz':[300,900]})
            save(root/'oracle'/f'{key}.json',{'case':scenario,'expected':truth})
def corr(a,b):
    if len(a)!=len(b) or len(a)<4:return 0.
    m,n=statistics.mean(a),statistics.mean(b);x=[v-m for v in a];y=[v-n for v in b]
    den=math.sqrt(sum(v*v for v in x)*sum(v*v for v in y))
    return sum(u*v for u,v in zip(x,y))/den if den>1e-9 else 0.
def infer(root):
    (root/'pred').mkdir(exist_ok=True)
    for d in sorted((root/'input').iterdir()):
        c=load(d/'clock.json');assert c['audio_rate']%c['fps_num']==0 and c['frame_pts']==list(range(T))
        raw=read_wav(d/'mix.wav');assert len(raw)==N*T
        v=[[],[]];a=[[],[]]
        for t in range(T):
            hdr,wh,mx,body=(d/f'{t:03d}.pgm').read_bytes().split(b'\n',3)
            assert hdr==b'P5' and wh==f'{W} {H}'.encode() and mx==b'255' and len(body)==W*H
            for i,(x0,y0,x1,y1) in enumerate(c['regions']):
                v[i].append(statistics.mean(body[y*W+x] for y in range(y0,y1) for x in range(x0,x1)))
            for i,f in enumerate(c['band_hz']):
                block=raw[t*N:(t+1)*N]
                re=sum(x*math.cos(2*math.pi*f*j/SR) for j,x in enumerate(block))
                im=sum(x*math.sin(2*math.pi*f*j/SR) for j,x in enumerate(block))
                a[i].append(2*math.hypot(re,im)/N)
        forced=[];gated=[];diagnostics=[]
        for s in a:
            scores=[corr(s,w) for w in v];order=sorted(range(2),key=lambda j:-scores[j])
            forced.append(order[0])
            lag=[]
            for j in range(2):
                for k in range(-4,5):
                    if k<0:r=corr(s[:k],v[j][-k:])
                    elif k>0:r=corr(s[k:],v[j][:-k])
                    else:r=scores[j]
                    lag.append((r,j,k))
            lag.sort(reverse=True);best=lag[0];margin=scores[order[0]]-scores[order[1]]
            # No forced visual owner if silence, weak correlation, tie, or observed lag inconsistent with clock.
            reject= max(s)<500 or scores[order[0]]<.75 or margin<.20 or (best[2]!=0 and best[0]>scores[order[0]]+.08)
            gated.append(-1 if reject else order[0])
            diagnostics.append({'zero_lag_corr':scores,'peak_lag':[best[1],best[2],best[0]],'margin':margin,'max_band_amplitude':max(s)})
        save(root/'pred'/f'{d.name}.json',{'forced':forced,'gated':gated,'diagnostics':diagnostics})
def score(root):
    rows=[]
    for p in sorted((root/'oracle').glob('*.json')):
        d=load(p);pred=load(root/'pred'/p.name)
        for arm in ['forced','gated']:
            q=pred[arm];expected=d['expected'];assert len(q)==2 and all(x in [-1,0,1] for x in q)
            tp=sum(a==b and a>=0 for a,b in zip(expected,q));fp=sum(b>=0 and a!=b for a,b in zip(expected,q));fn=sum(a>=0 and a!=b for a,b in zip(expected,q))
            rows.append({'case':p.stem,'scenario':d['case'],'arm':arm,'tp':tp,'fp':fp,'fn':fn,'correct_unknown':sum(a==b==-1 for a,b in zip(expected,q)),'unknown_count':expected.count(-1),'accepted':sum(x>=0 for x in q)})
    assert len(rows)==28
    summary={}
    for arm in ['forced','gated']:
        r=[x for x in rows if x['arm']==arm]
        s={k:sum(x[k] for x in r) for k in ['tp','fp','fn','correct_unknown','unknown_count','accepted']}
        s['f1']=2*s['tp']/max(1,2*s['tp']+s['fp']+s['fn']);s['unknown_rejection']=s['correct_unknown']/s['unknown_count'];summary[arm]=s
    out={'scope':'synthetic band energies and known visual ROIs, no semantic or real AV model; controlled offscreen and clock negatives','rows':rows,'summary':summary,'gates':{k:v['f1']>=.85 and v['unknown_rejection']>=.90 for k,v in summary.items()}}
    save(root/'results.json',out);print(json.dumps({k:v for k,v in out.items() if k!='rows'}),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['generate','infer','score']);p.add_argument('root',type=pathlib.Path);a=p.parse_args();globals()[a.stage](a.root)
