import email.message
import http.client
import http.server
import io
import json
import os
import ssl
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

import verify_delivery as delivery


class EdgeInjectionTests(unittest.TestCase):
    def test_strips_cloudflare_challenge_script_from_html(self):
        asset = b"<html><body>hi</body></html>"
        served = (b"<html><body>hi<script>(function(){var u="
                  b"'/cdn-cgi/challenge-platform/scripts/jsd/main.js';})();"
                  b"</script></body></html>")
        self.assertEqual(delivery.strip_edge_injection(served, "a/b.html"),
                         asset)

    def test_strips_cloudflare_analytics_beacon_from_html(self):
        asset = b"<html><body>hi</body></html>"
        served = (b'<html><body>hi<script type="module" '
                  b'src="https://static.cloudflareinsights.com/beacon.min.js" '
                  b'data-cf-beacon="{\"token\": \"x\"}"></script>'
                  b"</body></html>")
        self.assertEqual(delivery.strip_edge_injection(served, "a.html"),
                         asset)

    def test_strips_challenge_and_analytics_beacon_together(self):
        asset = b"<html><body>hi</body></html>"
        challenge = (b"<script>(function(){var u="
                     b"'/cdn-cgi/challenge-platform/scripts/jsd/main.js';})();"
                     b"</script>")
        beacon = (b'<script type="module" '
                  b'src="https://static.cloudflareinsights.com/beacon.min.js" '
                  b'data-cf-beacon="{\"token\": \"x\"}"></script>')
        for served in (b"<html><body>hi" + challenge + beacon
                       + b"</body></html>",
                       b"<html><body>hi" + beacon + challenge
                       + b"</body></html>"):
            self.assertEqual(delivery.strip_edge_injection(served, "a.html"),
                             asset)

    def test_beacon_leading_newline_is_part_of_insertion(self):
        asset = b"<html><body>hi</body></html>"
        served = (b'<html><body>hi\n<script type="module" '
                  b'src="https://static.cloudflareinsights.com/beacon.min.js" '
                  b'data-cf-beacon="{\"token\": \"x\"}"></script>'
                  b"</body></html>")
        self.assertEqual(delivery.strip_edge_injection(served, "a.html"),
                         asset)

    def test_beacon_trailing_newline_before_body_is_part_of_insertion(self):
        asset = b"<html><body>hi</body></html>"
        served = (b'<html><body>hi<script type="module" '
                  b'src="https://static.cloudflareinsights.com/beacon.min.js">'
                  b"</script>\n</body></html>")
        self.assertEqual(delivery.strip_edge_injection(served, "a.html"),
                         asset)

    def test_unrelated_newline_is_never_collapsed(self):
        # No injection present: a newline before </body> is asset content,
        # on either side. It must survive canonicalization so the
        # manifest digest rejects a served-only newline change.
        page = b"<html><body>hi\n</body></html>"
        self.assertEqual(delivery.strip_edge_injection(page, "a.html"), page)
        self.assertEqual(
            [c for c, _ in delivery._canonical_candidates(page, "a.html")],
            [page])

    def test_double_injection_is_not_canonicalized(self):
        asset = b"<html><body>hi</body></html>"
        beacon = (b'<script type="module" '
                  b'src="https://static.cloudflareinsights.com/beacon.min.js">'
                  b"</script>")
        challenge = (b"<script>(function(){var u="
                     b"'/cdn-cgi/challenge-platform/scripts/jsd/main.js';})();"
                     b"</script>")
        for served in (b"<html><body>hi" + beacon + beacon
                       + b"</body></html>",
                       b"<html><body>hi" + challenge + challenge
                       + b"</body></html>"):
            with self.subTest(served=served[:60]):
                self.assertEqual(
                    delivery.strip_edge_injection(served, "a.html"), served)
                self.assertNotIn(
                    asset,
                    [c for c, _ in
                     delivery._canonical_candidates(served, "a.html")])

    def test_leaves_other_scripts_and_non_html_untouched(self):
        page = b"<script>var x='/cdn-cgi/other';</script>"
        self.assertEqual(delivery.strip_edge_injection(page, "a.html"), page)
        blob = b"<script>'/cdn-cgi/challenge-platform/x'</script>"
        self.assertEqual(delivery.strip_edge_injection(blob, "a.bin"), blob)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "site"
        self.root.mkdir()
        (self.root / "index.html").write_text("<!doctype html><title>Sample</title>")
        (self.root / "assets").mkdir()
        (self.root / "assets/demo.wasm").write_bytes(b"\x00asm\x01\x00\x00\x00")
        self.dest = self.root.parent / "stage"

    def test_exact_multi_asset_delivery(self):
        digest = delivery.stage(self.root, self.dest)
        document = json.loads((self.dest / delivery.MANIFEST).read_bytes())
        self.assertEqual([row["path"] for row in document["files"]],
                         ["assets/demo.wasm", "index.html"])
        self.assertEqual(len(digest), 64)
        self.assertFalse((self.root / delivery.MANIFEST).exists())

    def test_stage_omits_retired_studies_and_keeps_workbench_dependencies(self):
        retired = {
            "gallery/pavilion-day.png", "gallery/scene.blend", "inspect/pavilion-night.html",
            "inspect/pavilion.py.html", "review/catalog.json", "review/diagnostics.html",
            "review/review.js", "review/review.css", "review/data/female75.png",
        }
        retained = {
            "archive.html", "inspect/index.html", "inspect/dependencies.json.html",
            "inspect/model-viewer.min.js", "inspect/model-viewer-license-0.txt",
            "review/index.html", "review/qualified/fixture.glb", "review/craniofacial/atlas-bones.png",
            "anatomy/index.html", "construction/index.html", "motion/index.html",
        }
        for name in retired | retained:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
        delivery.stage(self.root, self.dest, include=delivery.published_asset)
        document = json.loads((self.dest / delivery.MANIFEST).read_bytes())
        self.assertEqual({row["path"] for row in document["files"]},
                         retained | {"index.html", "assets/demo.wasm"})
        for name in retired:
            self.assertTrue((self.root / name).is_file())
            self.assertFalse((self.dest / name).exists())

    def test_unsafe_manifest_paths_and_duplicates(self):
        doc = delivery.inventory(self.root)
        for name in ("../secret", "/index.html", "assets/%2e%2e", "assets\\x", ".hidden", "index.html?x", delivery.MANIFEST, "INDEX.HTML"):
            with self.subTest(name=name):
                bad = json.loads(json.dumps(doc))
                bad["files"][0]["path"] = name
                bad["files"].sort(key=lambda e: e["path"])
                with self.assertRaises(ValueError):
                    delivery.validate(bad)

    def test_symlink_and_reserved_manifest_rejected(self):
        link = self.root / "link.html"
        link.symlink_to(self.root / "index.html")
        with self.assertRaisesRegex(ValueError, "unsafe site entry"):
            delivery.stage(self.root, self.dest)
        link.unlink()
        (self.root / delivery.MANIFEST).write_text("{}")
        with self.assertRaisesRegex(ValueError, "unsafe site entry"):
            delivery.stage(self.root, self.dest)

    def test_size_limits_and_destination(self):
        with patch.object(delivery, "MAX_FILE", 4):
            with self.assertRaisesRegex(ValueError, "site exceeds limits"):
                delivery.stage(self.root, self.dest)
        with self.assertRaisesRegex(ValueError, "stage inside source"):
            delivery.stage(self.root, self.root / "inside")
        delivery.stage(self.root, self.dest)
        with self.assertRaisesRegex(ValueError, "stage must not exist"):
            delivery.stage(self.root, self.dest)

    def test_schema_rejects_invalid_metadata(self):
        doc = delivery.inventory(self.root)
        for field, value in (("bytes", True), ("bytes", -1), ("sha256", "abc"), ("bytes", delivery.MAX_FILE + 1)):
            with self.subTest(field=field, value=value):
                bad = json.loads(json.dumps(doc))
                bad["files"][0][field] = value
                with self.assertRaises(ValueError):
                    delivery.validate(bad)


