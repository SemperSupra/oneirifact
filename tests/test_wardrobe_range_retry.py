"""Offline tests for bounded, pinned third-party ZIP member range fetching.

HTTP 429 is transient. Every non-throttling failure remains fail-closed; no
test calls an external host or changes the exact provider byte/CRC contracts.
"""
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gallery"))
import build_wardrobe_assets as wardrobe

ARCHIVE = {"archive_bytes": 280737770}
PIN = {"name": "example.mhclo", "local_offset": 50, "compressed_bytes": 10}


class FakeResponse(io.BytesIO):
    def __init__(self, body, status=206, content_range="bytes 50-4155/280737770"):
        super().__init__(body)
        self.status = status
        self.headers = {"Content-Range": content_range}


def throttled(retry_after="0"):
    return HTTPError(
        "https://example.invalid/asset.zip",
        429,
        "Too Many Requests",
        {"Retry-After": retry_after},
        None,
    )


class PinnedRangeRetryTests(unittest.TestCase):
    def setUp(self):
        self.request = wardrobe.urllib.request.Request(
            "https://example.invalid/asset.zip", headers={"Range": "bytes=50-4155"}
        )

    def test_two_transient_429_then_exact_range_succeeds(self):
        calls = []
        def response(request, timeout):
            calls.append((request.get_header("Range"), timeout))
            if len(calls) < 3:
                raise throttled()
            return FakeResponse(b"XYZ" * 5)
        with patch.object(wardrobe.urllib.request, "urlopen", side_effect=response), \
             patch.object(wardrobe.time, "sleep") as sleep:
            result = wardrobe.pinned_range_read(self.request, ARCHIVE, PIN)
        self.assertEqual(result, b"XYZ" * 5)
        self.assertEqual(calls, [("bytes=50-4155", 45)] * 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertTrue(all(1 <= args.args[0] <= 16 for args in sleep.call_args_list))

    def test_throttle_budget_is_exactly_four_attempts(self):
        with patch.object(wardrobe.urllib.request, "urlopen", side_effect=throttled()), \
             patch.object(wardrobe.time, "sleep") as sleep:
            with self.assertRaises(HTTPError) as captured:
                wardrobe.pinned_range_read(self.request, ARCHIVE, PIN)
        self.assertEqual(captured.exception.code, 429)
        self.assertEqual(sleep.call_count, 3)

    def test_404_fails_closed_immediately(self):
        not_found = HTTPError("https://example.invalid", 404, "Not Found", {}, None)
        with patch.object(wardrobe.urllib.request, "urlopen", side_effect=not_found) as urlopen, \
             patch.object(wardrobe.time, "sleep") as sleep:
            with self.assertRaises(HTTPError):
                wardrobe.pinned_range_read(self.request, ARCHIVE, PIN)
        urlopen.assert_called_once()
        sleep.assert_not_called()

    def test_range_status_and_total_bytes_never_relaxed(self):
        for response in [
            FakeResponse(b"x", status=200),
            FakeResponse(b"x", content_range="bytes 50-4155/999"),
            FakeResponse(b"x", content_range="bytes 50-4156/280737770"),
        ]:
            with self.subTest(response_status=response.status, content_range=response.headers["Content-Range"]), \
                 patch.object(wardrobe.urllib.request, "urlopen", return_value=response):
                with self.assertRaisesRegex(ValueError, "bounded source range"):
                    wardrobe.pinned_range_read(self.request, ARCHIVE, PIN)

    def test_retry_after_numeric_is_capped(self):
        with patch.object(wardrobe.urllib.request, "urlopen", side_effect=[throttled("99999"), FakeResponse(b"x")]), \
             patch.object(wardrobe.time, "sleep") as sleep:
            self.assertEqual(wardrobe.pinned_range_read(self.request, ARCHIVE, PIN), b"x")
        self.assertEqual(sleep.call_count, 1)
        self.assertGreaterEqual(sleep.call_args.args[0], 15)
        self.assertLess(sleep.call_args.args[0], 16)


if __name__ == "__main__":
    unittest.main()
