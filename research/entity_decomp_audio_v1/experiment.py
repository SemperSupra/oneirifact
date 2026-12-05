"""Public synthetic two-source acoustic waveform separation; not speech or natural sound qualification."""
import argparse, cmath, json, math, pathlib, random, statistics, struct, wave
N,T,SR=64,36,8192
def save(p,x):p.write_text(json.dumps(x,separators=(',',':'))+'\n')
def load(p):return json.loads(p.read_text())
def write(p,x):
    with wave.open(str(p),'wb') as w:
        w.setparams((1,2,SR,0,'NONE','not compressed'));w.writeframes(struct.pack('<'+'h'*len(x),*x))
def read(p):
    with wave.open(str(p),'rb') as w:
        assert (w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,SR)
        b=w.readframes(w.getnframes())
    return list(struct.unpack('<'+'h'*(len(b)//2),b))
def generate(root):
    for sub in ['input','oracle']: (root/sub).mkdir(parents=True,exist_ok=True)
    for seed in [8137,17239]:
        rng=random.Random(seed);fac=[(c,n,h) for c in [0,1] for n in [0,1] for h in [0,1]];rng.shuffle(fac)
        for k,(cross,noise,harm) in enumerate(fac):
            key=f'{seed}-{k}';a=[];b=[];res=[]
            for t in range(T):
                # separate calibration windows followed by concurrent moving sources.
                f0=5+(t//3 if cross else t//12);f1=18-(t//3 if cross else t//18)
                ph0=rng.random()*2*math.pi;ph1=rng.random()*2*math.pi
                for j in range(N):
                    u=0 if 2<=t<4 else round(5000*math.sin(2*math.pi*f0*j/N+ph0)+(1500*math.sin(4*math.pi*f0*j/N+ph0) if harm else 0))
                    v=0 if t<2 else round(4500*math.sin(2*math.pi*f1*j/N+ph1)+(1200*math.sin(4*math.pi*f1*j/N+ph1) if harm else 0))
                    a.append(u);b.append(v);res.append(rng.randint(-noise*1000,noise*1000))
            mix=[x+y+z for x,y,z in zip(a,b,res)]
            write(root/'input'/f'{key}.wav',mix)
            for name,x in [('a',a),('b',b),('res',res)]:write(root/'oracle'/f'{key}-{name}.wav',x)
            save(root/'oracle'/f'{key}.json',{'factors':[cross,noise,harm]})
def spectrum(x):
    return [sum(v*cmath.exp(-2j*math.pi*k*j/N) for j,v in enumerate(x)) for k in range(N)]
def inverse(X):
    return [round(sum(v*cmath.exp(2j*math.pi*k*j/N) for k,v in enumerate(X)).real/N) for j in range(N)]
def infer(root):
    (root/'pred').mkdir(exist_ok=True)
    for p in sorted((root/'input').glob('*.wav')):
        raw=read(p);X=[spectrum(raw[t*N:(t+1)*N]) for t in range(T)]
        initial=[max(range(2,N//2),key=lambda k:abs(X[t][k])) for t in [0,2]]
        for arm in ['fixed','tracked']:
            pos=initial.copy();velocity=[0,0];A=[];B=[];R=[];ambiguous=0
            for t,z in enumerate(X):
                peaks=[k for k in range(2,N//2-1) if abs(z[k])>abs(z[k-1]) and abs(z[k])>abs(z[k+1]) and abs(z[k])>max(abs(v) for v in z)*.15]
                known=0 if t<2 else 1 if t<4 else None
                if arm=='tracked' and known is None:
                    expect=[pos[i]+velocity[i] for i in range(2)]
                    pairs=sorted((abs(a-expect[0])+abs(b-expect[1]),a,b) for a in peaks for b in peaks if a!=b)
                    if pairs and pairs[0][0]<=4 and (len(pairs)==1 or pairs[1][0]>pairs[0][0]+.25):
                        new=list(pairs[0][1:]);velocity=[max(-1,min(1,new[i]-pos[i])) for i in range(2)];pos=new
                    else: ambiguous+=1
                U=[0j]*N;V=[0j]*N
                for k in range(1,N//2):
                    if known is not None: which=known
                    elif arm=='fixed':which=0 if abs(k-initial[0])<abs(k-initial[1]) else 1
                    else:
                        # no forced assignment when harmonic/trajectory hypotheses tie
                        ds=[min(abs(k-q),abs(k-2*q) if 2*q<N//2 else N) for q in pos]
                        if min(ds)>1 or ds[0]==ds[1] or abs(pos[0]-pos[1])<=1:continue
                        which=0 if ds[0]<ds[1] else 1
                    out=U if which==0 else V;out[k]=z[k];out[-k]=z[-k]
                a,b=inverse(U),inverse(V);A.extend(a);B.extend(b)
                R.extend(raw[t*N+j]-a[j]-b[j] for j in range(N))
            for name,x in [('a',A),('b',B),('res',R)]:write(root/'pred'/f'{p.stem}-{arm}-{name}.wav',x)
            save(root/'pred'/f'{p.stem}-{arm}.json',{'ambiguous_windows':ambiguous})
def sisdr(s,x):
    dot=sum(a*b for a,b in zip(s,x));ss=sum(a*a for a in s);alpha=dot/ss
    target=alpha*alpha*ss;err=sum((b-alpha*a)**2 for a,b in zip(s,x))
    return 10*math.log10(max(target,1e-8)/max(err,1e-8))
def score(root):
    rows=[]
    for p in sorted((root/'oracle').glob('*.json')):
        a,b,r=[read(root/'oracle'/f'{p.stem}-{q}.wav') for q in ['a','b','res']]
        m=read(root/'input'/f'{p.stem}.wav');assert all(x+y+z==u for x,y,z,u in zip(a,b,r,m))
        sl=slice(4*N,None);a0,b0,m0=a[sl],b[sl],m[sl]
        for arm in ['fixed','tracked']:
            u,v,z=[read(root/'pred'/f'{p.stem}-{arm}-{q}.wav') for q in ['a','b','res']]
            assert len(u)==len(v)==len(z)==len(m)==N*T
            assert max(abs(x+y+w-q) for x,y,w,q in zip(u,v,z,m))==0
            improve=[sisdr(s,e[sl])-sisdr(s,m0) for s,e in [(a0,u),(b0,v)]]
            rows.append({'case':p.stem,'factors':load(p)['factors'],'arm':arm,'si_sdri_db':statistics.mean(improve),'source_improvements_db':improve,'ambiguous_windows':load(root/'pred'/f'{p.stem}-{arm}.json')['ambiguous_windows'],'mixture_error_pcm':0})
    assert len(rows)==32
    assert sisdr([1,-1,1,-1],[1,-1,1,-1])>sisdr([1,-1,1,-1],[1,1,-1,-1])
    summary={arm:{'mean_si_sdri_db':statistics.mean(x['si_sdri_db'] for x in rows if x['arm']==arm),'hard_mean_db':statistics.mean(x['si_sdri_db'] for x in rows if x['arm']==arm and x['factors']==[1,1,1])} for arm in ['fixed','tracked']}
    result={'scope':'two synthetic blockwise harmonic sources, separate audible calibration windows; no speech/diarization/general audio claims','rows':rows,'summary':summary,'quality_gate':{k:v['hard_mean_db']>=5 for k,v in summary.items()}}
    save(root/'results.json',result);print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['generate','infer','score']);p.add_argument('root',type=pathlib.Path);a=p.parse_args();globals()[a.stage](a.root)