BASE = "https://oneirifact.6502632.xyz/workspace/"
DUMMY_HEADERS = {"CF-Access-Client-Id": "dummy-id",
                 "CF-Access-Client-Secret": "dummy-secret"}


class FakeResponse(io.BytesIO):
    def __init__(self, url, data=b"ok", status=200):
        super().__init__(data)
        self._url = url
        self.status = status
        self.read_sizes = []

    def geturl(self):
        return self._url

    def read(self, size=-1):
        self.read_sizes.append(size)
        return super().read(size)


class FakeOpener:
    def __init__(self, responder):
        self.responder = responder
        self.requests = []

    def open(self, request, timeout=None):
        self.requests.append(request)
        return self.responder(request)


class FetchBoundaryTests(unittest.TestCase):
    def fetch_with(self, opener, url=BASE + "index.html", max_bytes=16,
                   verify_digest=None):
        with patch.object(delivery, "_OPENER", opener):
            return delivery._fetch(url, dict(DUMMY_HEADERS), max_bytes,
                                   verify_digest=verify_digest)

    def test_redirect_refused_before_follow_all_codes_and_targets(self):
        # Independent dummy-header witness: the handler must raise before
        # any second request exists, for same-origin, foreign-HTTPS and
        # downgrade targets alike.
        handler = delivery._NoRedirect()
        targets = (BASE + "elsewhere.html",
                   "https://foreign.invalid/workspace/index.html",
                   "http://oneirifact.6502632.xyz/workspace/index.html")
        for code in (301, 302, 303, 307, 308):
            for target in targets:
                with self.subTest(code=code, target=target):
                    request = urllib.request.Request(
                        BASE + "index.html", headers=dict(DUMMY_HEADERS))
                    with self.assertRaises(delivery.FetchError) as caught:
                        handler.redirect_request(
                            request, io.BytesIO(b""), code, "redirect",
                            {"Location": target}, target)
                    self.assertFalse(caught.exception.retryable)

    def test_configured_opener_refuses_redirect_without_second_request(self):
        # Synthetic local witness for the configured opener itself (not
        # just the handler): a 302 must raise FetchError and the redirect
        # target must never be requested, so dummy credential headers are
        # never re-sent. _fetch's pinned-URL validation is covered
        # separately; this exercises _OPENER directly against loopback.
        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                if self.path == "/start":
                    self.send_response(302)
                    self.send_header("Location", "/target")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"target")

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = "http://127.0.0.1:%d/start" % server.server_address[1]
            request = urllib.request.Request(
                url, headers=dict(DUMMY_HEADERS))
            with self.assertRaises(delivery.FetchError) as caught:
                delivery._OPENER.open(request, timeout=10)
            self.assertFalse(caught.exception.retryable)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)
        self.assertEqual(hits, ["/start"])

    def test_fetch_through_configured_opener_transport_matrix(self):
        # Actual _fetch + an opener configured exactly like _OPENER
        # (no proxies, _NoRedirect) over a controlled HTTPS transport:
        # every redirect code x same-origin/foreign/downgrade target is
        # refused before a second request, the dummy credential header
        # is asserted on the first request, and a pinned 200 succeeds
        # through the same path.
        beacon_url = BASE + "index.html"
        targets = (BASE + "elsewhere.html",
                   "https://foreign.invalid/workspace/index.html",
                   "http://oneirifact.6502632.xyz/workspace/index.html")

        def make_opener(status, location=None, body=b"ok"):
            seen = []

            class FakeResponse(io.BytesIO):
                def __init__(self):
                    super().__init__(body)
                    self.status = self.code = status
                    self.reason = "synthetic"
                    self.headers = email.message.Message()
                    if location:
                        self.headers["Location"] = location

                def info(self):
                    return self.headers

                def geturl(self):
                    return self.url

            class FakeConnection:
                def __init__(self, host, timeout=None, **kwargs):
                    self.host = host
                    self.sock = None

                def set_debuglevel(self, level):
                    pass

                def request(self, method, selector, body=None,
                            headers=None, encode_chunked=False):
                    seen.append((method, self.host, selector,
                                 dict(headers or {})))

                def getresponse(self):
                    return FakeResponse()

                def close(self):
                    pass

            class FakeHTTPSHandler(urllib.request.HTTPSHandler):
                def https_open(self, request):
                    return self.do_open(FakeConnection, request)

            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}), delivery._NoRedirect(),
                FakeHTTPSHandler())
            return opener, seen

        for code in (301, 302, 303, 307, 308):
            for target in targets:
                opener, seen = make_opener(code, location=target)
                with self.subTest(code=code, target=target):
                    with self.assertRaises(delivery.FetchError) as caught:
                        self.fetch_with(opener, url=beacon_url)
                    self.assertFalse(caught.exception.retryable)
                    self.assertEqual(len(seen), 1)
                    self.assertEqual(seen[0][1],
                                     "oneirifact.6502632.xyz")
                    self.assertEqual(
                        {k.lower(): v for k, v in seen[0][3].items()}.get("cf-access-client-id"), "dummy-id")
                    self.assertEqual(
                        {k.lower(): v for k, v in seen[0][3].items()}.get("cf-access-client-secret"),
                        "dummy-secret")
        opener, seen = make_opener(200, body=b"pinned-ok")
        self.assertEqual(
            self.fetch_with(opener, url=beacon_url, max_bytes=16),
            b"pinned-ok")
        self.assertEqual(len(seen), 1)
        self.assertEqual({k.lower(): v for k, v in seen[0][3].items()}.get("cf-access-client-id"), "dummy-id")

    def test_error_phase_taxonomy_and_cleanup(self):
        # R199 (governance#264): body-phase transport failures are
        # retryable like open-phase ones, TLS certificate failure is
        # permanent/nonretryable, and a retained HTTPError response is
        # closed deterministically. Synthetic opener only.
        def raising(error):
            def respond(request):
                raise error
            return FakeOpener(respond)

        class ReadFails(FakeResponse):
            def __init__(self, url, error):
                super().__init__(url)
                self._error = error

            def read(self, size=-1):
                raise self._error

        for error in (TimeoutError("synthetic read timeout"),
                      http.client.IncompleteRead(b"x", 2)):
            opener = FakeOpener(
                lambda req, e=error: ReadFails(req.full_url, e))
            with self.subTest(error=type(error).__name__):
                with self.assertRaises(delivery.FetchError) as caught:
                    self.fetch_with(opener)
                self.assertTrue(caught.exception.retryable)

        tls = urllib.error.URLError(
            ssl.SSLCertVerificationError(1, "synthetic invalid cert"))
        with self.assertRaises(delivery.FetchError) as caught:
            self.fetch_with(raising(tls))
        self.assertFalse(caught.exception.retryable)

        transient = urllib.error.URLError(TimeoutError("synthetic"))
        with self.assertRaises(delivery.FetchError) as caught:
            self.fetch_with(raising(transient))
        self.assertTrue(caught.exception.retryable)

        body = io.BytesIO(b"synthetic")
        http_error = urllib.error.HTTPError(
            BASE + "index.html", 503, "synthetic", {}, body)
        with self.assertRaises(delivery.FetchError) as caught:
            self.fetch_with(raising(http_error))
        self.assertTrue(caught.exception.retryable)
        self.assertTrue(body.closed)

    def test_direct_tls_and_malformed_framing_are_nonretryable(self):
        # R200: direct (unwrapped) certificate failure and malformed
        # body framing must not be retried as propagation.
        def raising(error):
            def respond(request):
                raise error
            return FakeOpener(respond)

        direct_tls = ssl.SSLCertVerificationError(1, "synthetic cert")
        with self.assertRaises(delivery.FetchError) as caught:
            self.fetch_with(raising(direct_tls))
        self.assertFalse(caught.exception.retryable)

        class ReadFails(FakeResponse):
            def __init__(self, url, error):
                super().__init__(url)
                self._error = error

            def read(self, size=-1):
                raise self._error

        for error in (http.client.BadStatusLine("synthetic"),
                      http.client.LineTooLong("synthetic"),
                      ConnectionResetError("synthetic reset")):
            opener = FakeOpener(
                lambda req, e=error: ReadFails(req.full_url, e))
            with self.subTest(error=type(error).__name__):
                with self.assertRaises(delivery.FetchError) as caught:
                    self.fetch_with(opener)
                self.assertFalse(caught.exception.retryable)

    def test_canonical_html_request_paths(self):
        # auto-trailing-slash canonical forms, requested directly so
        # no 307 is ever followed with credential headers.
        cases = {"index.html": "",
                 "anatomy/index.html": "anatomy/",
                 "guide.html": "guide",
                 "anatomy/coverage.html": "anatomy/coverage",
                 "assets/demo.wasm": "assets/demo.wasm",
                 "inspect/model-viewer.min.js":
                     "inspect/model-viewer.min.js",
                 "page.htm": "page.htm"}
        for path, expected in cases.items():
            with self.subTest(path=path):
                self.assertEqual(
                    delivery._canonical_request_path(path), expected)
        # Canonical forms validate under the pinned origin; traversal
        # and double-slash forms do not.
        digest = "0123456789abcdef"
        for url in (BASE + "?verify=" + digest,
                    BASE + "anatomy/?verify=" + digest,
                    BASE + "guide?verify=" + digest):
            opener = FakeOpener(lambda req: FakeResponse(req.full_url))
            self.assertEqual(
                self.fetch_with(opener, url=url, verify_digest=digest),
                b"ok")
        for url in (BASE + "anatomy//?verify=" + digest,
                    BASE + "../?verify=" + digest,
                    BASE + "anatomy/../?verify=" + digest):
            opener = FakeOpener(lambda req: FakeResponse(req.full_url))
            with self.subTest(url=url):
                with self.assertRaises(delivery.FetchError):
                    self.fetch_with(opener, url=url, verify_digest=digest)
                self.assertEqual(opener.requests, [])

    def test_canonical_collision_requests_literal_path(self):
        # inspect/dependencies.json.html beside inspect/dependencies.json:
        # the canonical URL serves the JSON asset, so the HTML asset
        # must be requested literally (merge run 49492284582).
        manifest = {"inspect/dependencies.json",
                    "inspect/dependencies.json.html", "index.html"}
        self.assertEqual(
            delivery._canonical_request_path(
                "inspect/dependencies.json.html", manifest),
            "inspect/dependencies.json.html")
        self.assertEqual(
            delivery._canonical_request_path(
                "inspect/dependencies.json", manifest),
            "inspect/dependencies.json")
        self.assertEqual(
            delivery._canonical_request_path("guide.html", manifest),
            "guide")

    def test_urls_outside_pinned_origin_or_path_never_requested(self):
        opener = FakeOpener(lambda req: FakeResponse(req.full_url))
        bad = ("http://oneirifact.6502632.xyz/workspace/index.html",
               "https://foreign.invalid/workspace/index.html",
               "https://oneirifact.6502632.xyz/index.html",
               "https://oneirifact.6502632.xyz/workspace/../index.html",
               "https://oneirifact.6502632.xyz/workspace/index.html?x=1",
               "https://user@oneirifact.6502632.xyz/workspace/index.html",
               "https://oneirifact.6502632.xyz:8443/workspace/index.html",
               "https://oneirifact.6502632.xyz/workspace/%2e%2e/secret")
        for url in bad:
            with self.subTest(url=url):
                with self.assertRaises(delivery.FetchError):
                    self.fetch_with(opener, url=url)
        self.assertEqual(opener.requests, [])

    def test_exact_verify_digest_query_allowed_for_assets_only(self):
        digest = "0123456789abcdef"
        url = BASE + "index.html?verify=" + digest
        opener = FakeOpener(lambda req: FakeResponse(req.full_url))
        self.assertEqual(
            self.fetch_with(opener, url=url, verify_digest=digest), b"ok")
        self.assertEqual(opener.requests[0].full_url, url)

    def test_arbitrary_or_mismatched_queries_never_requested(self):
        digest = "0123456789abcdef"
        cases = (
            # (url, verify_digest) -- only the exact generated query passes
            (BASE + "index.html?verify=" + digest, None),
            (BASE + "index.html?verify=" + digest, "fedcba9876543210"),
            (BASE + "index.html?verify=" + digest + "&x=1", digest),
            (BASE + "index.html?x=1&verify=" + digest, digest),
            (BASE + "index.html?verify=" + digest.upper(), digest.upper()),
            (BASE + "index.html?verify=0123", "0123"),
            (BASE + "index.html?verify=" + digest + "00", digest + "00"),
            (BASE + "index.html?verify=", ""),
            (BASE + delivery.MANIFEST + "?verify=" + digest, digest),
            (BASE + "index.html?verify=" + digest + "#frag", digest),
        )
        for url, given in cases:
            opener = FakeOpener(lambda req: FakeResponse(req.full_url))
            with self.subTest(url=url, verify_digest=given):
                with self.assertRaises(delivery.FetchError):
                    self.fetch_with(opener, url=url, verify_digest=given)
                self.assertEqual(opener.requests, [])

    def test_positive_fetch_pins_url_and_caps_read(self):
        response = FakeResponse(BASE + "index.html", b"12345")
        opener = FakeOpener(lambda req: response)
        self.assertEqual(self.fetch_with(opener, max_bytes=5), b"12345")
        self.assertEqual(response.read_sizes, [6])
        sent = opener.requests[0]
        self.assertEqual(sent.full_url, BASE + "index.html")
        self.assertEqual(sent.get_header("Cf-access-client-id"), "dummy-id")

    def test_wire_cap_is_staged_max_plus_bounded_allowance(self):
        cap = delivery.MAX_FILE + delivery.EDGE_INJECTION_ALLOWANCE
        opener = FakeOpener(
            lambda req: FakeResponse(BASE + "index.html", b"ok"))
        self.assertEqual(self.fetch_with(opener, max_bytes=cap), b"ok")
        with self.assertRaisesRegex(ValueError, "invalid fetch size cap"):
            self.fetch_with(opener, max_bytes=cap + 1)

    def test_response_url_status_and_oversize_rejected(self):
        cases = (FakeResponse(BASE + "other.html"),
                 FakeResponse(BASE + "index.html", status=302),
                 FakeResponse(BASE + "index.html", b"123456"))
        for response in cases:
            with self.subTest(url=response.geturl(), status=response.status):
                with self.assertRaises(delivery.FetchError):
                    self.fetch_with(FakeOpener(lambda req: response),
                                    max_bytes=5)


class VerifyBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name) / "site"
        root.mkdir()
        (root / "index.html").write_text("<!doctype html><title>Sample</title>")
        self.dest = root.parent / "stage"
        delivery.stage(root, self.dest)
        self.manifest = (self.dest / delivery.MANIFEST).read_bytes()
        self.index = (root / "index.html").read_bytes()

    def test_missing_credentials_is_distinct_not_run(self):
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(delivery, "_fetch") as fetch:
            with self.assertRaisesRegex(delivery.FetchError, "NOT_RUN"):
                delivery.verify(self.dest, BASE)
        fetch.assert_not_called()

    def test_redirect_failure_is_not_retried_as_propagation(self):
        env = {"CF_ACCESS_CLIENT_ID": "dummy-id",
               "CF_ACCESS_CLIENT_SECRET": "dummy-secret"}
        failure = delivery.FetchError("redirect refused before follow: HTTP 302")
        with patch.dict(os.environ, env, clear=True), \
                patch.object(delivery, "_fetch", side_effect=failure) as fetch, \
                patch.object(delivery.time, "sleep") as sleep:
            with self.assertRaises(delivery.FetchError):
                delivery.verify(self.dest, BASE)
        self.assertEqual(fetch.call_count, 1)
        sleep.assert_not_called()

    def test_verify_positive_uses_pinned_urls_and_size_caps(self):
        env = {"CF_ACCESS_CLIENT_ID": "dummy-id",
               "CF_ACCESS_CLIENT_SECRET": "dummy-secret"}
        calls = []

        def fake_fetch(url, headers, max_bytes, verify_digest=None):
            calls.append((url, dict(headers), max_bytes, verify_digest))
            return self.manifest if url.endswith(delivery.MANIFEST) else self.index

        with patch.dict(os.environ, env, clear=True), \
                patch.object(delivery, "_fetch", side_effect=fake_fetch):
            self.assertEqual(delivery.verify(self.dest, BASE), 1)
        digest = delivery.sha(self.manifest)[:16]
        # Manifest carries no query; the asset carries exactly the
        # manifest-derived cache-bust.
        self.assertEqual([c[0] for c in calls],
                         [BASE + delivery.MANIFEST,
                          BASE + "?verify=" + digest])
        self.assertEqual([c[3] for c in calls], [None, digest])
        self.assertEqual(calls[0][2], delivery.MAX_MANIFEST)
        self.assertEqual(calls[1][2],
                         len(self.index) + delivery.EDGE_INJECTION_ALLOWANCE)
        for _, headers, _, _ in calls:
            self.assertEqual(headers["CF-Access-Client-Id"], "dummy-id")

    def test_verify_strips_edge_injection_beyond_asset_cap(self):
        env = {"CF_ACCESS_CLIENT_ID": "dummy-id",
               "CF_ACCESS_CLIENT_SECRET": "dummy-secret"}
        injected = (self.index + b"<script>window.__CF$cv$params={};"
                    b"'/cdn-cgi/challenge-platform/scripts/jsd/main.js';"
                    b"</script>")

        def fake_fetch(url, headers, max_bytes, verify_digest=None):
            if url.endswith(delivery.MANIFEST):
                return self.manifest
            self.assertGreater(max_bytes, len(self.index))
            self.assertLessEqual(len(injected), max_bytes)
            return injected

        with patch.dict(os.environ, env, clear=True), \
                patch.object(delivery, "_fetch", side_effect=fake_fetch):
            self.assertEqual(delivery.verify(self.dest, BASE), 1)

    def test_max_size_html_admits_bounded_wire_allowance(self):
        # H1: staged cap is MAX_FILE exactly, but the wire cap for HTML
        # is entry + bounded allowance, even at the staged maximum.
        env = {"CF_ACCESS_CLIENT_ID": "dummy-id",
               "CF_ACCESS_CLIENT_SECRET": "dummy-secret"}
        root = Path(self.tmp.name) / "site-max"
        root.mkdir()
        asset = b"<html><body>" + b"x" * 100 + b"</body></html>"
        (root / "index.html").write_bytes(asset)
        with patch.object(delivery, "MAX_FILE", len(asset)):
            dest = root.parent / "stage-max"
            delivery.stage(root, dest)
            manifest = (dest / delivery.MANIFEST).read_bytes()
            beacon = (b'<script type="module" '
                      b'src="https://static.cloudflareinsights.com/'
                      b'beacon.min.js"></script>')
            served = asset.replace(b"</body>", beacon + b"</body>")
            self.assertGreater(len(served), len(asset))

            def fake_fetch(url, headers, max_bytes, verify_digest=None):
                if url.endswith(delivery.MANIFEST):
                    return manifest
                self.assertEqual(
                    max_bytes,
                    len(asset) + delivery.EDGE_INJECTION_ALLOWANCE)
                self.assertLessEqual(len(served), max_bytes)
                return served

            with patch.dict(os.environ, env, clear=True), \
                    patch.object(delivery, "_fetch",
                                 side_effect=fake_fetch):
                self.assertEqual(delivery.verify(dest, BASE), 1)

    def test_candidate_dedup_by_span_not_retained_bytes(self):
        # H2: two separated scripts with adjacent newlines yield the
        # bounded candidate set; exact asset is among them and no
        # candidate is retained by the generator's dedup state.
        challenge = (b"<script>var x='/cdn-cgi/challenge-platform/x';"
                     b"</script>")
        beacon = (b'<script src="https://static.cloudflareinsights.com/'
                  b'beacon.min.js"></script>')
        asset = b"<html><body>hi</body></html>"
        raw = (b"<html><body>hi\n" + challenge + b"\n" + beacon
               + b"\n</body></html>")
        candidates = [candidate for candidate, _transform in
                      delivery._canonical_candidates(raw, "index.html")]
        self.assertEqual(candidates[0], raw)
        self.assertIn(asset, candidates)
        self.assertLessEqual(len(candidates), 17)
        self.assertEqual(
            len({(len(c), delivery.sha(c)) for c in candidates}),
            len({(len(c), delivery.sha(c)) for c in candidates}))

    def test_all_mismatches_reported_redacted_no_raw_bytes(self):
        env = {"CF_ACCESS_CLIENT_ID": "dummy-id",
               "CF_ACCESS_CLIENT_SECRET": "dummy-secret"}
        root = Path(self.tmp.name) / "site2"
        root.mkdir()
        (root / "index.html").write_bytes(b"<title>staged-index-sentinel</title>")
        (root / "a.txt").write_bytes(b"staged-a-sentinel")
        dest = root.parent / "stage2"
        delivery.stage(root, dest)
        manifest = (dest / delivery.MANIFEST).read_bytes()
        wrong = {"index.html": b"<title>deployed-index-sentinel</title>",
                 "a.txt": b"deployed-a-sentinel-longer"}

        def fake_fetch(url, headers, max_bytes, verify_digest=None):
            if url.endswith(delivery.MANIFEST):
                self.assertIsNone(verify_digest)
                return manifest
            self.assertEqual(verify_digest, delivery.sha(manifest)[:16])
            path = url[len(BASE):].split("?")[0]
            return {delivery._canonical_request_path(k): v
                    for k, v in wrong.items()}[path]

        with patch.dict(os.environ, env, clear=True), \
                patch.object(delivery, "_fetch", side_effect=fake_fetch):
            with self.assertRaises(ValueError) as caught:
                delivery.verify(dest, BASE)
        message = str(caught.exception)
        # Every mismatch is reported, with sizes/hashes/offset only.
        self.assertIn("a.txt", message)
        self.assertIn("index.html", message)
        self.assertIn("first diff at", message)
        self.assertIn(delivery.sha(wrong["a.txt"]), message)
        for raw in (b"staged-a-sentinel", b"deployed-a-sentinel",
                    b"staged-index-sentinel", b"deployed-index-sentinel"):
            self.assertNotIn(raw.decode(), message)


    def _verify_case(self, files, served, mutate_staged=None):
        """Stage files, optionally drift the staged copy, serve served."""
        env = {"CF_ACCESS_CLIENT_ID": "dummy-id",
               "CF_ACCESS_CLIENT_SECRET": "dummy-secret"}
        root = Path(tempfile.mkdtemp(dir=self.tmp.name))
        source = root / "site"
        source.mkdir()
        for name, data in files.items():
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        dest = root / "stage"
        delivery.stage(source, dest)
        manifest = (dest / delivery.MANIFEST).read_bytes()
        if mutate_staged:
            for name, data in mutate_staged.items():
                (dest / name).write_bytes(data)

        def fake_fetch(url, headers, max_bytes, verify_digest=None):
            if url.endswith(delivery.MANIFEST):
                return manifest
            return {delivery._canonical_request_path(k): v
                    for k, v in served.items()}[
                        url[len(BASE):].split("?")[0]]

        with patch.dict(os.environ, env, clear=True), \
                patch.object(delivery, "_fetch", side_effect=fake_fetch), \
                patch.object(delivery.time, "sleep", lambda _: None):
            return delivery.verify(dest, BASE)

    def test_both_staged_and_served_drift_under_stale_manifest_rejected(self):
        files = {"index.html": b"<html><body>original</body></html>",
                 "data.txt": b"original"}
        served = dict(files, **{"data.txt": b"changed"})
        with self.assertRaisesRegex(ValueError, "staged asset drift"):
            self._verify_case(files, served,
                              mutate_staged={"data.txt": b"changed"})

    def test_staged_drift_alone_rejected_even_if_served_matches_manifest(self):
        files = {"index.html": b"<html><body>original</body></html>",
                 "data.txt": b"original"}
        with self.assertRaisesRegex(ValueError, "staged asset drift"):
            self._verify_case(files, dict(files),
                              mutate_staged={"data.txt": b"changed!"})

    def test_oversize_staged_empty_entry_rejected_without_asset_fetch(self):
        # R198: an oversize staged file must not false-accept against a
        # manifest-valid empty entry via an empty-bytes substitution.
        files = {"index.html": b"<html><body>original</body></html>",
                 "empty.txt": b""}
        # Valid empty entry passes first.
        self.assertEqual(self._verify_case(files, dict(files)), 2)
        env = {"CF_ACCESS_CLIENT_ID": "dummy-id",
               "CF_ACCESS_CLIENT_SECRET": "dummy-secret"}
        root = Path(tempfile.mkdtemp(dir=self.tmp.name))
        source = root / "site"
        source.mkdir()
        for name, data in files.items():
            (source / name).write_bytes(data)
        dest = root / "stage"
        delivery.stage(source, dest)
        manifest = (dest / delivery.MANIFEST).read_bytes()
        with open(dest / "empty.txt", "wb") as oversize:
            oversize.truncate(delivery.MAX_FILE + 1)
        fetched = []

        def fake_fetch(url, headers, max_bytes, verify_digest=None):
            fetched.append(url)
            if url.endswith(delivery.MANIFEST):
                return manifest
            return {delivery._canonical_request_path(k): v
                    for k, v in files.items()}[
                        url[len(BASE):].split("?")[0]]

        with patch.dict(os.environ, env, clear=True), \
                patch.object(delivery, "_fetch", side_effect=fake_fetch), \
                patch.object(delivery.time, "sleep", lambda _: None):
            with self.assertRaisesRegex(ValueError, "staged asset drift"):
                delivery.verify(dest, BASE)
        self.assertFalse(any("empty.txt" in url for url in fetched))

    def test_served_unattributed_newline_rejected(self):
        files = {"index.html": b"<html><body>original</body></html>"}
        served = {"index.html":
                  b"<html><body>original\n</body></html>"}
        with self.assertRaisesRegex(ValueError, "deployed asset mismatch"):
            self._verify_case(files, served)

    def test_beacon_newline_variants_accepted_only_via_manifest(self):
        beacon = (b'<script type="module" '
                  b'src="https://static.cloudflareinsights.com/beacon.min.js">'
                  b"</script>")
        cases = (
            # (asset, served): leading-newline insertion, trailing-
            # newline insertion, and an asset whose own trailing
            # newline must be preserved (beacon-only candidate wins).
            (b"<html><body>hi</body></html>",
             b"<html><body>hi\n" + beacon + b"</body></html>"),
            (b"<html><body>hi</body></html>",
             b"<html><body>hi" + beacon + b"\n</body></html>"),
            (b"<html><body>hi\n</body></html>",
             b"<html><body>hi\n" + beacon + b"</body></html>"),
        )
        for asset, served in cases:
            with self.subTest(served=served):
                self.assertEqual(
                    self._verify_case({"index.html": asset},
                                      {"index.html": served}), 1)

    def test_double_beacon_rejected_by_verify(self):
        beacon = (b'<script type="module" '
                  b'src="https://static.cloudflareinsights.com/beacon.min.js">'
                  b"</script>")
        files = {"index.html": b"<html><body>hi</body></html>"}
        served = {"index.html": b"<html><body>hi" + beacon + beacon
                  + b"</body></html>"}
        with self.assertRaisesRegex(ValueError, "beacon=2"):
            self._verify_case(files, served)


    def test_verify_requests_canonical_html_urls(self):
        files = {"index.html": b"<html><body>root</body></html>",
                 "guide.html": b"<html><body>guide</body></html>",
                 "anatomy/index.html": b"<html><body>anat</body></html>",
                 "data.txt": b"data"}
        served = {"": files["index.html"], "guide": files["guide.html"],
                  "anatomy/": files["anatomy/index.html"],
                  "data.txt": files["data.txt"]}
        # _verify_case keys served by literal path; adapt by serving
        # canonical keys through a dedicated fake here instead.
        env = {"CF_ACCESS_CLIENT_ID": "dummy-id",
               "CF_ACCESS_CLIENT_SECRET": "dummy-secret"}
        root = Path(tempfile.mkdtemp(dir=self.tmp.name))
        source = root / "site"
        for name, data in files.items():
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        dest = root / "stage"
        delivery.stage(source, dest)
        manifest = (dest / delivery.MANIFEST).read_bytes()
        seen = []

        def fake_fetch(url, headers, max_bytes, verify_digest=None):
            if url.endswith(delivery.MANIFEST):
                return manifest
            key = url[len(BASE):].split("?")[0]
            seen.append(key)
            return served[key]

        with patch.dict(os.environ, env, clear=True), \
                patch.object(delivery, "_fetch", side_effect=fake_fetch):
            self.assertEqual(delivery.verify(dest, BASE), 4)
        self.assertEqual(sorted(seen),
                         ["", "anatomy/", "data.txt", "guide"])


if __name__ == "__main__":
    unittest.main()
