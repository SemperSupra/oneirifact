"""Analytic geometry and source-custody controls for visibility-only framing."""
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'gallery'))
import anatomy_frames as frames
from human_shell import apply_morph_shell


def glb(points, nodes=None, roots=None):
    binary = b''.join(struct.pack('<fff', *point) for point in points)
    doc = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': roots or [0]}],
           'nodes': nodes or [{'mesh': 0}], 'meshes': [{'primitives': [{'attributes': {'POSITION': 0}}]}],
           'buffers': [{'byteLength': len(binary)}], 'bufferViews': [{'buffer': 0, 'byteLength': len(binary)}],
           # Deliberately false accessor metadata: bounds must use actual values.
           'accessors': [{'bufferView': 0, 'componentType': 5126, 'type': 'VEC3', 'count': len(points), 'min': [0, 0, 0], 'max': [0, 0, 0]}]}
    text = json.dumps(doc).encode(); text += b' ' * (-len(text) % 4)
    return struct.pack('<III', 0x46546c67, 2, 28 + len(text) + len(binary)) + struct.pack('<II', len(text), 0x4e4f534a) + text + struct.pack('<II', len(binary), 0x004e4942) + binary


class FrameTests(unittest.TestCase):
    def test_actual_affine_geometry_not_accessor_metadata(self):
        q = math.sqrt(.5)
        raw = glb([[0, 0, 0], [1, 0, 0], [0, 2, 0], [0, 0, 3]],
                  [{'translation': [10, 20, 30], 'children': [1]}, {'mesh': 0, 'scale': [2, 3, 4], 'rotation': [0, 0, q, q]}])
        bounds, count = frames.glb_bounds(raw)
        self.assertEqual(count, 4)
        for observed, expected in zip(bounds[0] + bounds[1], [4, 20, 30, 10, 22, 42]):
            self.assertAlmostEqual(observed, expected, places=10)

    def test_reject_malformed_geometry_and_graph(self):
        points = [[0, 0, 0], [1, 2, 3]]
        for raw in [glb([[math.nan, 0, 0], [1, 2, 3]]),
                    glb(points, [{'mesh': 0, 'children': [0]}]),
                    glb(points, [{'children': [1, 1]}, {'mesh': 0}]),
                    glb(points, [{'mesh': 0, 'rotation': [0, 0, 0, 2]}]),
                    glb(points)[:-1]]:
            with self.subTest(raw_length=len(raw)), self.assertRaises(ValueError):
                frames.glb_bounds(raw)

    def test_one_body_frame_small_organs_and_unchanged_source(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / 'data'; data.mkdir()
            datasets = []
            originals = {}
            for sex in ('male', 'female'):
                layers = []
                for name, points in [('skin', [[-.4, 0, -.2], [.4, 1.8, .2]]), ('heart', [[0, 1.2, 0], [.05, 1.25, .03]])]:
                    key = sex + '-' + name
                    raw = glb(points); (data / (key + '.glb')).write_bytes(raw); originals[key] = raw
                    layers.append({'id': key, 'file': 'data/' + key + '.glb', 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)})
                datasets.append({'id': sex, 'label': sex + ' reference', 'layers': layers})
            (data / 'catalog.json').write_text(json.dumps({'schema': 'oneirifact.reference-viewer/v1', 'datasets': datasets}))
            result = frames.build(data)
            for sex in ('male', 'female'):
                self.assertEqual(result['layers'][sex + '-heart']['frame'], sex)
                self.assertEqual(result['frames'][sex]['bounds'], [[-.4000000059604645, 0.0, -.20000000298023224], [.4000000059604645, 1.7999999523162842, .20000000298023224]])
                self.assertEqual(result['frames'][sex]['kind'], 'full_donor')
            for key, raw in originals.items():
                self.assertEqual((data / (key + '.glb')).read_bytes(), raw)
            (data / 'male-heart.glb').write_bytes(glb([[0, 0, 0], [9, 9, 9]]))
            with self.assertRaisesRegex(ValueError, 'identity mismatch'):
                frames.build(data)

    def test_separate_references_do_not_inherit_a_sex_frame(self):
        for did, lid in [('pelvis', 'pelvis-historical'), ('digits', 'digit-hand-left'), ('female', 'female-pregnancy-reference')]:
            group, kind, label = frames.frame_group({'id': did, 'label': 'Separate source'}, {'id': lid, 'label': 'Male'})
            self.assertNotIn(group, ['male', 'female'])
            self.assertEqual(kind, 'standalone_reference')
        with self.assertRaisesRegex(ValueError, 'provenance changed'):
            frames.frame_group({'id': 'mammary', 'source': 'an unrelated female donor'}, {'id': 'example'})
        with self.assertRaisesRegex(ValueError, 'provenance changed'):
            frames.frame_group({'id': 'pineal', 'source': 'an unrelated male donor'}, {'id': 'pineal-male'})
        source = {'id': 'pineal', 'source': 'R225 recovered male and female atlas mesh subregions',
                  'source_archive_sha256': '295d65c564c798e6f07ef63ee8e60449920ed62b8e6b42a300ad16c6631ec1ce'}
        for sex in ('male', 'female'):
            group, kind, _ = frames.frame_group(source, {'id': 'pineal-' + sex, 'label': sex})
            self.assertEqual((group, kind), (sex, 'full_donor'))

    def test_shell_overlay_keeps_geometry_and_records_input(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            original = b'<!doctype html><head><title>Oneirifact \xe2\x80\x94 Shared adult design</title></head><body><main><h1>Shared adult morphology</h1></main></body>'
            (dest / 'index.html').write_bytes(original)
            geometry = b'original geometry'; (dest / 'basis.bin').write_bytes(geometry)
            receipt = apply_morph_shell(dest)
            self.assertEqual(receipt['input_html_sha256'], hashlib.sha256(original).hexdigest())
            self.assertEqual((dest / 'basis.bin').read_bytes(), geometry)
            self.assertIn('../human/human.js', (dest / 'index.html').read_text())
            with self.assertRaisesRegex(ValueError, 'already applied'):
                apply_morph_shell(dest)


if __name__ == '__main__':
    unittest.main()
