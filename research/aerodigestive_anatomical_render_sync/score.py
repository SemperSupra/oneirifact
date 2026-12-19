import json,sys,pathlib,hashlib
p=pathlib.Path(sys.argv[1]);t=json.loads((p/'withheld-truth.json').read_text());o=json.loads((p/'observations.json').read_text());src=json.loads((p/'source-frames.json').read_text());r=json.loads((p/'render-source.json').read_text())
by={x['file']:x for x in o};assert len(by)==len(t)==6
rows=[]
for x in t:
 a=by[x['file']];assert a['sha256']==x['sha256'] and a['meter']==[f['int_meter'] for f in src['frames']]
 assert a['status']==x['expected'],(x['id'],a['flags'],a['max_changed_geometry_pixels'],a['max_internal_panel_delta_pixels'])
 if x['lag_frames']:assert a['best_lag_ms']==x['lag_frames']*20 and 'CLOCK_OFFSET' in a['flags']
 if x['mode']=='freeze':assert 'CANDIDATE_RASTER_MOTION_MISSING' in a['flags']
 if x['mode']=='copy_original':assert 'INTERNAL_PANELS_IDENTICAL' in a['flags']
 if x['mode']=='mute':assert 'AUDIO_MISSING' in a['flags']
 if x['id']=='aligned':assert a['zero_lag_rms']<.01 and a['max_internal_panel_delta_pixels']>10
 rows.append({**{k:a[k] for k in ('status','best_lag_ms','zero_lag_rms','unique_geometry_frames','max_changed_geometry_pixels','max_internal_panel_delta_pixels','flags')},'id':x['id']})
products=[dict(file=f.name,bytes=f.stat().st_size,sha256=hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(p.glob('aligned-*'))]
receipt=dict(scope='ACTUAL_SOURCE_GEOMETRY_RASTER_CLOCK_DIAGNOSTIC_ONLY',source=r,source_frames=len(src['frames']),clips=rows,decoded_frames=sum(x['frames'] for x in o),decoded_audio_samples=sum(x['audio_samples'] for x in o),review_products=products,limits=['Actual admitted source-derived exterior profile and two oral components; separate geometry, fixed orthographic painter, not validated occlusion/anatomical morphology or tissue mechanics.','Pixel-region and sonification clock checks are deterministic layout-specific diagnostics, not human speech, perception or generalized visual critic. MP4 review derivative unscored. No raw geometry archived.'])
(p/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
