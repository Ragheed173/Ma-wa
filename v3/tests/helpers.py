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


def add_validated(db, source_id, records, discovered_at="2026-12-01T00:00:00Z", sha=None, state="VALIDATED"):
    """Insert a snapshot plus its staged records. records: list of (identity, fields-dict)."""
    import hashlib

    sha = sha or hashlib.sha256(f"{source_id}{discovered_at}{records}".encode()).hexdigest()
    sid = db.snapshots.insert_one({"source_id": source_id, "sha256": sha, "state": state, "file_type": "csv",
                                   "discovered_at": discovered_at, "url": "x", "storage_key": f"raw/{source_id}/{sha}"}).inserted_id
    docs = []
    for ident, fields in records:
        base = {"record_id": ident, "event_date": None, "governorate": None, "region": None, "measures": {}}
        base.update(fields)
        docs.append({"snapshot_id": sid, "source_id": source_id, "identity": ident, "hash": f"h-{ident}", "fields": base})
    if docs:
        db.staged_records.insert_many(docs)
    return sid


def publishable_source(sid, status="cleared_aggregates_only"):
    return make_source(id=sid, license_status=status, publishable=True,
                       raw={"license": {"status": status, "reviewed_by": "me", "reviewed_on": "2026-12-12"}})
