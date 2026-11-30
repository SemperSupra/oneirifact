#!/usr/bin/env python3
"""R284 negative, repeated-definition, source/digest and replay oracles."""
import copy
import unittest
from recipe_fit import make_fixture,digest,fit_scene,validate_program,held_metrics,mesh_obj

class RecipeTests(unittest.TestCase):
    def fitted(self,name):
        o,t=make_fixture(name)
        return o,t,fit_scene(o,digest(o))

    def test_repeated_definition_and_missing_top(self):
        _,truth,r=self.fitted('repeated')
        self.assertEqual('PROPOSED_RESEARCH',r['status'])
        self.assertEqual(1,len(r['program']['definitions']))
        self.assertEqual(4,len(r['program']['instances']))
        self.assertEqual(1,len(r['program']['macros']))
        self.assertEqual('scene_assembly',r['program']['mode'])
        self.assertLess(held_metrics(r,truth)['mean_held_surface_abs_sdf_m'],.012)
        self.assertIn('\no post-3\n',mesh_obj(r['program']))

    def test_mixed_sizes_are_not_silently_fused(self):
        _,truth,r=self.fitted('mixed')
        self.assertEqual('PROPOSED_RESEARCH',r['status'])
        self.assertEqual(2,len(r['program']['definitions']))
        self.assertLess(held_metrics(r,truth)['mean_held_surface_abs_sdf_m'],.014)

    def test_near_distinct_is_not_overgeneralized(self):
        _,_,r=self.fitted('near-distinct')
        self.assertEqual('PROPOSED_RESEARCH',r['status'])
        self.assertEqual(3,len(r['program']['definitions']))
        self.assertEqual([],r['program']['macros'])

    def test_unsupported_family_abstains(self):
        _,_,r=self.fitted('unsupported')
        self.assertEqual('ABSTAIN',r['status'])
        self.assertIsNone(r['program'])
        self.assertEqual(['unknown-ring'],r['unknown_objects'])

    def test_source_digest_staleness(self):
        obs,_=make_fixture('repeated');old=digest(obs)
        obs['objects'][0]['points'][0]['xyz'][0]+=.04
        with self.assertRaisesRegex(ValueError,'changed observation source digest'):
            fit_scene(obs,old)

    def test_duplicate_id_and_nan_rejected(self):
        o,_=make_fixture('repeated');o['objects'][1]['id']=o['objects'][0]['id']
        with self.assertRaisesRegex(ValueError,'duplicate'):
            fit_scene(o,digest(o))
        o,_=make_fixture('repeated');o['objects'][0]['points'][0]['xyz'][0]=float('nan')
        with self.assertRaises(ValueError):
            fit_scene(o,'bad')

    def test_wrong_assembly_and_missing_definition(self):
        _,_,r=self.fitted('repeated');p=copy.deepcopy(r['program'])
        p['mode']='csg_union'
        with self.assertRaisesRegex(ValueError,'assembly'):
            validate_program(p)
        p=copy.deepcopy(r['program']);p['instances'][0]['definition']='missing'
        with self.assertRaisesRegex(ValueError,'invalid instance'):
            validate_program(p)
        p=copy.deepcopy(r['program']);p['definitions'][0]['radius']=-1
        with self.assertRaisesRegex(ValueError,'invalid definition'):
            validate_program(p)

    def test_repeatable_serialization(self):
        o,_=make_fixture('repeated');a=fit_scene(o,digest(o));b=fit_scene(o,digest(o))
        self.assertEqual(digest(a),digest(b))
        self.assertTrue(validate_program(a['program']))

if __name__=='__main__':unittest.main()
