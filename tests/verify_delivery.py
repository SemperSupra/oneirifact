"""Stage every file of a bounded static deployment, without private inputs.

Live verification authenticates to Cloudflare Access with a service token
(CF_ACCESS_CLIENT_ID / CF_ACCESS_CLIENT_SECRET in the environment) and checks
the deployed workspace manifest and every asset against the staged artifact.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

MANIFEST = "release-manifest.json"
MAX_FILES = 1024
MAX_FILE = 64 << 20
MAX_TOTAL = 768 << 20
MAX_MANIFEST = 1 << 20
SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
RETIRED_REVIEW_FILES = {
    "review/catalog.json",
    "review/diagnostics.html",
    "review/review.css",
    "review/review.js",
}
INSPECTOR_PAGES = {"inspect/dependencies.json.html", "inspect/index.html"}
# The service-token credentials may only ever be sent to this exact origin
# and path prefix. Anything else is refused before a request is made.
ALLOWED_HOST = "oneirifact.6502632.xyz"
ALLOWED_BASE_PATH = "/workspace/"
# The only query a credentialed asset request may carry is the deterministic
# cache-bust derived from the staged manifest digest (see verify()): exactly
# "?verify=" plus 16 lowercase hex chars. The manifest request itself and
# every other query are refused.
VERIFY_DIGEST = re.compile(r"[0-9a-f]{16}\Z")

# Cloudflare injects scripts into HTML responses at the edge (challenge-
# platform bot/JSD, Web Analytics beacon); they are not part of the deployed
# asset. Canonicalization of the *served* bytes is bounded: at most one
# challenge script and at most one beacon, and a newline may be removed
# only as part of that script insertion (immediately before or after
# it). The staged bytes are never
# transformed, and a candidate is accepted only when its length and
# SHA256 exactly match the immutable manifest entry. An unrelated
# newline, a second script of either class, or any other change therefore
# remains a mismatch. Exact provider placement/content characterization
# is still incomplete, so this bounded transform alone does not qualify
# protected delivery; only a passing authenticated verify does.
CHALLENGE_SCRIPT = re.compile(
    rb"<script[^>]*>(?:(?!</script>).)*?/cdn-cgi/challenge-platform/"
    rb"(?:(?!</script>).)*?</script>", re.DOTALL)
BEACON_SCRIPT = re.compile(
    rb"<script[^>]*src=\"https://static\.cloudflareinsights\.com/[^\"]*\""
    rb"[^>]*></script>", re.DOTALL)
EDGE_INJECTED_SCRIPT = re.compile(
    CHALLENGE_SCRIPT.pattern + rb"|" + BEACON_SCRIPT.pattern, re.DOTALL)


# Bounded read allowance so an HTML asset plus the injected scripts can be
# fetched before stripping; parity is still exact after the strip.
EDGE_INJECTION_ALLOWANCE = 64 << 10


def _canonical_candidates(data, path):
    """Yield (candidate, transform) for served bytes, raw first.

    Only the bounded edge insertions above are removed, each optionally
    with one adjacent newline that is part of the insertion. More than
    one script of either class yields no transformed candidate at all,
    so a double injection can never strip down to the asset. Every
    variant is yielded; verify() accepts only an exact manifest
    length/digest match, which resolves newline-ownership ambiguity
    (e.g. an asset that itself ends "\n</body>").
    """
    yield data, "raw"
    if not path.lower().endswith((".html", ".htm")):
        return
    scripts = []
    for label, pattern in (("challenge", CHALLENGE_SCRIPT),
                           ("beacon", BEACON_SCRIPT)):
        matches = list(pattern.finditer(data))
        if len(matches) > 1:
            return
        if matches:
            scripts.append((label, matches[0]))
    if not scripts:
        return

    def variants(label, match):
        start, end = match.start(), match.end()
        leading = start > 0 and data[start - 1:start] == b"\n"
        trailing = data[end:end + 1] == b"\n"
        # Most-specific first so strip_edge_injection() is deterministic.
        options = []
        if leading and trailing:
            options.append((label + "+leading+trailing-newline",
                            (start - 1, end + 1)))
        if leading:
            options.append((label + "+leading-newline", (start - 1, end)))
        if trailing:
            options.append((label + "+trailing-newline", (start, end + 1)))
        options.append((label, (start, end)))
        return options

    option_lists = [variants(label, match) for label, match in scripts]
    combos = [[]]
    for options in option_lists:
        combos = [combo + [option] for combo in combos
                  for option in options]
    # Deduplicate by removal-span key, never by retaining candidate
    # byte strings. This is a retained-set claim only, not peak-memory
    # closure: slicing/joining still allocates transient full-sized
    # copies alongside the raw response (independent synthetic probe,
    # governance#264 R199: ~3.0x raw traced peak at 2 MiB). Distinct
    # span sets that happen to
    # yield identical bytes are harmless duplicates for the caller's
    # existential exact-manifest digest check.
    seen_spans = set()
    for combo in combos:
        spans = tuple(sorted(span for _label, span in combo))
        if spans in seen_spans:
            continue
        seen_spans.add(spans)
        if any(spans[i][1] > spans[i + 1][0]
               for i in range(len(spans) - 1)):
            continue
        parts = []
        cursor = 0
        for span_start, span_end in spans:
            parts.append(data[cursor:span_start])
            cursor = span_end
        parts.append(data[cursor:])
        yield b"".join(parts), "+".join(label for label, _span in combo)


def strip_edge_injection(data, path):
    """Most-specific bounded canonicalization; not an acceptance test.

    Acceptance is verify()'s manifest length/digest match over
    _canonical_candidates(); this helper only exposes the transform.
    """
    for candidate, transform in _canonical_candidates(data, path):
        if transform != "raw":
            return candidate
    return data


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_path(name):
    return (isinstance(name, str) and len(name) <= 512 and name != MANIFEST
            and all(SEGMENT.fullmatch(part) for part in name.split("/")))


def validate(document):
    require(type(document) is dict and set(document) == {"version", "files"}
            and type(document["version"]) is int and document["version"] == 1,
            "invalid manifest schema")
    files = document["files"]
    require(type(files) is list and 0 < len(files) <= MAX_FILES, "invalid file count")
    seen = set()
    total = 0
    for entry in files:
        require(type(entry) is dict and set(entry) == {"path", "bytes", "sha256"}, "invalid entry")
        name, size, digest = entry["path"], entry["bytes"], entry["sha256"]
        require(safe_path(name), "unsafe asset path")
        require(name.casefold() not in seen, "duplicate asset path")
        require(type(size) is int and 0 <= size <= MAX_FILE, "invalid asset length")
        require(isinstance(digest, str) and DIGEST.fullmatch(digest), "invalid digest")
        seen.add(name.casefold())
        total += size
    require(total <= MAX_TOTAL, "total asset limit exceeded")
    require(any(e["path"] == "index.html" for e in files), "index.html required")
    require([e["path"] for e in files] == sorted(e["path"] for e in files), "unsorted manifest")
    return files


def inventory(root, *, include=None):
    require(root.is_dir() and not root.is_symlink(), "invalid site root")
    files = []
    total = 0
    for current, dirs, names in os.walk(root, followlinks=False):
        for name in dirs + names:
            path = Path(current) / name
            relative = path.relative_to(root).as_posix()
            require(safe_path(relative) and not path.is_symlink(), "unsafe site entry: " + relative)
            if name in dirs:
                continue
            require(path.is_file(), "nonregular site entry")
            if include is not None and not include(relative):
                continue
            size = path.stat().st_size
            total += size
            require(len(files) < MAX_FILES and size <= MAX_FILE and total <= MAX_TOTAL, "site exceeds limits")
            data = path.read_bytes()
            require(len(data) == size, "asset changed during inventory")
            files.append({"path": relative, "bytes": size, "sha256": sha(data)})
    document = {"version": 1, "files": sorted(files, key=lambda e: e["path"])}
    validate(document)
    return document


def stage(source, destination, *, include=None):
    require(not destination.exists() and not destination.is_symlink(), "stage must not exist")
    require(not destination.resolve().is_relative_to(source.resolve()), "stage inside source")
    document = inventory(source, include=include)
    destination.mkdir(parents=True)
    for entry in document["files"]:
        target = destination / entry["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / entry["path"], target)
    require(inventory(destination) == document, "staged assets differ")
    raw = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    require(len(raw) <= MAX_MANIFEST, "manifest exceeds limit")
    (destination / MANIFEST).write_bytes(raw)
    return sha(raw)


def published_asset(name):
    """Keep archival build evidence outside the deployed workspace artifact."""
    if name.startswith(("gallery/", "review/data/")) or name in RETIRED_REVIEW_FILES:
        return False
    if name.startswith("inspect/") and name.endswith(".html"):
        return name in INSPECTOR_PAGES
    return True


class FetchError(ValueError):
    """A live-verification fetch failure.

    ``retryable`` is True only for propagation-shaped failures (the deploy
    may not be visible yet). Redirect, policy and boundary failures are
    never retried: retrying them cannot make them safe or true.
    """

    def __init__(self, message, *, retryable=False):
        super().__init__(message)
        self.retryable = retryable


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect before it is followed.

    The default handler would re-send the request -- service-token headers
    included -- to the redirect target and only afterwards could a final-URL
    check run. Raising here keeps the credentials on the first, pinned
    request only.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise FetchError(f"redirect refused before follow: HTTP {code}")


# No environment proxies either: the credentialed request goes directly to
# the pinned origin or not at all.
_OPENER = urllib.request.build_opener(
    urllib.request.ProxyHandler({}), _NoRedirect())


def _canonical_request_path(path, manifest_paths=()):
    """Map a manifest asset path to its canonical served URL path.

    The Worker deploys with html_handling=auto-trailing-slash, which
    answers the literal .html path with a 307 to the canonical form
    (file.html -> file, folder/index.html -> folder/, index.html ->
    the workspace root). Requesting the canonical form directly keeps
    redirect refusal absolute: no redirect is ever followed with
    service-token headers. Non-HTML assets are requested literally.
    """
    if path == "index.html":
        canonical = ""
    elif path.endswith("/index.html"):
        canonical = path[:-len("index.html")]
    elif path.endswith(".html"):
        canonical = path[:-len(".html")]
    else:
        return path
    # Collision: if the canonical form is itself a different manifest
    # asset (e.g. inspect/dependencies.json beside
    # inspect/dependencies.json.html), the canonical URL serves that
    # asset, not this one. Request the literal path instead; the
    # redirect refusal still applies if it is not served directly.
    if canonical in manifest_paths:
        return path
    return canonical


def _validate_url(url, verify_digest=None):
    """Pin a credentialed request to the exact HTTPS host and path prefix.

    ``verify_digest`` is the manifest-derived cache-bust for one asset
    request; when given, the URL query must be exactly that digest and
    nothing else. The manifest request never carries a query.
    """
    try:
        parsed = urllib.parse.urlsplit(url)
        port = parsed.port
    except ValueError:
        raise FetchError("invalid verification URL") from None
    remainder = parsed.path[len(ALLOWED_BASE_PATH):] \
        if parsed.path.startswith(ALLOWED_BASE_PATH) else None
    if remainder == MANIFEST or verify_digest is None:
        query_ok = not parsed.query and verify_digest is None
    else:
        query_ok = (isinstance(verify_digest, str)
                    and VERIFY_DIGEST.fullmatch(verify_digest) is not None
                    and parsed.query == "verify=" + verify_digest)
    # Canonical HTML forms: "" (root index), "folder/" (folder index)
    # and extensionless "file" are the only non-literal remainders.
    remainder_ok = remainder is not None and (
        remainder == MANIFEST or remainder == ""
        or safe_path(remainder)
        or (remainder.endswith("/") and safe_path(remainder[:-1])))
    require_url = (
        parsed.scheme == "https"
        and parsed.netloc == ALLOWED_HOST
        and parsed.hostname == ALLOWED_HOST
        and port is None
        and parsed.username is None and parsed.password is None
        and query_ok and not parsed.fragment
        and remainder_ok)
    if not require_url:
        raise FetchError("verification URL outside pinned origin/path: " + url)
    return url


def _canonical_base(base_url):
    candidate = base_url.rstrip("/") + "/"
    if candidate != f"https://{ALLOWED_HOST}{ALLOWED_BASE_PATH}":
        raise FetchError("verification base outside pinned origin/path: " + base_url)
    return candidate


def _fetch(url, headers, max_bytes, verify_digest=None):
    """Fetch one pinned URL; never follow a redirect; cap the read."""
    _validate_url(url, verify_digest)
    # Wire cap, distinct from the staged-asset cap: a max-size HTML
    # asset may still carry the bounded edge-injection allowance on
    # the wire. Staged/manifest limits remain MAX_FILE exactly.
    require(type(max_bytes) is int
            and 0 <= max_bytes <= MAX_FILE + EDGE_INJECTION_ALLOWANCE,
            "invalid fetch size cap")
    request = urllib.request.Request(url, headers=headers)
    try:
        response = _OPENER.open(request, timeout=60)
    except urllib.error.HTTPError as error:
        # 30x reaches here only if a handler declines it; _NoRedirect raises
        # FetchError first. Either way it is a policy failure, not propagation.
        retryable = error.code in (404, 408, 429) or error.code >= 500
        code = error.code
        error.close()
        raise FetchError(f"HTTP {code} for {url}",
                         retryable=retryable) from None
    except ssl.SSLCertVerificationError as error:
        raise FetchError(f"fetch failed for {url}: {error}",
                         retryable=False) from None
    except urllib.error.URLError as error:
        # A TLS certificate failure is a permanent trust-boundary
        # failure, not propagation: fail closed without retry. Other
        # transport failures may be transient.
        retryable = not isinstance(error.reason,
                                   ssl.SSLCertVerificationError)
        raise FetchError(f"fetch failed for {url}: {error}",
                         retryable=retryable) from None
    except (TimeoutError, OSError) as error:
        raise FetchError(f"fetch failed for {url}: {error}",
                         retryable=True) from None
    with response:
        status = getattr(response, "status", 200)
        if status != 200:
            raise FetchError(f"unexpected HTTP {status} for {url}",
                             retryable=status in (404, 408, 429) or status >= 500)
        if response.geturl() != url:
            raise FetchError("response URL differs from pinned request URL")
        try:
            data = response.read(max_bytes + 1)
        except (TimeoutError, http.client.IncompleteRead) as error:
            # Demonstrated transient body-phase failures get the same
            # bounded retryable classification as open-phase ones.
            raise FetchError(f"fetch failed for {url}: {error}",
                             retryable=True) from None
        except (ssl.SSLCertVerificationError, OSError,
                http.client.HTTPException) as error:
            # Malformed framing and other body-phase failures are not
            # propagation-shaped: fail closed without retry (R200).
            raise FetchError(f"fetch failed for {url}: {error}",
                             retryable=False) from None
    if len(data) > max_bytes:
        raise FetchError(f"response exceeds expected size cap for {url}")
    return data


def verify(staged, base_url):
    """Check deployed manifest + every asset against the staged artifact."""
    local_manifest = (staged / MANIFEST).read_bytes()
    document = json.loads(local_manifest)
    files = validate(document)
    client_id = os.environ.get("CF_ACCESS_CLIENT_ID", "")
    client_secret = os.environ.get("CF_ACCESS_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        # Distinct NOT_RUN: protected delivery was not verified at all.
        # Never fall back to an anonymous fetch with a green result.
        raise FetchError(
            "NOT_RUN: CF_ACCESS_CLIENT_ID and CF_ACCESS_CLIENT_SECRET "
            "must both be set for deployed-workspace verification")
    headers = {"User-Agent": "oneirifact-ci-verify",
               "CF-Access-Client-Id": client_id,
               "CF-Access-Client-Secret": client_secret}
    base = _canonical_base(base_url)
    # Asset propagation after deploy can lag; retry manifest parity briefly.
    # Redirect/policy/boundary failures are not propagation and fail at once.
    for attempt in range(18):
        try:
            if _fetch(base + MANIFEST, headers, MAX_MANIFEST) == local_manifest:
                break
        except FetchError as error:
            if not error.retryable or attempt == 17:
                raise
        if attempt < 17:
            time.sleep(10)
    else:
        raise ValueError("deployed manifest does not match staged manifest")

    # Cache-bust assets (never the manifest) with the manifest digest so a
    # stale edge-cached asset from a previous deploy cannot masquerade as
    # the current one. _validate_url allows exactly this generated query.
    verify_digest = sha(local_manifest)[:16]

    def check(entry):
        # Bind the raw staged file to the immutable manifest entry before
        # any fetch or transform: staged+served drift under a stale
        # manifest must not be accepted by comparing the two mutable
        # copies against each other.
        try:
            staged_size = (staged / entry["path"]).stat().st_size
        except OSError:
            return ("staged asset unreadable: %s manifest %d bytes "
                    "sha256 %s" % (entry["path"], entry["bytes"],
                                   entry["sha256"]))
        # Reject oversize or size-mismatched staged files explicitly,
        # before reading: substituting empty bytes for an oversize file
        # would let it false-accept against a manifest-valid empty
        # entry (R198). No asset fetch happens on this path.
        if staged_size > MAX_FILE or staged_size != entry["bytes"]:
            return ("staged asset drift: %s manifest %d bytes sha256 %s, "
                    "staged raw %d bytes sha256 %s" % (
                        entry["path"], entry["bytes"], entry["sha256"],
                        staged_size,
                        "oversize" if staged_size > MAX_FILE
                        else "size-mismatch"))
        try:
            with open(staged / entry["path"], "rb") as staged_file:
                # Bounded read: one byte past the manifest length is
                # enough to prove post-stat growth.
                staged_bytes = staged_file.read(entry["bytes"] + 1)
        except OSError:
            return ("staged asset unreadable: %s manifest %d bytes "
                    "sha256 %s" % (entry["path"], entry["bytes"],
                                   entry["sha256"]))
        if len(staged_bytes) != entry["bytes"] \
                or sha(staged_bytes) != entry["sha256"]:
            return ("staged asset drift: %s manifest %d bytes sha256 %s, "
                    "staged raw %d bytes sha256 %s" % (
                        entry["path"], entry["bytes"], entry["sha256"],
                        len(staged_bytes), sha(staged_bytes)))
        allowance = EDGE_INJECTION_ALLOWANCE \
            if entry["path"].lower().endswith((".html", ".htm")) else 0
        try:
            raw = _fetch(
                base + _canonical_request_path(
                    entry["path"], {e["path"] for e in files})
                + "?verify=" + verify_digest,
                headers, entry["bytes"] + allowance,
                verify_digest=verify_digest)
        except FetchError as error:
            raise FetchError(
                f"{entry['path']}: {error}",
                retryable=error.retryable) from None
        for candidate, _transform in _canonical_candidates(
                raw, entry["path"]):
            if len(candidate) == entry["bytes"] \
                    and sha(candidate) == entry["sha256"]:
                return None
        canonical = strip_edge_injection(raw, entry["path"])
        diff = next((i for i, pair in enumerate(zip(canonical, staged_bytes))
                     if pair[0] != pair[1]),
                    min(len(canonical), len(staged_bytes)))
        is_html = entry["path"].lower().endswith((".html", ".htm"))
        challenge_count = len(CHALLENGE_SCRIPT.findall(raw)) if is_html else 0
        beacon_count = len(BEACON_SCRIPT.findall(raw)) if is_html else 0
        # Redacted diagnostic only: raw staged/served and canonical sizes
        # and hashes, script counts and first-diff offset. Raw deployed
        # or staged bytes never enter public CI logs.
        return ("deployed asset mismatch: %s manifest %d bytes sha256 %s, "
                "staged raw %d bytes sha256 %s, served raw %d bytes "
                "sha256 %s, canonical %d bytes sha256 %s, edge scripts "
                "challenge=%d beacon=%d, first diff at %d" % (
                    entry["path"], entry["bytes"], entry["sha256"],
                    len(staged_bytes), sha(staged_bytes),
                    len(raw), sha(raw), len(canonical), sha(canonical),
                    challenge_count, beacon_count, diff))

    with ThreadPoolExecutor(max_workers=8) as pool:
        mismatches = [m for m in pool.map(check, files) if m]
    require(not mismatches, "\n".join(mismatches[:20]))
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("stage")
    prepare.add_argument("source", type=Path)
    prepare.add_argument("destination", type=Path)
    check = sub.add_parser("verify")
    check.add_argument("staged", type=Path)
    check.add_argument("base_url")
    args = parser.parse_args()
    if args.command == "verify":
        print(verify(args.staged, args.base_url))
    else:
        print(stage(args.source, args.destination, include=published_asset))


if __name__ == "__main__":
    main()
