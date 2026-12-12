import io
import zipfile

from maawa_v3.fetch import Response
from maawa_v3.registry import Source


class FakeFetcher:
    """Serves canned responses by URL; records requests. Missing URL -> 404."""

    def __init__(self, routes):
        self.routes = routes
        self.requests = []

    def get(self, url, headers=None):
        self.requests.append((url, dict(headers or {})))
        r = self.routes.get(url)
        if r is None:
            return Response(404, {}, b"")
        if callable(r):
            return r(headers or {})
        return r


def ok(body, **headers):
    if isinstance(body, str):
        body = body.encode("utf-8")
    return Response(200, {k.lower().replace("_", "-"): v for k, v in headers.items()}, body)


def make_source(**kw):
    base = dict(id="src", name="Src", wave=1, adapter="file_url", endpoint="https://example.org/data.csv",
                category="demolitions", license_status="pending_review", publishable=False, raw={})
    raw = kw.pop("raw", {})
    base.update(kw)
    base["raw"] = {"id": base["id"], **raw}
    return Source(**base)


def xlsx_bytes(marker="x"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<x/>")
        z.writestr("xl/workbook.xml", f"<x>{marker}</x>")
    return buf.getvalue()
