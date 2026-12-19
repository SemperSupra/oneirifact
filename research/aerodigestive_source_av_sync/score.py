import json,math,pathlib,sys
out=pathlib.Path(sys.argv[1]);src=json.loads((out/'source-frames.json').read_text());t=json.loads((out/'withheld-truth.json').read_text());o=json.loads((out/'observations.json').read_text())
assert len(t)==len(o)==7
for f in src['frames']:
 assert f['ext_meter']==math.floor(100*f['exterior_rms_m']/src['maxima']['exterior']+.5)
 assert f['int_meter']==math.floor(100*f['candidate_tongue_rms_m']/src['maxima']['tongue']+.5)
by={x['file']:x for x in o};assert len(by)==7
rows=[]
for x in t:
 r=by[x['file']];assert x['sha256']==r['sha256'] and x['external']==r['external'] and x['internal']==r['internal']
 assert r['status']==x['expected'],(x['id'],r['flags'])
 if x['lag_frames']:assert r['best_lag_frames']==x['lag_frames'] and 'CLOCK_OFFSET' in r['flags'] and r['best_lag_rms']<.01
 if x['mode']=='mute':assert 'AUDIO_MOTION_ENVELOPE_MISSING' in r['flags']
 if x['mode']=='freeze':assert {'EXTERIOR_MOTION_MISSING','INTERNAL_MOTION_MISSING'}<=set(r['flags'])
 if x['mode']=='wrong_internal':assert 'AV_ENVELOPE_MISMATCH' in r['flags']
 if x['mode']=='clipped':assert 'AUDIO_CLIPPING' in r['flags']
 if x['id']=='aligned':
  assert r['zero_lag_rms']<.01 and r['external']==[f['ext_meter'] for f in src['frames']] and r['internal']==[f['int_meter'] for f in src['frames']]
 rows.append({'id':x['id'],'status':r['status'],'best_lag_ms':20*r['best_lag_frames'],'zero_lag_rms':r['zero_lag_rms'],'best_lag_rms':r['best_lag_rms'],'flags':r['flags']})
report={'scope':'ACTUAL_SOURCE_AGGREGATE_DIAGNOSTIC_ENCODED_AV_QA_ONLY','source_frames':len(src['frames']),'source_maxima_m':src['maxima'],'clips':rows,'decoded_frames':sum(r['frames'] for r in o),'decoded_audio_samples':sum(r['audio_samples'] for r in o),'limits':['Actual source geometry scalar summaries on one authored timebase, not an anatomical render, phonation, speech, perception or real human benchmark.','Observer is a fixed known layout and sonification test. MP4 is a review derivative and is not scored. No raw geometry exported.']}
(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
