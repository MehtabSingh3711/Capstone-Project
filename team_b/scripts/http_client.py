"""
Shared HTTP client with retries, backoff, and academic User-Agent (Audit S5).
"""

from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
from typing import Any, Mapping, Optional

ACADEMIC_USER_AGENT = (
    "CapstoneResearch/1.0 (academic-audit@team-b.edu; study on crypto risk)"
)

DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": ACADEMIC_USER_AGENT,
    "Accept": "application/json",
}

RETRYABLE_HTTP_CODES = frozenset({429, 500, 502, 503, 504})
MAX_RETRIES = 4
BASE_BACKOFF_SEC = 0.75


def _merge_headers(extra: Optional[Mapping[str, str]]) -> dict[str, str]:
    merged = dict(DEFAULT_HEADERS)
    if extra:
        merged.update(extra)
    return merged


def urlopen_with_retry(
    req: urllib.request.Request,
    *,
    timeout: float = 15.0,
    max_retries: int = MAX_RETRIES,
) -> bytes:
    """Opens a request with bounded retries on transient failures and 429/5xx."""
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code not in RETRYABLE_HTTP_CODES or attempt >= max_retries:
                raise
        except (urllib.error.URLError, TimeoutError) as e:
            last_err = e
            if attempt >= max_retries:
                raise
        if attempt < max_retries:
            delay = BASE_BACKOFF_SEC * (2**attempt) + random.uniform(0, 0.35)
            time.sleep(delay)
    if last_err:
        raise last_err
    raise RuntimeError("urlopen_with_retry exhausted without response")


def fetch_json_get(
    url: str,
    *,
    headers: Optional[Mapping[str, str]] = None,
    timeout: float = 15.0,
) -> Any:
    req = urllib.request.Request(url, headers=_merge_headers(headers), method="GET")
    raw = urlopen_with_retry(req, timeout=timeout)
    return json.loads(raw.decode("utf-8"))


def fetch_json_post(
    url: str,
    payload: dict,
    *,
    headers: Optional[Mapping[str, str]] = None,
    timeout: float = 15.0,
) -> Any:
    merged = _merge_headers(headers)
    if "Content-Type" not in merged:
        merged["Content-Type"] = "application/json"
    data_bytes = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data_bytes, headers=merged, method="POST")
    raw = urlopen_with_retry(req, timeout=timeout)
    return json.loads(raw.decode("utf-8"))
