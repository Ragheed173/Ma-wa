"""HTTP fetching with the SSRF guard on every hop. Refusals (401/403/429) are returned, never bypassed.

202 means "accepted, not ready yet" (some hosts prepare a download on first request), so it is polled a few times with
a bounded wait; if it never completes it is returned as-is and reported as unavailable."""
from __future__ import annotations

import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urljoin

from .netguard import check_url, system_resolver

USER_AGENT = "maawa-v3-discovery/0.1 (+research; respects robots and access restrictions)"
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 3
MAX_202_POLLS = 3
MAX_202_WAIT = 15


class FetchError(RuntimeError):
    pass


@dataclass
class Response:
    status: int
    headers: dict = field(default_factory=dict)
    body: bytes = b""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def default_transport(url: str, headers: dict, max_bytes: int, timeout: float = 30.0) -> Response:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        resp = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as err:
        return Response(err.code, {k.lower(): v for k, v in err.headers.items()}, b"")
    except urllib.error.URLError as err:
        raise FetchError(f"network error: {err.reason}") from err
    with resp:
        body = resp.read(max_bytes + 1)
        if len(body) > max_bytes:
            raise FetchError("response exceeds size limit")
        return Response(resp.status, {k.lower(): v for k, v in resp.headers.items()}, body)


class HttpFetcher:
    def __init__(self, allowed_hosts, resolver=system_resolver, transport=default_transport, max_bytes=50 * 1024 * 1024,
                 sleep=time.sleep):
        self.sleep = sleep
        self.allowed = list(allowed_hosts)
        self.resolver = resolver
        self.transport = transport
        self.max_bytes = max_bytes

    def get(self, url: str, headers: dict | None = None) -> Response:
        headers = dict(headers or {})
        polls = 0
        for _ in range(MAX_REDIRECTS + 1 + MAX_202_POLLS):
            check_url(url, self.allowed, self.resolver)
            resp = self.transport(url, headers, self.max_bytes)
            if resp.status == 202 and polls < MAX_202_POLLS:
                polls += 1
                try:
                    wait = float(resp.headers.get("retry-after", ""))
                except ValueError:
                    wait = 5.0 * polls
                self.sleep(min(max(wait, 1.0), MAX_202_WAIT))
                continue
            if resp.status in REDIRECT_STATUSES and resp.headers.get("location"):
                url = urljoin(url, resp.headers["location"])
                continue
            return resp
        raise FetchError("too many redirects")
