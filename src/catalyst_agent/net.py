"""Shared HTTP client: one token bucket per host, retries with backoff, and a disk cache for immutable documents."""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

log = logging.getLogger(__name__)

DEFAULT_UA = "biotech-catalyst-agent/0.1 (+https://github.com/jensadeghi/biotech-catalyst-agent)"


def sec_user_agent() -> str:
    """SEC_USER_AGENT if set. In GitHub Actions without it, the repo owner's GitHub no-reply address, which follows
    SEC's 'name email' format without exposing a personal email."""
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER", "").strip()
    if not ua and owner:
        ua = f"biotech-catalyst-agent {owner}@users.noreply.github.com"
    return ua


class TokenBucket:
    """Allows at most `rate` requests per second, shared by every caller of the same host."""

    def __init__(self, rate: float):
        self.interval = 1.0 / rate
        self.lock = threading.Lock()
        self.next_at = 0.0

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            delay = self.next_at - now
            self.next_at = max(now, self.next_at) + self.interval
        if delay > 0:
            time.sleep(delay)


class HttpError(RuntimeError):
    def __init__(self, url: str, status: int, body: str = ""):
        snippet = "" if body.lstrip()[:1] == "<" else " ".join(body.split())[:200]   # HTML error pages say nothing useful
        super().__init__(f"HTTP {status} for {url}" + (f": {snippet}" if snippet else ""))
        self.url, self.status = url, status


class Http:
    def __init__(self, rates: dict[str, float], cache_dir: Path | None = None, timeout: float = 60.0):
        self.buckets = {host: TokenBucket(r) for host, r in rates.items()}
        self.cache_dir = cache_dir
        self.client = httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": DEFAULT_UA})
        self.request_counts: dict[str, int] = {}

    def _headers_for(self, host: str) -> dict[str, str]:
        if host.endswith("sec.gov"):
            ua = sec_user_agent()
            if not ua:
                raise RuntimeError("SEC_USER_AGENT is not set. SEC asks for 'Name contact@example.com'.")
            return {"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}
        if host.endswith("yahoo.com"):
            return {"User-Agent": "catalyst-agent/0.1"}
        return {}

    def get(self, url: str, params: dict | None = None, *, cache: bool = False, allow_404: bool = False,
            retries: int = 4) -> httpx.Response | None:
        cache_file = None
        if cache and self.cache_dir is not None:
            key = hashlib.sha256((url + repr(sorted((params or {}).items()))).encode()).hexdigest()
            cache_file = self.cache_dir / key[:2] / key
            if cache_file.exists():
                return httpx.Response(200, content=cache_file.read_bytes(), request=httpx.Request("GET", url))
        host = urlparse(url).hostname or ""
        bucket = self.buckets.get(host)
        for attempt in range(retries + 1):
            if bucket:
                bucket.wait()
            self.request_counts[host] = self.request_counts.get(host, 0) + 1
            try:
                resp = self.client.get(url, params=params, headers=self._headers_for(host))
            except httpx.TransportError as e:
                if attempt == retries:
                    raise
                log.warning("transport error %s on %s, retrying", e, url)
                time.sleep(2 ** attempt)
                continue
            if resp.status_code == 404 and allow_404:
                return None
            if resp.status_code in (429, 500, 502, 503, 504) or (resp.status_code == 403 and host.endswith("sec.gov") and attempt < 2):
                if attempt == retries:
                    raise HttpError(url, resp.status_code, resp.text)
                wait = float(resp.headers.get("Retry-After", 0) or 0) or 2 ** (attempt + 1)
                log.warning("HTTP %s on %s, waiting %.0fs", resp.status_code, url, wait)
                time.sleep(min(wait, 120))
                continue
            if resp.status_code >= 400:
                raise HttpError(url, resp.status_code, resp.text)
            if cache_file is not None:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_bytes(resp.content)
            return resp
        return None

    def close(self) -> None:
        self.client.close()
