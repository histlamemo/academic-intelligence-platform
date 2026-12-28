"""Minimal stdlib HTTP client for the OpenAlex and Crossref APIs.

Approved approach: urllib only, explicit timeouts, limited retries on
transient failures (429 / 5xx / network), Retry-After respected.
URLs containing API keys are never logged or included in exceptions
sent to the UI. Callers translate LiteratureUnavailable into Turkish
user messages.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from aip.logging_config import get_logger

logger = get_logger("aip.literature.client")

USER_AGENT = "AkademikalZekaPlatformu/0.1 (local academic auditing)"
TIMEOUT_SECONDS = 10
MAX_ATTEMPTS = 3


class LiteratureUnavailable(Exception):
    """Raised when a literature service cannot be reached / answered.

    `reason` is a machine-stable token, never a URL or credential.
    """

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _retry_after_seconds(headers) -> float | None:
    if headers is None:
        return None
    value = headers.get("Retry-After")
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def get_json(url: str, params: dict | None = None) -> dict:
    """GET JSON with timeout + bounded retries. Raises LiteratureUnavailable."""
    if params:
        query = urllib.parse.urlencode(
            {k: v for k, v in params.items() if v is not None}
        )
        url = f"{url}?{query}"

    last_reason = "network_error"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as resp:
                body = resp.read()
            return json.loads(body.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise LiteratureUnavailable("not_found") from exc
            if exc.code == 429 or 500 <= exc.code < 600:
                last_reason = "rate_limited" if exc.code == 429 else "service_error"
                logger.warning(
                    "literature.retryable_http status=%s attempt=%s",
                    exc.code,
                    attempt,
                )
                if attempt < MAX_ATTEMPTS:
                    wait = _retry_after_seconds(exc.headers)
                    time.sleep(wait if wait is not None else float(2 ** (attempt - 1)))
                continue
            logger.warning("literature.bad_request status=%s", exc.code)
            raise LiteratureUnavailable("bad_request") from exc
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            json.JSONDecodeError,
            UnicodeDecodeError,
        ) as exc:
            last_reason = "network_error"
            logger.warning(
                "literature.network_error attempt=%s error=%s",
                attempt,
                type(exc).__name__,
            )
            if attempt < MAX_ATTEMPTS:
                time.sleep(float(2 ** (attempt - 1)))
            continue
    raise LiteratureUnavailable(last_reason)
