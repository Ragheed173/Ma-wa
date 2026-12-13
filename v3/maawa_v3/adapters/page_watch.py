import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .base import AdapterError, Found, expect_ok


def discover(source, fetcher):
    if not source.endpoint:
        raise AdapterError(f"{source.id}: page_watch source has no endpoint")
    pattern = re.compile(source.get("link_pattern") or ".")
    host = urlsplit(source.endpoint).hostname
    html = expect_ok(fetcher.get(source.endpoint), "page_watch listing").body
    soup = BeautifulSoup(html, "html.parser")
    seen, items = set(), []
    for a in soup.find_all("a", href=True):
        url = urljoin(source.endpoint, a["href"]).split("#")[0]
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname != host or url in seen or not pattern.search(url):
            continue
        seen.add(url)
        items.append(Found(url=url, title=a.get_text(strip=True) or None, fmt="html"))
    return items
