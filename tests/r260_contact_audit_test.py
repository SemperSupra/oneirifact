"""Contact diagnostic falsification: a target match/AABB overlap cannot pass it."""
import importlib.util
import math
import unittest
from pathlib import Path
import numpy as np

SPEC=importlib.util.spec_from_file_location('r260_contact_audit',Path(__file__).resolve().parents[1]/'experiments/r260/contact_audit.py')
AUDIT=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(AUDIT)


class SurfaceCrossingTests(unittest.TestCase):
    def setUp(self):
        self.a=np.array([[-1.,-1.,0.],[1.,-1.,0.],[0.,1.,0.]])
        self.b=np.array([[0.,-.5,-1.],[0.,-.5,1.],[0.,.5,0.]])

    def assert_witness(self,a,b,result):
        self.assertEqual(result['kind'],'TRANSVERSE_INTERIOR_CROSSING')
        points=np.array([result['segment_start_m'],result['segment_end_m']])
        for triangle in (a,b):
            normal=np.cross(triangle[1]-triangle[0],triangle[2]-triangle[0]);normal/=np.linalg.norm(normal)
            self.assertLess(np.max(abs((points-triangle[0])@normal)),1e-10)
            for point in points:
                self.assertGreaterEqual(min(AUDIT.barycentric(point,triangle)),-1e-10)
        self.assertAlmostEqual(np.linalg.norm(points[1]-points[0]),result['segment_length_m'],places=10)

    def test_known_one_metre_crossing_and_corrupted_surface(self):
        result=AUDIT.triangle_relation(self.a,self.b)
        self.assert_witness(self.a,self.b,result)
        self.assertAlmostEqual(result['segment_length_m'],1.,places=12)
        # Same source triangle identity, physically separated vertices. A check
        # that merely trusts the old candidate pair or target must fail here.
        altered=self.b+np.array([0.,0.,3.])
        self.assertNotEqual(AUDIT.triangle_relation(self.a,altered)['kind'],'TRANSVERSE_INTERIOR_CROSSING')

    def test_positive_aabb_overlap_is_insufficient(self):
        a=np.array([[0.,0.,0.],[2.,0.,0.],[0.,2.,0.]])
        b=np.array([[1.1,1.1,-1.],[2.,1.1,1.],[1.1,2.,1.]])
        self.assertTrue(np.all(a.max(0)>=b.min(0)) and np.all(b.max(0)>=a.min(0)))
        self.assertNotEqual(AUDIT.triangle_relation(a,b)['kind'],'TRANSVERSE_INTERIOR_CROSSING')

    def test_rigid_coordinate_change_and_winding_do_not_change_crossing(self):
        R=AUDIT.rotation(np.array([.2,-.35,.1,.9]));translation=np.array([12.,-9.,4.])
        for a,b in ((self.a,self.b),(self.a[::-1],self.b),(self.b,self.a)):
            aa=a@R.T+translation;bb=b@R.T+translation
            result=AUDIT.triangle_relation(aa,bb)
            self.assert_witness(aa,bb,result)
            self.assertAlmostEqual(result['segment_length_m'],1.,places=11)

    def test_point_edge_and_coplanar_contact_are_separate(self):
        self.assertNotEqual(AUDIT.triangle_relation(self.a,self.b+[0.,0.,1.])['kind'],'TRANSVERSE_INTERIOR_CROSSING')
        shared_edge=np.array([[-1.,-1.,0.],[1.,-1.,0.],[0.,-2.,1.]])
        self.assertNotEqual(AUDIT.triangle_relation(self.a,shared_edge)['kind'],'TRANSVERSE_INTERIOR_CROSSING')
        same=AUDIT.triangle_relation(self.a,self.a)
        self.assertEqual(same['kind'],'COPLANAR_OVERLAP_HOLD')
        self.assertAlmostEqual(same['projected_overlap_area_m2'],2.,places=12)

    def test_vertex_adjacency_is_not_blanket_exemption(self):
        b=np.array([[-1.,-1.,0.],[.5,0.,1.],[.5,0.,-1.]])
        self.assert_witness(self.a,b,AUDIT.triangle_relation(self.a,b))

    def test_near_plane_vertex_does_not_inflate_strict_segment(self):
        a=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        b=np.array([[.1,.1,-1.],[.1,.8,1.],[.7,.1,.5e-6]])
        self.assert_witness(a,b,AUDIT.triangle_relation(a,b))

    def test_submillimetre_crossing_is_not_silently_filtered(self):
        a=self.a*.0001;b=self.b*.0001
        result=AUDIT.triangle_relation(a,b)
        self.assertEqual(result['kind'],'TRANSVERSE_INTERIOR_CROSSING')
        self.assertAlmostEqual(result['segment_length_m'],.0001,places=12)

    def test_equivalence_requires_original_coordinates_and_full_skin_field(self):
        p=np.zeros((4,3));p[3,0]=1e-14
        j=np.tile(np.arange(12),(4,1));w=np.zeros((4,12));w[:,:9]=1/9
        w[2,8]+=1e-6;w[2,7]-=1e-6
        # Zero-weight slot identity has no effect on the complete skin field.
        j[1,11]=120
        equivalent=AUDIT.GLB.source_equivalence(p,j,w)
        self.assertEqual(equivalent[0],equivalent[1])
        self.assertNotEqual(equivalent[0],equivalent[2])
        self.assertNotEqual(equivalent[0],equivalent[3])

    def test_invalid_and_degenerate_inputs_stay_unaccepted(self):
        self.assertEqual(AUDIT.triangle_relation(self.a,np.zeros((3,3)))['kind'],'DEGENERATE_TRIANGLE_HOLD')
        for bad in (np.full((3,3),np.nan),np.full((3,3),np.inf),np.zeros((2,3))):
            with self.assertRaises(ValueError):AUDIT.triangle_relation(self.a,bad)
        with self.assertRaises(ValueError):AUDIT.triangle_relation(self.a,self.b,eps=-1.)

    @unittest.skipIf(AUDIT.BVHTree is None,'Blender BVH is required for the actual broad-phase control')
    def test_body_object_pair_uses_actual_triangle_test(self):
        body={'skin':0,'node':0,'name':'actual source exterior','triangles':np.array([[0,1,2]]),'regions':['hand.R']}
        prop={'skin':None,'node':1,'name':'actual prop','triangles':np.array([[0,1,2]]),'regions':['rigid_object:actual prop']}
        tree=lambda points:AUDIT.BVHTree.FromPolygons(points.tolist(),[[0,1,2]],all_triangles=True,epsilon=AUDIT.EPSILON_M)
        result=AUDIT.audit_pair(body,prop,self.a,self.b,tree(self.a),tree(self.b),False,AUDIT.EPSILON_M,12)
        self.assertEqual(result['kind'],'BODY_OBJECT')
        self.assertEqual(result['counts']['TRANSVERSE_INTERIOR_CROSSING'],1)
        self.assert_witness(self.a,self.b,result['largest_crossing_witnesses'][0])
        moved=self.b+[0.,0.,3.]
        separated=AUDIT.audit_pair(body,prop,self.a,moved,tree(self.a),tree(moved),False,AUDIT.EPSILON_M,12)
        self.assertEqual(separated['counts'].get('TRANSVERSE_INTERIOR_CROSSING',0),0)

    @unittest.skipIf(AUDIT.BVHTree is None,'Blender BVH is required for the actual broad-phase control')
    def test_participant_pair_is_not_relabelled_as_object_contact(self):
        a={'skin':0,'node':0,'name':'actor-a','triangles':np.array([[0,1,2]]),'regions':['hand.R']}
        b={'skin':1,'node':1,'name':'actor-b','triangles':np.array([[0,1,2]]),'regions':['hand.L']}
        tree=lambda p:AUDIT.BVHTree.FromPolygons(p.tolist(),[[0,1,2]],all_triangles=True,epsilon=AUDIT.EPSILON_M)
        result=AUDIT.audit_pair(a,b,self.a,self.b,tree(self.a),tree(self.b),False,AUDIT.EPSILON_M,12)
        self.assertEqual(result['kind'],'INTER_PARTICIPANT')
        self.assertEqual(result['counts']['TRANSVERSE_INTERIOR_CROSSING'],1)


if __name__=='__main__':unittest.main(argv=[__file__])
