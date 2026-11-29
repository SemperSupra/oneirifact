"""Rate-limit counterexamples exercise the real pinned-byte acquisition paths."""
from email.utils import formatdate
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'gallery'))
import pinned_http
import build_life_stage_basis as life
import build_wardrobe_assets as wardrobe


def throttled(value=None, code=429):
    return urllib.error.HTTPError('https://example.invalid/pinned', code, 'rate limit',
                                  {'Retry-After': value} if value is not None else {}, io.BytesIO())


def response(raw, status=200, headers=None):
    result = io.BytesIO(raw)
    result.status, result.headers = status, headers or {}
    return result


class PinnedHttpTests(unittest.TestCase):
    def test_seconds_dates_and_invalid_header_fallback_keep_exact_request(self):
        request = urllib.request.Request('https://example.invalid/pinned', headers={'Range': 'bytes=5-10'})
        for header, delay in [('7', 7), ('0', 0), (formatdate(1700000008, usegmt=True), 8),
                              ('invalid', 2), (None, 2)]:
            with self.subTest(header=header):
                error, good = throttled(header), response(b'pinned')
                with patch.object(pinned_http.urllib.request, 'urlopen', side_effect=[error, good]) as opened, \
                        patch.object(pinned_http.time, 'sleep') as sleep, \
                        patch.object(pinned_http.time, 'time', return_value=1700000000):
                    with pinned_http.open_pinned_url(request) as actual:
                        self.assertEqual(actual.read(), b'pinned')
                self.assertEqual(opened.call_count, 2)
                self.assertTrue(all(c.args[0] is request and c.kwargs == {'timeout': 45} for c in opened.call_args_list))
                sleep.assert_called_once_with(delay)
                self.assertTrue(error.fp.closed)

    def test_required_delay_above_remaining_budget_never_retries_early(self):
        for header in ['61', formatdate(1700000061, usegmt=True), '9' * 400]:
            with self.subTest(header=header):
                error = throttled(header)
                with patch.object(pinned_http.urllib.request, 'urlopen', side_effect=error) as opened, \
                        patch.object(pinned_http.time, 'sleep') as sleep, \
                        patch.object(pinned_http.time, 'time', return_value=1700000000):
                    with self.assertRaises(urllib.error.HTTPError):
                        pinned_http.open_pinned_url('https://example.invalid/pinned')
                self.assertEqual(opened.call_count, 1)
                sleep.assert_not_called()
                self.assertTrue(error.fp.closed)
        errors = [throttled('40'), throttled('21')]
        with patch.object(pinned_http.urllib.request, 'urlopen', side_effect=errors) as opened, \
                patch.object(pinned_http.time, 'sleep') as sleep:
            with self.assertRaises(urllib.error.HTTPError):
                pinned_http.open_pinned_url('https://example.invalid/pinned')
        self.assertEqual(opened.call_count, 2)
        sleep.assert_called_once_with(40)
        self.assertTrue(all(e.fp.closed for e in errors))
        with patch.object(pinned_http.urllib.request, 'urlopen', side_effect=[throttled('30'), throttled('30'), response(b'bounded')]) as opened, \
                patch.object(pinned_http.time, 'sleep') as sleep:
            with pinned_http.open_pinned_url('https://example.invalid/pinned') as actual:
                self.assertEqual(actual.read(), b'bounded')
        self.assertEqual(opened.call_count, 3)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [30, 30])

    def test_persistent_429_exhausts_attempt_budget_and_other_errors_do_not_retry(self):
        errors = [throttled() for _ in range(4)]
        with patch.object(pinned_http.urllib.request, 'urlopen', side_effect=errors) as opened, \
                patch.object(pinned_http.time, 'sleep') as sleep:
            with self.assertRaises(urllib.error.HTTPError):
                pinned_http.open_pinned_url('https://example.invalid/pinned')
        self.assertEqual(opened.call_count, 4)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [2, 4, 8])
        self.assertTrue(all(e.fp.closed for e in errors))
        with patch.object(pinned_http.urllib.request, 'urlopen', side_effect=throttled(code=403)) as opened, \
                patch.object(pinned_http.time, 'sleep') as sleep:
            with self.assertRaises(urllib.error.HTTPError):
                pinned_http.open_pinned_url('https://example.invalid/pinned')
        self.assertEqual(opened.call_count, 1)
        sleep.assert_not_called()

    def member_fixture(self, raw=b'# CC0\nv 0 0 0\n'):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED) as archive:
            archive.writestr('clothes/test.obj', raw)
        info = struct.unpack_from('<4s5H3I2H', stream.getvalue())
        pin = {'name': 'clothes/test.obj', 'local_offset': 0, 'compressed_bytes': len(raw),
               'method': 0, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
               'crc32': zlib.crc32(raw)}
        archive = {'url': 'https://example.invalid/pinned.zip', 'archive_bytes': 20000}
        packed = stream.getvalue().ljust(len(raw) + 4096, b'\0')
        headers = {'Content-Range': f'bytes 0-{len(raw) + 4095}/20000'}
        return raw, pin, archive, packed, headers, 30 + info[-2] + info[-1]

    def test_real_member_range_retries_then_verifies_and_caches_exact_bytes(self):
        raw, pin, archive, packed, headers, _ = self.member_fixture()
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(pinned_http.urllib.request, 'urlopen', side_effect=[throttled('1'), response(packed, 206, headers)]) as opened, \
                patch.object(pinned_http.time, 'sleep'):
            cache = Path(folder)
            self.assertEqual(wardrobe.acquire_member(cache, archive, pin, True), raw)
            self.assertEqual((cache / pin['name']).read_bytes(), raw)
            self.assertEqual(opened.call_count, 2)
            request = opened.call_args.args[0]
            self.assertEqual(request.full_url, archive['url'])
            self.assertEqual(request.get_header('Range'), f'bytes=0-{len(raw) + 4095}')

    def test_real_member_rejects_wrong_range_identity_size_crc_and_content(self):
        raw, pin, archive, packed, headers, offset = self.member_fixture()
        corrupt = bytearray(packed); corrupt[offset + 2] ^= 1
        wrong_name = bytearray(packed); wrong_name[30] ^= 1
        cases = [
            ('status', pin, packed, 200, headers, 'bounded source range'),
            ('range', pin, packed, 206, {'Content-Range': 'bytes 1-2/20000'}, 'bounded source range'),
            ('name', pin, bytes(wrong_name), 206, headers, 'ZIP member identity'),
            ('size', {**pin, 'bytes': len(raw) + 1}, packed, 206, headers, 'source byte count'),
            ('crc', {**pin, 'crc32': pin['crc32'] ^ 1}, packed, 206, headers, 'source CRC'),
            ('content', pin, bytes(corrupt), 206, headers, 'source SHA-256'),
        ]
        for label, test_pin, body, status, test_headers, error in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as folder, \
                    patch.object(pinned_http.urllib.request, 'urlopen', return_value=response(body, status, test_headers)) as opened:
                with self.assertRaisesRegex(ValueError, error):
                    wardrobe.acquire_member(Path(folder), archive, test_pin, True)
                self.assertEqual(opened.call_count, 1)
                self.assertFalse((Path(folder) / pin['name']).exists())

    def test_life_stage_actual_acquisition_retries_and_rejects_corrupted_target(self):
        # All 24 source identities remain distinct; this bounded fixture has zero
        # displacements so its expected full compiled bytes are independently known.
        raw = b'# CC0\n0 0 0 -0\n'
        original = json.loads(life.LOCK.read_text())
        for corrupt in [False, True]:
            with self.subTest(corrupt=corrupt), tempfile.TemporaryDirectory() as folder:
                root = Path(folder); cache = root / 'cache'; cache.mkdir()
                lock = json.loads(json.dumps(original))
                for pin in lock['targets']:
                    pin.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                               git_blob_sha1=hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest())
                    (cache / (pin['name'] + '.target')).write_bytes(raw)
                missing = lock['targets'][0]
                (cache / (missing['name'] + '.target')).unlink()
                expected = bytes(lock['output']['bytes'])
                lock['output']['sha256'] = hashlib.sha256(expected).hexdigest()
                fixture = root / 'lock.json'; fixture.write_text(json.dumps(lock))
                served = raw.replace(b'0 0 0 -0', b'0 1 0 -0') if corrupt else raw
                with patch.object(life, 'LOCK', fixture), \
                        patch.object(pinned_http.urllib.request, 'urlopen', side_effect=[throttled('1'), response(served)]) as opened, \
                        patch.object(pinned_http.time, 'sleep'):
                    if corrupt:
                        with self.assertRaisesRegex(ValueError, 'source SHA-256'):
                            life.compile_basis(cache, root / 'output', True)
                        self.assertFalse((cache / (missing['name'] + '.target')).exists())
                    else:
                        life.compile_basis(cache, root / 'output', True)
                        self.assertEqual((root / 'output' / lock['output']['path']).read_bytes(), expected)
                self.assertEqual(opened.call_count, 2)
                self.assertTrue(opened.call_args.args[0].endswith('/' + missing['path']))


if __name__ == '__main__':
    unittest.main()
