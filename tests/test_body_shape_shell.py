"""The delivered app changes independently of the immutable adult release."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'gallery'))
from human_shell import apply_morph_shell


class BodyShapeShellTests(unittest.TestCase):
    def test_source_owned_controller_preserves_restored_release(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            source = '<!doctype html><head><meta http-equiv="Content-Security-Policy" content="script-src \'self\';"><title>Oneirifact — Shared adult design</title><script type="module" src="app.mjs"></script></head><body><main><h1>Shared adult morphology</h1><model-viewer id="view" alt="Neutral adult design model"></model-viewer><div id="fields"></div></main></body>'
            (dest / 'index.html').write_text(source)
            files = {'app.mjs': b'original controller', 'core.mjs': b'original evaluator', 'basis.bin': b'original geometry', 'rig.json': b'original rig'}
            for name, content in files.items():
                (dest / name).write_bytes(content)
            receipt = apply_morph_shell(dest)
            output = (dest / 'index.html').read_text()
            self.assertNotIn('src="app.mjs"', output)
            self.assertEqual(output.count('src="../human/body-shape-studio.js"'), 1)
            self.assertIn('src="../human/morph-motion.js"', output)
            self.assertIn("script-src 'self' 'wasm-unsafe-eval';", output)
            self.assertIn('id="view"', output)
            self.assertIn('id="fields"', output)
            self.assertEqual(receipt['input_html_sha256'], hashlib.sha256(source.encode()).hexdigest())
            self.assertEqual(receipt['output_html_sha256'], hashlib.sha256(output.encode()).hexdigest())
            self.assertEqual(receipt['controller'], '../human/body-shape-studio.js')
            for name, content in files.items():
                self.assertEqual((dest / name).read_bytes(), content)
            with self.assertRaisesRegex(ValueError, 'already applied'):
                apply_morph_shell(dest)

    def test_duplicate_entry_point_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            (dest / 'index.html').write_text('<head>' + '<script type="module" src="app.mjs"></script>' * 2 + '</head><main>')
            original = (dest / 'index.html').read_bytes()
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                apply_morph_shell(dest)
            self.assertEqual((dest / 'index.html').read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
