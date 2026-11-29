"""Bounded HTTP429 handling for immutable, independently verified source bytes.

Only rate-limit responses are retried. Callers retain their exact URL, request
headers, read bounds and all source integrity checks. The default budget is
four attempts and at most 60 seconds of cumulative scheduled retry delay.
"""
from datetime import timezone
from email.utils import parsedate_to_datetime
import math
import time
import urllib.error
import urllib.request


def retry_after_seconds(value):
    if not value:
        return None
    value = value.strip()
    if value.isascii() and value.isdecimal():
        return float(value)
    try:
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return max(0., date.timestamp() - time.time())
    except (TypeError, ValueError, OverflowError):
        return None


def open_pinned_url(request, *, timeout=45, max_attempts=4, max_wait_s=60):
    if type(max_attempts) is not int or max_attempts < 1:
        raise ValueError('positive HTTP attempt budget required')
    if not math.isfinite(max_wait_s) or max_wait_s < 0:
        raise ValueError('finite nonnegative HTTP retry wait budget required')
    waited = 0.
    for attempt in range(1, max_attempts + 1):
        try:
            return urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise
            delay = retry_after_seconds(error.headers.get('Retry-After') if error.headers else None)
            error.close()
            if attempt == max_attempts:
                raise
            if delay is None:
                delay = 2. ** attempt
            # A valid server deadline must never be shortened to fit our budget.
            if delay > max_wait_s - waited:
                raise
            time.sleep(delay)
            waited += delay
