"""Daily discovery: check registered sources, download new/changed files, fingerprint and store them privately.

Nothing found here is ever published. Files from sources whose license is not cleared are stored for private use only.
"""
from __future__ import annotations

from . import audit
from .adapters import discover_items
from .adapters.base import AdapterError
from .fetch import FetchError
from .filetypes import FileTypeError, detect_type
from .netguard import GuardError
from .registry import can_publish
from .robots import RobotsChecker
from .storage import sha256_hex

REFUSED = "unavailable"


def _snapshot_base(source, found, data, ftype, key, now, resp_headers):
    return {
        "source_id": source.id, "url": found.url, "title": found.title, "external_id": found.external_id,
        "sha256": sha256_hex(data), "size": len(data), "file_type": ftype, "storage_key": key,
        "state": "DISCOVERED", "discovered_at": now, "acquisition": "automatic",
        "etag": resp_headers.get("etag"), "last_modified": resp_headers.get("last-modified"),
        "publisher_modified": found.modified, "published": found.published,
        "category": source.category, "license_status": source.license_status,
        "publishable": can_publish(source),
    }


def _set_status(db, source_id, availability, now, detail=None, changed=False):
    update = {"availability": availability, "last_checked": now, "detail": detail}
    if changed:
        update["last_changed"] = now
    db.source_status.update_one({"source_id": source_id}, {"$set": update}, upsert=True)


def _check_source(source, fetcher, store, db, now, summary, robots=None):
    allow_html = source.adapter == "page_watch" or bool(source.get("accept_html"))
    try:
        items = discover_items(source, fetcher)
    except (AdapterError, FetchError, GuardError) as exc:
        summary["unavailable"] += 1
        _set_status(db, source.id, REFUSED, now, str(exc))
        audit.log(db, "discovery", "source.unavailable", source.id, {"reason": str(exc)}, now)
        return
    changed = False
    problem = None
    for found in items:
        prev = db.snapshots.find_one({"source_id": source.id, "url": found.url}, sort=[("discovered_at", -1)])
        headers = {}
        if prev and prev.get("etag"):
            headers["If-None-Match"] = prev["etag"]
        if prev and prev.get("last_modified"):
            headers["If-Modified-Since"] = prev["last_modified"]
        if robots is not None and not robots.allowed(found.url):
            problem = f"disallowed by robots.txt: {found.url}"
            continue
        try:
            resp = fetcher.get(found.url, headers)
        except (FetchError, GuardError) as exc:
            problem = str(exc)
            continue
        if resp.status == 304:
            summary["unchanged"] += 1
            continue
        if resp.status != 200:
            problem = f"HTTP {resp.status} for {found.url}"  # refusals are recorded, never bypassed
            continue
        try:
            ftype = detect_type(resp.body, found.url, allow_html=allow_html)
        except FileTypeError as exc:
            summary["rejected"] += 1
            audit.log(db, "discovery", "file.rejected", source.id, {"url": found.url, "reason": str(exc)}, now)
            continue
        digest = sha256_hex(resp.body)
        if db.snapshots.find_one({"source_id": source.id, "sha256": digest}):
            summary["unchanged"] += 1
            continue
        key = store.put(source.id, resp.body)
        doc = _snapshot_base(source, found, resp.body, ftype, key, now, resp.headers)
        doc["previous_sha256"] = prev["sha256"] if prev else None
        db.snapshots.insert_one(doc)
        audit.log(db, "discovery", "snapshot.discovered", f"{source.id}:{digest}",
                  {"url": found.url, "size": doc["size"], "file_type": ftype, "previous_sha256": doc["previous_sha256"]}, now)
        summary["new_snapshots"] += 1
        changed = True
    if problem and not changed:
        summary["unavailable"] += 1
        _set_status(db, source.id, REFUSED, now, problem)
        audit.log(db, "discovery", "source.unavailable", source.id, {"reason": problem}, now)
    else:
        _set_status(db, source.id, "available", now, None, changed)


def run_discovery(sources, fetcher, store, db, now: str | None = None) -> dict:
    now = now or audit.utcnow()
    summary = {"started": now, "sources_checked": 0, "new_snapshots": 0, "unchanged": 0,
               "unavailable": 0, "rejected": 0}
    robots = RobotsChecker(fetcher)
    for source in sources:
        if source.adapter == "manual":
            db.source_status.delete_one({"source_id": source.id})  # never auto-checked; drop a stale status from an older setup
            continue
        summary["sources_checked"] += 1
        try:
            crawl = source.adapter in ("file_url", "page_watch")
            _check_source(source, fetcher, store, db, now, summary, robots if crawl else None)
        except Exception as exc:  # one source must never stop the run; fail closed for that source
            summary["unavailable"] += 1
            _set_status(db, source.id, REFUSED, now, f"unexpected error: {type(exc).__name__}")
            audit.log(db, "discovery", "source.error", source.id, {"error": repr(exc)}, now)
    return summary


def ingest_manual(source, filename: str, data: bytes, store, db, actor: str, now: str | None = None) -> dict:
    now = now or audit.utcnow()
    ftype = detect_type(data, filename)
    digest = sha256_hex(data)
    existing = db.snapshots.find_one({"source_id": source.id, "sha256": digest})
    if existing:
        return existing
    key = store.put(source.id, data)
    doc = {"source_id": source.id, "url": f"manual:{filename}", "title": filename, "external_id": None,
           "sha256": digest, "size": len(data), "file_type": ftype, "storage_key": key, "state": "DISCOVERED",
           "discovered_at": now, "acquisition": "manual", "etag": None, "last_modified": None,
           "publisher_modified": None, "published": None, "category": source.category,
           "license_status": source.license_status, "publishable": can_publish(source), "previous_sha256": None}
    res = db.snapshots.insert_one(doc)
    doc["_id"] = res.inserted_id
    audit.log(db, actor, "snapshot.uploaded", f"{source.id}:{digest}", {"filename": filename, "size": len(data)}, now)
    return doc
