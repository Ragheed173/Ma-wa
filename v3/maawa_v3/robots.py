"""robots.txt compliance for crawl-style sources (file_url, page_watch). Documented APIs are exempt."""
from __future__ import annotations

from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from .fetch import USER_AGENT, FetchError
from .netguard import GuardError

AGENT = "maawa-v3-discovery"


class RobotsChecker:
    def __init__(self, fetcher):
        self.fetcher = fetcher
        self.cache: dict = {}

    def _parser(self, origin: str):
        if origin in self.cache:
            return self.cache[origin]
        parser = RobotFileParser()
        try:
            resp = self.fetcher.get(f"{origin}/robots.txt")
        except (FetchError, GuardError):
            parser = None  # cannot read it: do not crawl
        else:
            if resp.status == 200:
                parser.parse(resp.body.decode("utf-8", errors="replace").splitlines())
            elif 400 <= resp.status < 500:
                parser.parse([])  # no robots.txt: no restrictions
            else:
                parser = None  # server error: treat as disallow-all
        self.cache[origin] = parser
        return parser

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        parser = self._parser(f"{parts.scheme}://{parts.netloc}")
        return bool(parser) and parser.can_fetch(AGENT, url)
