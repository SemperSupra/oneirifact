"""Candidate two-source speech separation; synthetic eSpeak voices; restricted tensor-only model load."""
import argparse, hashlib, json, pathlib, subprocess, time, resource, wave
import numpy as np
from scipy.signal import resample_poly,stft,istft
from scipy.io import wavfile
REV="eb43c5bfbb2aa654630adbf849373bcec0a20ed4"
HASHES={"encoder.ckpt":"740d082e75b92370bc12f176d5b5554f6383cf8bc607da8ac8a550255987ed4a","decoder.ckpt":"05340634088efb00ec448f548af107d5d932057ea214dd64497f34106247e184","masknet.ckpt":"f54762647082a8fe75a1cacc6c3d463b967223fc77c836cc4fb8ca2a272d9a75"}
SR=8000;N=16000
def save(p,x):p.write_text(json.dumps(x,separators=(',',':'))+'\n')
def load(p):return json.loads(p.read_text())
def synth(path,voice,text):
    subprocess.run(['espeak-ng','-v',voice,'-s','165','-w',str(path),text],check=True)
    with wave.open(str(path),'rb') as w:
        assert w.getnchannels()==1 and w.getsampwidth()==2
        sr=w.getframerate();a=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(np.float32)/32768
    from math import gcd
    g=gcd(sr,SR);a=resample_poly(a,SR//g,sr//g)
    nz=np.flatnonzero(abs(a)>.007);assert len(nz)>100,(voice,'empty synthesis')
    a=a[nz[0]:nz[-1]+1][:12000];a=np.pad(a,(0,max(0,12000-len(a))))
    return (a*.10/max(.001,float(np.sqrt(np.mean(a*a))))).astype(np.float32)
def generate(root):
    for sub in ['input','oracle']: (root/sub).mkdir(parents=True,exist_ok=True)
    texts={'en':('The garden opens early.','The blue train leaves now.'),'de':('Der Garten ist heute offen.','Der blaue Zug fährt jetzt.'),'th':('วันนี้อากาศดี','รถไฟกำลังออกจากสถานี')}
    for lang,phrases in texts.items():
        a=synth(root/'oracle'/f'{lang}-a-original.wav',lang+'+m3',phrases[0]);b=synth(root/'oracle'/f'{lang}-b-original.wav',lang+'+f2',phrases[1])
        rng=np.random.default_rng({'en':7291,'de':7219,'th':9923}[lang])
        for overlap in [0,1]:
            for noise in [0,1]:
                key=f'{lang}-{overlap}{noise}'
                s=np.zeros((2,N),np.float32);s[0,:len(a)]=a
                offset=0 if overlap else 4000;s[1,offset:offset+len(b)]=b
                r=rng.normal(0,.018 if noise else 0,N).astype(np.float32)
                mix=s.sum(0)+r
                np.savez_compressed(root/'input'/f'{key}.npz',mix=mix)
                np.savez_compressed(root/'oracle'/f'{key}.npz',sources=s,residual=r)
                wavfile.write(root/'input'/f'{key}.wav',SR,mix)
def acquire(root,modeldir):
    from huggingface_hub import snapshot_download,model_info
    info=model_info('speechbrain/sepformer-libri2mix',revision=REV)
    assert info.sha==REV and info.card_data.license=='apache-2.0'
    modeldir.mkdir(parents=True,exist_ok=True)
    snapshot_download(info.id,revision=REV,local_dir=str(modeldir),allow_patterns=list(HASHES),max_workers=2)
    files={}
    for name,expected in HASHES.items():
        p=modeldir/name;actual=hashlib.file_digest(p.open('rb'),'sha256').hexdigest();assert actual==expected
        files[name]={'sha256':actual,'bytes':p.stat().st_size}
    save(root/'model-receipt.json',{'id':info.id,'revision':REV,'license':'apache-2.0','files':files,'risk':'PICKLE_BACKED_RESTRICTED_TENSOR_LOAD_ONLY','approval':'RESEARCH_CANDIDATE_ONLY'})
def infer(root,modeldir):
    import torch
    from speechbrain.lobes.models.dual_path import Encoder,Decoder,SBTransformerBlock,Dual_Path_Model
    torch.manual_seed(0);torch.set_num_threads(2)
    # Construct only the reviewed architecture locally; never execute upstream YAML.
    def block():return SBTransformerBlock(num_layers=8,d_model=256,nhead=8,d_ffn=1024,dropout=0,use_positional_encoding=True,norm_before=True)
    enc=Encoder(kernel_size=16,out_channels=256)
    mask=Dual_Path_Model(in_channels=256,out_channels=256,intra_model=block(),inter_model=block(),num_layers=2,norm='ln',K=250,num_spks=2,skip_around_intra=True,linear_layer_after_inter_intra=False)
    dec=Decoder(in_channels=256,out_channels=1,kernel_size=16,stride=8,bias=False)
    for name,mod in [('encoder.ckpt',enc),('masknet.ckpt',mask),('decoder.ckpt',dec)]:
        path=modeldir/name;assert hashlib.file_digest(path.open('rb'),'sha256').hexdigest()==HASHES[name]
        obj=torch.load(path,map_location='cpu',weights_only=True)
        assert isinstance(obj,dict) and set(obj)==set(mod.state_dict())
        for k,v in obj.items():
            assert isinstance(v,torch.Tensor) and v.shape==mod.state_dict()[k].shape and torch.isfinite(v).all(),k
        mod.load_state_dict(obj,strict=True);mod.eval()
    (root/'pred').mkdir(exist_ok=True)
    for p in sorted((root/'input').glob('*.npz')):
        mix=np.load(p,allow_pickle=False)['mix'];started=time.monotonic()
        with torch.inference_mode():
            z=enc(torch.from_numpy(mix[None,:]));m=mask(z)
            out=[]
            for i in range(2):
                y=dec(z*m[i]).reshape(-1).cpu().numpy()
                y=np.pad(y,(0,max(0,N-len(y))))[:N]
                out.append(y)
            out=np.stack(out)
        assert out.shape==(2,N) and np.isfinite(out).all()
        f,t,Z=stft(mix,fs=SR,nperseg=256,noverlap=192)
        simple=[]
        for high in [False,True]:
            keep=(f>=500) if high else (f<500)
            _,y=istft(Z*keep[:,None],fs=SR,nperseg=256,noverlap=192)
            simple.append(np.pad(y,(0,max(0,N-len(y))))[:N])
        simple=np.stack(simple)
        np.savez_compressed(root/'pred'/p.name,sepformer=out,freq_split=simple,mixture_duplicate=np.stack([mix,mix]),residual=mix-out.sum(0))
        for i in range(2):wavfile.write(root/'pred'/f'{p.stem}-stem-{i}.wav',SR,out[i].astype(np.float32))
        wavfile.write(root/'pred'/f'{p.stem}-residual.wav',SR,(mix-out.sum(0)).astype(np.float32))
        print(json.dumps({'case':p.stem,'seconds':round(time.monotonic()-started,3),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}),flush=True)
def sisdr(s,x):
    s=s.astype(np.float64);x=x.astype(np.float64);s-=s.mean();x-=x.mean()
    q=np.dot(s,x)/max(np.dot(s,s),1e-12)*s
    return float(10*np.log10(max(np.dot(q,q),1e-12)/max(np.dot(x-q,x-q),1e-12)))
def score(root):
    rows=[]
    for p in sorted((root/'oracle').glob('*.npz')):
        d=np.load(p,allow_pickle=False);s=d['sources'];mix=np.load(root/'input'/p.name,allow_pickle=False)['mix'];z=np.load(root/'pred'/p.name,allow_pickle=False)
        assert np.max(abs(mix-s.sum(0)-d['residual']))<1e-6
        assert np.max(abs(mix-z['sepformer'].sum(0)-z['residual']))<1e-6
        baseline=np.array([sisdr(v,mix) for v in s])
        for arm in ['mixture_duplicate','freq_split','sepformer']:
            est=z[arm];assert est.shape==s.shape
            options=[np.array([sisdr(s[i],est[j]) for i,j in enumerate(perm)]) for perm in [[0,1],[1,0]]]
            best=max(options,key=lambda o:o.mean())
            rows.append({'case':p.stem,'arm':arm,'si_sdri_db':float((best-baseline).mean()),'worst_source_db':float((best-baseline).min())})
    assert len(rows)==36
    arms=['mixture_duplicate','freq_split','sepformer']
    summary={a:{'mean_db':float(np.mean([r['si_sdri_db'] for r in rows if r['arm']==a])),'hard_db':float(np.mean([r['si_sdri_db'] for r in rows if r['arm']==a and r['case'].endswith('11')])),'per_language':{lang:float(np.mean([r['si_sdri_db'] for r in rows if r['arm']==a and r['case'].startswith(lang)])) for lang in ['en','de','th']}} for a in arms}
    result={'scope':'12 mixtures of 6 original synthetic utterances, repeated within language blocks; permutation-invariant score only, not diarization, source identity or real speech','rows':rows,'summary':summary,'hard_gate':{a:v['hard_db']>=5 for a,v in summary.items()}}
    save(root/'results.json',result);print(json.dumps({k:v for k,v in result.items() if k!='rows'}),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['generate','acquire','infer','score']);p.add_argument('root',type=pathlib.Path);p.add_argument('--modeldir',type=pathlib.Path,default=pathlib.Path('model'));a=p.parse_args()
    if a.stage=='acquire':acquire(a.root,a.modeldir)
    elif a.stage=='infer':infer(a.root,a.modeldir)
    else:globals()[a.stage](a.root)
