"""Original synthetic two-section tract experiment; no donor or human speech.
Pressure-release termination; harmonic volume-velocity transfer, not calibrated phonation."""
import cmath, hashlib, itertools, json, math, pathlib, random, struct, sys, wave, xml.etree.ElementTree as ET
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
C=343.; SR=16000; F0=100; N=SR; H=range(1,40)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mm(a,b):return [[sum(a[i][k]*b[k][j] for k in range(2)) for j in range(2)] for i in range(2)]
def transfer(f,L,r,s,loss=.8):
    k=2*math.pi*f/C-1j*loss
    def section(d,z):
        x=cmath.cos(k*d); y=1j*cmath.sin(k*d)
        return [[x,z*y],[y/z,x]]
    return 1/mm(section(L*s,1),section(L*(1-s),1/r))[1][1]
def oracle(f,L,r,s,loss=.8):
    k=2*math.pi*f/C-1j*loss;a=k*L*s;b=k*L*(1-s)
    return 1/(cmath.cos(a)*cmath.cos(b)-cmath.sin(a)*cmath.sin(b)/r)
for L in (.14,.18):
    for f in (100,450,700,1100,2300):
        for s in (.25,.75):
            assert abs(transfer(f,L,1,s)-1/cmath.cos((2*math.pi*f/C-.8j)*L))<1e-10
            assert abs(transfer(f,L,.35,s)-oracle(f,L,.35,s))<1e-10
    q=C/(4*L)
    assert abs(cmath.cos(2*math.pi*q*L/C))<1e-12
def read(p):
    with wave.open(str(p),'rb') as w:
        assert (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes())==(1,2,SR,N)
        return struct.unpack('<%dh'%N,w.readframes(N))
def write(p,samples):
    with wave.open(str(p),'wb') as w:
        w.setparams((1,2,SR,N,'NONE','not compressed'));w.writeframes(struct.pack('<%dh'%N,*samples))
def measure(samples):
    x=samples[3200:12800];n=len(x)
    return [abs(sum(v*cmath.exp(-2j*math.pi*h*F0*j/SR) for j,v in enumerate(x)))*2/n for h in H]
def critique(p,expected):
    a=read(p); observed=measure(a); peak=max(abs(v) for v in a)
    error=max(abs(x-y) for x,y in zip(observed,expected))
    flags=[]
    if peak>=32767:flags.append('CLIPPING')
    if peak<10:flags.append('SILENCE')
    if error>1:flags.append('SPECTRAL_MISMATCH')
    return {'flags':flags,'peak_pcm':peak,'max_harmonic_error_pcm':error,'harmonic_amplitudes_pcm':observed}
design=list(itertools.product((.14,.18),(.35,1.),(.25,.75)))
random.Random(24288).shuffle(design)
design += [design[0],design[-1],(.16,.675,.5),(.16,.675,.5)]
rows=[]
for i,(L,r,s) in enumerate(design):
    ident='cell-%02d'%i
    v=[transfer(h*F0,L,r,s)/h for h in H]
    assert all(abs(z-oracle(h*F0,L,r,s)/h)<1e-10 for h,z in zip(H,v))
    gain=22000/sum(map(abs,v));expected=[gain*abs(z) for z in v]
    samples=[round(gain*min(1,j/1600,(N-1-j)/1600)*sum((z*cmath.exp(2j*math.pi*h*F0*j/SR)).real for h,z in zip(H,v))) for j in range(N)]
    wav=out/(ident+'.wav');write(wav,samples);qa=critique(wav,expected);assert not qa['flags'],qa
    freqs=list(range(100,4001,5)); response=[abs(transfer(f,L,r,s)) for f in freqs]
    assert all(math.isfinite(x) and x>0 for x in response)
    # First local maximum, if any; not an empirically measured formant.
    peaks=[freqs[k] for k in range(1,len(freqs)-1) if response[k]>response[k-1] and response[k]>response[k+1]]
    assert peaks
    mx=max(response);points=' '.join(f'{30+f/4000*580:.6f},{265-160*x/mx:.6f}' for f,x in zip(freqs,response))
    split=30+580*s; ht=20*math.sqrt(r)
    panel=out/(ident+'.svg')
    panel.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="300"><title>{ident}: synthetic two-section tract and normalized transfer</title><rect x="30" y="30" width="{580*s}" height="40" fill="#7898af"/><rect x="{split}" y="{50-ht}" width="{580*(1-s)}" height="{2*ht}" fill="#b69472"/><polyline fill="none" stroke="#304050" points="{points}"/><text x="30" y="290">100–4000 Hz; normalized magnitude; schematic, not anatomy</text></svg>',encoding='utf-8')
    root=ET.parse(panel).getroot();ns={'s':'http://www.w3.org/2000/svg'}
    rect=root.findall('s:rect',ns); p=root.find('s:polyline',ns)
    assert len(rect)==2 and abs(sum(float(x.attrib['width']) for x in rect)-580)<1e-8
    assert abs((float(rect[1].attrib['height'])/float(rect[0].attrib['height']))**2-r)<1e-9
    assert len(p.attrib['points'].split())==len(freqs)
    rows.append({'id':ident,'length_m':L,'area_ratio':r,'junction_fraction':s,'wav':wav.name,'wav_sha256':sha(wav),'svg':panel.name,'svg_sha256':sha(panel),'first_local_peak_hz':peaks[0],'max_transfer':mx,'expected_harmonic_amplitudes_pcm':expected,'qa':qa})
for a,b in [(0,8),(7,9),(10,11)]:
    assert rows[a]['wav_sha256']==rows[b]['wav_sha256']
expected=rows[0]['expected_harmonic_amplitudes_pcm']
negatives={}
for name,vals in [('silence',[0]*N),('clipped',[32767]*N)]:
    p=out/(name+'.wav');write(p,vals);negatives[name]=critique(p,expected)
assert 'SILENCE' in negatives['silence']['flags'] and 'CLIPPING' in negatives['clipped']['flags']
# Select a known distinct geometry result and cross-check wrong spectral assignment.
other=max(rows[1:8],key=lambda x:max(abs(a-b) for a,b in zip(expected,x['expected_harmonic_amplitudes_pcm'])))
negatives['wrong_geometry_audio']=critique(out/other['wav'],expected)
assert 'SPECTRAL_MISMATCH' in negatives['wrong_geometry_audio']['flags']
contrasts={}
for k,lo,hi in [('length_m',.14,.18),('area_ratio',.35,1.),('junction_fraction',.25,.75)]:
    contrasts[k]=sum(x['first_local_peak_hz'] for x in rows[:8] if x[k]==hi)/4-sum(x['first_local_peak_hz'] for x in rows[:8] if x[k]==lo)/4
report={'scope':'SYNTHETIC_ACOUSTIC_ORACLE_ONLY','design_seed':24288,'sample_rate_hz':SR,'cells':rows,'negative_controls':negatives,'first_peak_main_contrasts_hz':contrasts,'limitations':['Pressure release two cylindrical sections, fixed damping, prescribed harmonic source. No vocal fold fluid-structure interaction, nasal branch, radiation impedance or physiological fit.','Sampled spectrum and synthetic SVG dimensions checked; no listening, perceptual VLM or speech content claim.']}
(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'scope':report['scope'],'cells':len(rows),'repeat_pairs':3,'max_harmonic_error_pcm':max(x['qa']['max_harmonic_error_pcm'] for x in rows),'peak_range_hz':[min(x['first_local_peak_hz'] for x in rows),max(x['first_local_peak_hz'] for x in rows)],'contrasts':contrasts,'negative_flags':{k:v['flags'] for k,v in negatives.items()}}))
