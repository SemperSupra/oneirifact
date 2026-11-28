"""Independent custody controls for the public browser asset boundary."""
import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'gallery'))
from restore_construction_release import restore, read_lock

class ConstructionPackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ROOT / 'site/construction/data'
        cls.lock = read_lock(ROOT / 'gallery/construction-release-lock.json')
        cls.files = {p.name: p.read_bytes() for p in cls.data.iterdir()}

    def archive(self, directory, files=None, extra=None):
        path = directory / 'pack.zip'
        with zipfile.ZipFile(path, 'w') as z:
            for name, raw in sorted((files or self.files).items()):
                i = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0));i.compress_type = zipfile.ZIP_STORED;i.external_attr = 0o100644 << 16;z.writestr(i, raw)
            if extra:
                z.writestr(*extra)
        return path

    def modified_lock(self, archive):
        lock = dict(self.lock);lock['bytes'] = archive.stat().st_size;lock['sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
        with zipfile.ZipFile(archive) as z:
            lock['files'] = len(z.infolist());lock['unpacked_bytes'] = sum(i.file_size for i in z.infolist())
        return lock

    def test_exact_release_bytes_and_readback(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t);archive = self.archive(root)
            self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), self.lock['sha256'])
            restore(archive, self.lock, root / 'out')
            self.assertEqual({p.name: p.read_bytes() for p in (root / 'out').iterdir()}, self.files)

    def test_changed_archive_is_rejected_before_output(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t);archive = self.archive(root);archive.write_bytes(archive.read_bytes() + b'tampered')
            with self.assertRaisesRegex(ValueError, 'digest'):
                restore(archive, self.lock, root / 'out')
            self.assertFalse((root / 'out').exists())

    def test_member_tamper_is_detected_independently_of_archive_digest(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t);files = dict(self.files);files['brick_bridge-source.json'] += b' '
            archive = self.archive(root, files)
            with self.assertRaisesRegex(ValueError, 'Member digest'):
                restore(archive, self.modified_lock(archive), root / 'out')
            self.assertFalse((root / 'out').exists())

    def test_path_traversal_is_rejected_even_with_a_matching_outer_lock(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t);archive = self.archive(root, extra=('../escape.json', b'{}'))
            with self.assertRaisesRegex(ValueError, 'Unsafe archive'):
                restore(archive, self.modified_lock(archive), root / 'out')
            self.assertFalse((root / 'out').exists());self.assertFalse((root / 'escape.json').exists())

    def test_catalog_has_only_expected_geometry_and_public_provenance(self):
        catalog = json.loads(self.files['catalog.json'])
        self.assertEqual(len(catalog['recipes']), 3)
        for row in catalog['recipes']:
            self.assertEqual(row['producer']['blender'], '5.2.4 LTS')
            self.assertEqual(row['qualification']['physical_fit'], 'NOT_QUALIFIED')
            receipt = json.loads(self.files[row['mesh_receipt']])
            self.assertNotIn('compiler_source_commit', receipt)
            for part in receipt['parts']:
                self.assertEqual(part['mesh_audit']['edge_closure'], 'PASS')
                self.assertEqual(part['mesh_audit']['physical_fit'], 'NOT_QUALIFIED')

if __name__ == '__main__':
    unittest.main()
