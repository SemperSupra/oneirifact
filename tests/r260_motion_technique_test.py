"""Pure sampler checks use all three exact admitted source rigs, never stand-ins.

Usage: python tests/r260_motion_technique_test.py /path/to/exact/r255/source-inputs
Native evaluated-vertex qualification is a separate, required witness.
"""
import copy,json,math,sys,unittest
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'experiments/r260'))
sys.path.insert(0,str(ROOT/'experiments/r255/extensions/vendor/r246_native'))
from gltf import parse,read,worlds,sha
from motion_technique import ACTIVITIES,PUSHUPS,SWIMMING,PERIOD,DURATION,sample,hands,hand_frame,hand_rotation,rot

cli_args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
INPUT=Path(cli_args[0]) if __name__=='__main__' and cli_args else None

def metadata(folder):
    meta=json.loads((folder/'case.json').read_text())['morphology']
    raw=(folder/'bound-source.glb').read_bytes();assert sha(raw)==meta['source_bind_sha256']
    d,b=parse(raw);W,_=worlds(d);names=[n['name'] for n in d['nodes'][:163]]
    P=lambda n:W[names.index(n),:3,3]
    for key,name in [('shoulders_m','upperarm01'),('elbows_m','lowerarm01'),('wrists_m','wrist')]:
        meta[key]={s:P(name+'.'+s).tolist() for s in ('L','R')}
    for key,chain in [('arm_lengths_m',('upperarm01','lowerarm01','wrist')),('leg_lengths_m',('upperleg01','lowerleg01','foot'))]:
        meta[key]={s:sum(np.linalg.norm(P(a+'.'+s)-P(b+'.'+s)) for a,b in zip(chain[:-1],chain[1:])) for s in ('L','R')}
    meta['hand_frames']={s:hand_frame(P('wrist.'+s),P('finger2-1.'+s),P('finger3-1.'+s),P('finger5-1.'+s),s) for s in ('L','R')}
    return meta

class SourceTechniqueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if INPUT is None:raise RuntimeError('An exact restored source-input directory is required')
        cls.sources=[metadata(INPUT/case) for case in ('male155flat','female155flat','female185flat')]

    def test_anatomical_chirality_and_two_axis_orientation(self):
        for meta in self.sources:
            for side in ('L','R'):
                f=np.asarray(meta['hand_frames'][side]['forward']);n=np.asarray(meta['hand_frames'][side]['palmar_normal'])
                R=hand_rotation(meta,side,[0,0,1],[0,-1,0])
                np.testing.assert_allclose(R@f,[0,0,1],atol=1e-12)
                np.testing.assert_allclose(R@n,[0,-1,0],atol=1e-12)
                self.assertAlmostEqual(np.linalg.det(R),1.)
                # Deliberately flip the anatomical side. The published
                # female185 push-up has exactly this defect; some other source
                # hand orientations happen to tolerate the old +Z guess.
                wrong=-n
                self.assertLess(float((R@wrong)@[0,-1,0]),-.999)
                if meta['id']=='female185flat':
                    historical=n if n[2]>0 else -n
                    self.assertLess(float((R@historical)@[0,-1,0]),-.999)
                wrong_twist=rot([0,-1,0],math.pi/2)@R
                self.assertLess(float((wrong_twist@f)@[0,0,1]),.01)

    def test_all_phases_finite_rotations_and_source_immutable(self):
        for meta in self.sources:
            before=copy.deepcopy(meta)
            for activity in ACTIVITIES:
                for phase in np.linspace(0,1,33):
                    frame=sample(meta,activity,float(phase*PERIOD[activity]))
                    for R in [frame['R'],*frame['hand_R'].values(),*frame['foot_R'].values()]:
                        np.testing.assert_allclose(R.T@R,np.eye(3),atol=1e-12)
                        self.assertAlmostEqual(np.linalg.det(R),1.)
                    for v in [frame['hip'],*frame['feet'].values()]:self.assertTrue(np.isfinite(v).all())
            self.assertEqual(meta,before)

    def test_supports_and_detailed_variants_are_explicit(self):
        for meta in self.sources:
            for activity in PUSHUPS:
                initial=sample(meta,activity,0.)
                for q in np.linspace(0,1,17):
                    f=sample(meta,activity,float(q*PERIOD[activity]))
                    for s in ('L','R'):
                        np.testing.assert_allclose(f['feet'][s],initial['feet'][s],atol=1e-12)
                        np.testing.assert_allclose(f['wrist_targets_m'][s],initial['wrist_targets_m'][s],atol=1e-12)
                        self.assertLess(f['toe_angles_rad'][s][0],-.9)
                    contacts=hands(meta,f,meta['shoulders_m'])[2]
                    region={'push_up':'palm','push_up_fists':'knuckles','push_up_fingertips':'fingertips'}[activity]
                    self.assertTrue(all(c['actor_part'].startswith(region+'.') for c in contacts))
                if activity=='push_up':self.assertTrue(np.all(initial['finger_angles_rad']['L']==0))
                else:self.assertGreater(float(initial['finger_angles_rad']['L'].max()),.1)

    def test_swimming_distinct_paths_and_morphology(self):
        for meta in self.sources:
            for activity in SWIMMING:
                first=sample(meta,activity,0.);last=sample(meta,activity,PERIOD[activity])
                for s in ('L','R'):
                    np.testing.assert_allclose(first['feet'][s]-first['hip'],last['feet'][s]-last['hip'],atol=1e-12)
                    entry=sample(meta,activity,PERIOD[activity]/2 if s=='R' and activity in ('swimming_front_crawl','swimming_backstroke') else 0.)
                    self.assertGreater(np.linalg.norm(entry['wrist_offsets_body_m'][s])/meta['arm_lengths_m'][s],.97)
                self.assertEqual(first['contacts'],[])
                self.assertEqual(first['technique']['physics'],'NOT_SIMULATED')
            breast=sample(meta,'swimming_breaststroke',.70*PERIOD['swimming_breaststroke'])
            shoulders={s:breast['hip']+breast['R']@(np.asarray(meta['shoulders_m'][s])-meta['hip_center_m']) for s in ('L','R')}
            targets=hands(meta,breast,shoulders)[0]
            # The old <45 mm wrist-centre target made the actual source hands
            # intersect. This source-size contract is necessary, not a contact
            # certificate; evaluated triangle witnesses are tested separately.
            palm_lengths=[np.linalg.norm(np.asarray(meta['hand_frames'][s]['source_middle_m'])
                                         -meta['hand_frames'][s]['source_wrist_m']) for s in ('L','R')]
            self.assertGreater(np.linalg.norm(targets['L']-targets['R']),1.5*min(palm_lengths))
            self.assertLess(np.linalg.norm(targets['L']-targets['R']),meta['shoulder_width_m'])
            crawl=sample(meta,'swimming_front_crawl',.79*PERIOD['swimming_front_crawl'])
            self.assertLess(crawl['wrist_offsets_body_m']['L'][2],-.5*meta['arm_lengths_m']['L'])
            self.assertGreater(crawl['wrist_offsets_body_m']['L'][0],.4*meta['arm_lengths_m']['L'])
            self.assertEqual(crawl['technique']['kicks_per_arm_cycle'],6)
            fly=sample(meta,'swimming_butterfly',.70*PERIOD['swimming_butterfly'])
            self.assertEqual(fly['technique']['kicks_per_arm_cycle'],2)
            np.testing.assert_allclose(fly['wrist_offsets_body_m']['L']*[ -1,1,1],fly['wrist_offsets_body_m']['R'],atol=1e-12)

    def test_invalid_values_rejected(self):
        meta=self.sources[0]
        for activity,t in [('unknown',0.),('push_up',float('nan')),('push_up',float('inf')),('push_up',-.1),('push_up',DURATION['push_up']+.01)]:
            with self.assertRaises(ValueError):sample(meta,activity,t)
        for f,n in [([0,0,0],[0,1,0]),([0,0,1],[0,0,1]),([float('nan'),0,1],[0,1,0])]:
            with self.assertRaises(ValueError):hand_rotation(meta,'L',f,n)

if __name__=='__main__':unittest.main(argv=[__file__])
