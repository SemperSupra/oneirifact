"""Run with Blender: --background --python this.py -- INPUT OUTPUT [--case=...].

Measures the actual admitted native exterior and named joint positions. Source
targets alone cannot pass this witness. Local 4.3 preflight is explicitly distinct
from the canonical pinned public 5.2.4 production qualification.
"""
import hashlib
import json
import math
import sys
from pathlib import Path
import numpy as np
import bpy

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'experiments/r260'))
from motion_technique import ACTIVITIES, PUSHUPS, SWIMMING, PERIOD, DURATION, sample
from technique_runtime import Actor
from runtime import merge_export

def plain(v):
    if isinstance(v,np.ndarray):return v.tolist()
    if isinstance(v,dict):return {k:plain(x) for k,x in v.items()}
    if isinstance(v,(list,tuple)):return [plain(x) for x in v]
    if isinstance(v,np.generic):return v.item()
    return v

args=sys.argv[sys.argv.index('--')+1:]
inputs=Path(args[0]);out=Path(args[1]);out.mkdir(parents=True,exist_ok=True)
cases=[next((a.split('=',1)[1] for a in args if a.startswith('--case=')),'female185flat')]
activities=[a for a in ACTIVITIES if not any(v.startswith('--only=') for v in args) or a==next(v.split('=',1)[1] for v in args if v.startswith('--only='))]
report={'schema':'oneirifact.r260.native-technique-preflight/v1','blender_version':bpy.app.version_string,
        'qualification':'CANONICAL_NATIVE' if bpy.app.version[:3]==(5,2,4) else 'LOCAL_PREFLIGHT_ONLY',
        'source_preservation':'original Actor importer, 163 joints, 13380 source vertices, 26756 triangles, three weight sets and nine positive influences',
        'cases':[],'failures':[]}
for case in cases:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    actor=Actor(inputs/case,'technique-source',(.24,.49,.58))
    (out/(case+'-technique-meta.json')).write_text(json.dumps(plain(actor.meta),indent=2)+'\n')
    result={'case':case,'source_bind_sha256':actor.meta['source_bind_sha256'],'activities':[]}
    for activity in activities:
        actor.poses=[];actor.worlds=[];actor.rows=[];actor.times=[];actor.raw_crossings=[]
        phases=[0.,.08,.16,.24,.31,.38,.43,.50,.55,.61,.68,.75,.80,.86,.92,1.]
        rows=[];cpu_error=0.;first=None;end=None
        for i,phase in enumerate(phases):
            t=phase*PERIOD[activity]
            f=sample(actor.meta,activity,t);actor.stage(f);row=actor.arms(record=True)
            geom=actor.geometry();assert np.isfinite(geom).all()
            if i in (0,len(phases)//2,len(phases)-1):
                expected=actor.e['cpu_skin'](actor.worlds[-1]);cpu_error=max(cpu_error,float(np.linalg.norm(expected-geom,axis=1).max()))
                assert cpu_error<5e-5,(activity,'complete source LBS',cpu_error)
            centered=geom-geom.mean(axis=0)
            if i==0:first=centered.copy()
            if i==len(phases)-1:end=centered.copy()
            if activity=='push_up':
                for side in ('L','R'):
                    if row['hands'][side]['palmar_down_cosine']<.999:report['failures'].append([activity,t,side,'palm not down'])
                    if row['hands'][side]['forward'][2]<.999:report['failures'].append([activity,t,side,'fingers not forwards'])
            if activity in ('push_up','push_up_fingertips'):
                for side in ('L','R'):
                    tips=list(row['hands'][side]['fingertip_min_y_m'].values())
                    if min(tips)<-.001 or max(tips)>.008:report['failures'].append([activity,t,side,'five source fingertip pads do not share support plane',tips])
                    if activity=='push_up_fingertips' and row['hands'][side]['regions']['palm']['min_y_m']<.015:
                        report['failures'].append([activity,t,side,'fingertip variant did not lift the source palm'])
            if activity=='push_up_fists':
                for side in ('L','R'):
                    if row['hands'][side]['regions']['knuckles']['min_y_m']>.008:
                        report['failures'].append([activity,t,side,'fist did not support on actual knuckle region'])
            if activity in PUSHUPS and row['whole_skin_min_y_m']<-.003:
                report['failures'].append([activity,t,'source skin below support plane',row['whole_skin_min_y_m']])
            rows.append(row)
        summary={'activity':activity,'samples':len(rows),'maximum_complete_source_lbs_error_m':cpu_error,
                 'cycle_shape_closure_m':float(np.linalg.norm(first-end,axis=1).max()),
                 'whole_skin_min_y_m':min(r['whole_skin_min_y_m'] for r in rows),
                 'maximum_wrist_target_error_m':max(r['target_errors_m']['wrist.'+s] for r in rows for s in ('L','R')),
                 'hands':{}}
        for side in ('L','R'):
            arm=actor.meta['arm_lengths_m'][side]
            values=[r['hands'][side] for r in rows];offset=np.array([np.array(r['wrist_m'])-r['shoulder_m'] for r in values])
            summary['hands'][side]={'palmar_down_cosine_range':[min(r['palmar_down_cosine'] for r in values),max(r['palmar_down_cosine'] for r in values)],
                'elbow_flexion_deg_range':[math.degrees(min(r['elbow_flexion_rad'] for r in values)),math.degrees(max(r['elbow_flexion_rad'] for r in values))],
                'reach_fraction_range':[float(np.linalg.norm(offset,axis=1).min()/arm),float(np.linalg.norm(offset,axis=1).max()/arm)],
                'wrist_relative_axis_ranges_m':np.ptp(offset,axis=0).tolist(),
                'whole_hand_clearance_range_m':[min(r['whole_hand_min_y_m'] for r in values),max(r['whole_hand_min_y_m'] for r in values)],
                'region_min_clearance_ranges_m':{region:[min(r['regions'][region]['min_y_m'] for r in values),max(r['regions'][region]['min_y_m'] for r in values)] for region in ('palm','knuckles','fingertips')}}
        if '--export' in args:
            folder=out/case/activity;folder.mkdir(parents=True,exist_ok=True)
            actor.bake(activity);summary['export']=merge_export([actor],activity,[],folder/'motion.glb')
        result['activities'].append(summary)
        (out/(case+'-'+activity+'-samples.json')).write_text(json.dumps(plain(rows),indent=2)+'\n')
        print('R260_TECHNIQUE',json.dumps(plain(summary)),flush=True)
    report['cases'].append(result)
report['status']='PASS_LOCAL_PREFLIGHT' if not report['failures'] else 'FAIL_OBSERVED_GEOMETRY'
(out/'qualification.json').write_text(json.dumps(plain(report),indent=2)+'\n')
print('R260_FINAL',json.dumps({'status':report['status'],'failures':report['failures']}),flush=True)
if report['failures']:raise AssertionError('Actual technique geometry failed; negative evidence retained')
