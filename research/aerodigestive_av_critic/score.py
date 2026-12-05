"""Join observer receipt with held-out original schematic truth only now."""
import json,pathlib,sys
out=pathlib.Path(sys.argv[1]);truth=json.loads((out/'withheld-truth.json').read_text());obs=json.loads((out/'observations.json').read_text())
by={x['file']:x for x in obs};assert len(by)==len(truth)==7
results=[]
for t in truth:
 r=by[t['file']];assert r['sha256']==t['sha256'];assert r['status']==t['expected'],(t,r)
 if t['shift_ms']:assert 'CLOCK_OFFSET' in r['flags'] and all(abs(x-t['shift_ms'])<=10 for x in r['onset_offsets_ms'])
 if t['mode']=='mute':assert 'AUDIO_EVENT_STRUCTURE_MISSING' in r['flags']
 if t['mode']=='internal':assert 'INTERNAL_EXTERNAL_STATE_CONTRADICTION' in r['flags']
 if t['mode']=='flicker':assert 'NO_EXPECTED_VISIBLE_EVENT_STRUCTURE' in r['flags']
 results.append({'id':t['id'],'status':r['status'],'offset_ms':r['onset_offsets_ms'],'flags':r['flags'],'distinct_frames':r['distinct_decoded_frames']})
receipt={'scope':'SCOPED_ORIGINAL_SYNTHETIC_AV_CRITIC','cells':results,'limits':['Actual codec decode and independent fixed-region/acoustic envelope checks, not anatomical visualization, phoneme recognition, perceived synchrony or generalized visual/audio reasoning.','Observer fixed known schematic region profile, one source family. Case file names blinded at observer input.']}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
