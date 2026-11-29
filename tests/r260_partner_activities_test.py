"""Measured-source pose contract tests; these do not qualify physical contact."""
import copy
import json
import sys
import unittest
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'experiments/r260'))
import partner_activities as P

SOURCE=json.loads((ROOT/'tests/fixtures/r260-partner-source-metadata.json').read_text())['morphologies']


class PartnerStudies(unittest.TestCase):
    def test_both_source_morphologies_and_proper_frames(self):
        original=copy.deepcopy(SOURCE)
        for metas in (SOURCE,SOURCE[::-1],[SOURCE[0],SOURCE[0]],[SOURCE[1],SOURCE[1]]):
            for activity in P.ACTIVITIES:
                for t in np.linspace(0.,P.DURATION[activity],49):
                    for meta,frame in zip(metas,P.sample_pair(metas,activity,float(t))):
                        for R in [frame['R'],*frame['hand_R'].values(),*frame['foot_R'].values()]:
                            np.testing.assert_allclose(R.T@R,np.eye(3),atol=1e-10)
                            self.assertAlmostEqual(np.linalg.det(R),1.,places=10)
                        for side,_ in P.SIDES:
                            self.assertEqual(frame['finger_angles_rad'][side].shape,(5,3))
                            shoulder=frame['hip']+frame['R']@(np.asarray(meta['shoulders_m'][side])-meta['hip_center_m'])
                            reach=np.linalg.norm(frame['wrist_targets_m'][side]-shoulder)
                            self.assertLessEqual(reach,meta['arm_lengths_m'][side]+1e-6,(activity,t,meta['id'],side,reach))
                            hip=frame['hip']+frame['R']@(np.asarray(meta['hips_m'][side])-meta['hip_center_m'])
                            self.assertLessEqual(np.linalg.norm(frame['feet'][side]-hip),meta['leg_lengths_m'][side]+1e-6)
                        self.assertEqual(frame['technique']['contact_acceptance'],'UNQUALIFIED')
        self.assertEqual(SOURCE,original,'Sampling must not modify any source morphology')

    def test_handshake_and_high_five_use_two_actual_actors(self):
        for activity,t in (('partner_handshake',2.),('partner_high_five',1.4)):
            a,b=P.sample_pair(SOURCE,activity,t)
            envelope=sum(m['hand_frames']['R']['palmar_surface_extent_m'] for m in SOURCE)+.002
            np.testing.assert_allclose(np.linalg.norm(a['palm_targets_m']['R']-b['palm_targets_m']['R']),envelope,atol=1e-12)
            # Normals face each other in world space, despite different source
            # stature, source hand orientation and the opposite body heading.
            na=a['hand_R']['R']@SOURCE[0]['hand_frames']['R']['palmar_normal']
            nb=b['hand_R']['R']@SOURCE[1]['hand_frames']['R']['palmar_normal']
            self.assertLess(np.dot(na,nb),-.999999)
            self.assertEqual(a['hand_contacts'][0]['partner_actor_index'],1)
            self.assertEqual(b['hand_contacts'][0]['partner_actor_index'],0)
            self.assertGreater(len(a['hand_contacts']),0)
            end=P.sample_pair(SOURCE,activity,P.DURATION[activity])
            self.assertTrue(all(not f['hand_contacts'] for f in end),'Release must clear prior hand contact intent')
        original=P.sample_pair(SOURCE,'partner_high_five',1.4)[0]
        taller=P.sample_pair([SOURCE[1],SOURCE[1]],'partner_high_five',1.4)[0]
        self.assertGreater(taller['palm_targets_m']['R'][1],original['palm_targets_m']['R'][1]+.15)

    def test_handoff_has_distinct_ownership_and_shared_visible_object(self):
        for t,phase,roles in ((0.,'sender_only',{'sender'}),(2.,'shared',{'sender','receiver'}),(5.,'receiver_only',{'receiver'})):
            frames=P.sample_pair(SOURCE,'partner_object_handoff',t)
            objects=P.props(SOURCE,'partner_object_handoff',t)
            self.assertEqual(len(objects),1)
            self.assertEqual(objects[0]['contact_phase'],phase)
            self.assertEqual({c['role'] for f in frames for c in f['hand_contacts']},roles)
            for frame in frames:
                self.assertEqual(frame['technique']['props'],objects)
                for c in frame['hand_contacts']:self.assertEqual(c['object_id'],objects[0]['id'])

    def test_dance_connects_opposite_anatomical_hands_with_opposed_normals(self):
        a,b=P.sample_pair(SOURCE,'partner_side_step_dance',3.)
        for side,other in (('L','R'),('R','L')):
            na=a['hand_R'][side]@SOURCE[0]['hand_frames'][side]['palmar_normal']
            nb=b['hand_R'][other]@SOURCE[1]['hand_frames'][other]['palmar_normal']
            self.assertLess(np.dot(na,nb),-.999999)
            extent=SOURCE[0]['hand_frames'][side]['palmar_surface_extent_m']+SOURCE[1]['hand_frames'][other]['palmar_surface_extent_m']+.002
            self.assertAlmostEqual(np.linalg.norm(a['palm_targets_m'][side]-b['palm_targets_m'][other]),extent,places=10)

    def test_ground_targets_stay_fixed_during_declared_stance(self):
        for activity in ('partner_shared_carry','partner_side_step_dance'):
            previous=None
            for t in np.linspace(0.,P.DURATION[activity],241):
                frames=P.sample_pair(SOURCE,activity,float(t))
                if previous:
                    for before,after in zip(previous,frames):
                        for side,_ in P.SIDES:
                            if before['stance'][side] and after['stance'][side]:
                                np.testing.assert_allclose(before['feet'][side],after['feet'][side],atol=1e-12)
                previous=frames

    def test_object_approaches_expose_gap_and_target_finite_faces(self):
        for activity in ('partner_object_handoff','partner_shared_carry'):
            for t in (0.,2.,6.):
                obj=P.props(SOURCE,activity,t)[0]
                center=np.array(obj['position_m']);half=np.array(obj['size_m'])/2
                for frame in P.sample_pair(SOURCE,activity,t):
                    self.assertIn('approach',frame['technique']['study_label'].lower())
                    for contact in frame['hand_contacts']:
                        plane=np.array(contact['object_surface_point_m'])
                        self.assertLessEqual(abs(plane[0]-center[0]),half[0])
                        self.assertLessEqual(abs(plane[1]-center[1]),half[1])
                        self.assertAlmostEqual(abs(plane[2]-center[2]),half[2],places=10)
                        gap=np.linalg.norm(np.array(contact['point_m'])-plane)
                        self.assertAlmostEqual(gap,contact['palm_proxy_offset_from_object_face_m'],places=10)
                        self.assertGreater(gap,.02,'These are disclosed approaches, not a physical grip pass')

    def test_malformed_inputs_cannot_create_a_pose(self):
        for t in (-.01,7.,float('nan'),float('inf')):
            with self.assertRaises(ValueError):P.sample_pair(SOURCE,'partner_handshake',t)
        with self.assertRaises(ValueError):P.sample_pair(SOURCE,'unreviewed_activity',0.)
        with self.assertRaises(ValueError):P.sample_pair(SOURCE[:1],'partner_handshake',0.)
        bad=copy.deepcopy(SOURCE);bad[0]['arm_lengths_m']['R']=float('nan')
        with self.assertRaises(ValueError):P.sample_pair(bad,'partner_handshake',0.)


if __name__=='__main__':unittest.main()
