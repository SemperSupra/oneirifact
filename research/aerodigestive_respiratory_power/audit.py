"""Independently read actual donor-generated PCM (not Go renderer receipts alone)."""
import hashlib,json,math,pathlib,struct,sys,wave
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text())
def read(name):
 f=p/name
 with wave.open(str(f),'rb') as w:
  assert (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes())==(48000,1,2,1920)
  a=struct.unpack('<1920h',w.readframes(1920))
 assert max(map(abs,a))<32767 and any(a)
 return hashlib.sha256(f.read_bytes()).hexdigest(),math.sqrt(sum((x/32767)**2 for x in a)/len(a))
audit=[]
for x in r['rows']:
 n=x['N'];old,oldr=read(f'old-{n}.wav');new,newr=read(f'power-{n}.wav');raw,_=read(f'preview-{n}.wav')
 assert old==x['OldSHA'] and new==x['NewSHA'] and abs(oldr-x['OldRMS'])<2e-5 and abs(newr-x['NewRMS'])<2e-5
 assert abs(x['OldGain']-.2/math.sqrt(n))<1e-12 and abs(x['NewGain']-.2)<1e-12
 audit.append({'n':n,'old_rms_pcm':oldr,'candidate_rms_pcm':newr,'old_sha':old,'candidate_sha':new,'raw_preview_sha':raw})
assert len({x['old_sha'] for x in audit})==4 and len({x['raw_preview_sha'] for x in audit})==4 and len({x['candidate_sha'] for x in audit})==1
assert r['fixture_partition_trials']==68
(p/'independent-audit.json').write_text(json.dumps(audit,indent=2)+'\n')
print(json.dumps({'scope':r['scope'],'fixtures':r['original_fixtures'],'trials':r['fixture_partition_trials'],'old_gains':[x['OldGain'] for x in r['rows']],'candidate_gains':[x['NewGain'] for x in r['rows']],'old_rms':[x['old_rms_pcm'] for x in audit],'candidate_rms':[x['candidate_rms_pcm'] for x in audit],'raw_preview_unique':4,'candidate_sha':audit[0]['candidate_sha']}))
