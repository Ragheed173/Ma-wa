"""Candidate releases, hash-bound approval, atomic publication by pointer, rollback.

A release contains per-source monthly/regional aggregates only. Sources are never combined into one total.
"""
from __future__ import annotations

import hashlib
import json
import re

from . import audit
from .lifecycle import transition
from .notifications import notify
from .registry import can_publish


class ReleaseError(RuntimeError):
    pass


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]+", "_", s)


def _hash_docs(docs) -> str:
    clean = sorted(({k: v for k, v in d.items() if k != "_id"} for d in docs), key=lambda d: (d["month"], d["region"]))
    return hashlib.sha256(json.dumps(clean, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _aggregate(db, snapshot_id, source_id):
    """Per (month, region) totals. Region names that differ only by case or spacing are one group, shown with their
    most common spelling (ties broken alphabetically so the output is deterministic)."""
    groups: dict = {}
    spellings: dict = {}
    for rec in db.staged_records.find({"snapshot_id": snapshot_id}):
        f = rec["fields"]
        date = f.get("event_date")
        if not date:
            continue
        raw = f.get("governorate") or f.get("region")
        label = " ".join(str(raw).split()) if raw else "unspecified"
        folded = label.casefold()
        spellings.setdefault(folded, {}).setdefault(label, 0)
        spellings[folded][label] += 1
        g = groups.setdefault((date[:7], folded), {"records": 0, "measures": {}})
        g["records"] += 1
        for name, val in (f.get("measures") or {}).items():
            cur = g["measures"].get(name)
            if val is None:
                g["measures"].setdefault(name, None)  # missing stays null, never zero
            else:
                g["measures"][name] = (cur or 0) + val
    display = {k: sorted(v.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] for k, v in spellings.items()}
    return [{"source_id": source_id, "month": m, "region": display[r], "records": g["records"], "measures": g["measures"]}
            for (m, r), g in sorted(groups.items())]


def _latest(db, source_id, state):
    snaps = list(db.snapshots.find({"source_id": source_id, "state": state}))
    return max(snaps, key=lambda s: s["discovered_at"]) if snaps else None


def build_candidate(db, sources: dict, actor: str, release_id: str | None = None, now: str | None = None,
                    rebuild: bool = False) -> dict:
    """`rebuild=True` allows a candidate made only of already-published data (e.g. after an aggregation fix)."""
    now = now or audit.utcnow()
    release_id = release_id or "r_" + re.sub(r"\D", "", now)[:14]
    if db.releases.find_one({"release_id": release_id}):
        raise ReleaseError(f"release {release_id} already exists")
    inputs, outputs, excluded, created = [], [], [], []
    try:
        new_data = False
        for src in sources.values():
            fresh = _latest(db, src.id, "VALIDATED")
            if not can_publish(src, aggregate=True):
                if fresh:
                    excluded.append({"source_id": src.id, "reason": f"license {src.license_status} / not publishable"})
                continue
            chosen = fresh or _latest(db, src.id, "PUBLISHED")
            if chosen is None:
                continue
            new_data = new_data or fresh is not None
            docs = _aggregate(db, chosen["_id"], src.id)
            coll = f"rel_{_slug(release_id)}__{_slug(src.id)}"
            if docs:
                db[coll].insert_many([dict(d) for d in docs])
            created.append(coll)
            inputs.append({"source_id": src.id, "snapshot_id": chosen["_id"], "sha256": chosen["sha256"],
                           "carried_forward": fresh is None})
            outputs.append({"source_id": src.id, "collection": coll, "count": len(docs), "hash": _hash_docs(docs)})
        if not new_data and not (rebuild and inputs):
            raise ReleaseError("no publishable validated snapshots to release")
    except Exception:
        for coll in created:
            db[coll].drop()
        raise
    for i in inputs:
        if not i["carried_forward"]:
            transition(db, i["snapshot_id"], "IN_REVIEW", actor, note=f"release {release_id}")
    rel = {"release_id": release_id, "state": "CANDIDATE", "created_at": now, "created_by": actor, "inputs": inputs,
           "outputs": outputs, "excluded": excluded, "previous_release_id": None,
           "metrics": {"records_by_source": {o["source_id"]: sum(d["records"] for d in db[o["collection"]].find({}))
                                             for o in outputs}}}
    db.releases.insert_one(rel)
    audit.log(db, actor, "release.built", release_id, {"sources": [i["source_id"] for i in inputs],
                                                       "excluded": excluded}, now)
    notify(db, "approval_required", f"Release {release_id} is waiting for review", at=now)
    return rel


def _release(db, release_id, *states):
    rel = db.releases.find_one({"release_id": release_id})
    if rel is None:
        raise ReleaseError(f"unknown release {release_id}")
    if states and rel["state"] not in states:
        need = " or ".join(s.lower() for s in states)
        raise ReleaseError(f"release {release_id} must be {need}, is {rel['state']}")
    return rel


def _current_output_hashes(db, rel):
    return {o["collection"]: _hash_docs(list(db[o["collection"]].find({}))) for o in rel["outputs"]}


def approve(db, release_id: str, actor: str, confirm: str, comment: str | None = None, now: str | None = None) -> None:
    now = now or audit.utcnow()
    rel = _release(db, release_id, "CANDIDATE")
    if confirm != release_id:
        raise ReleaseError("confirm: type the exact release id to approve")
    live = _current_output_hashes(db, rel)
    for o in rel["outputs"]:
        if live[o["collection"]] != o["hash"]:
            raise ReleaseError("outputs changed after the candidate was built")
    db.approvals.insert_one({"release_id": release_id, "decision": "approved", "actor": actor, "comment": comment,
                             "decided_at": now,
                             "inputs": [{"source_id": i["source_id"], "snapshot_id": i["snapshot_id"], "sha256": i["sha256"]} for i in rel["inputs"]],
                             "outputs": [{"collection": o["collection"], "hash": o["hash"]} for o in rel["outputs"]]})
    db.releases.update_one({"release_id": release_id}, {"$set": {"state": "APPROVED"}})
    audit.log(db, actor, "release.approved", release_id, {"comment": comment}, now)


def reject(db, release_id: str, actor: str, reason: str, now: str | None = None) -> None:
    now = now or audit.utcnow()
    if not (reason or "").strip():
        raise ReleaseError("a reason is required to reject a release")
    rel = _release(db, release_id, "CANDIDATE", "APPROVED")
    for i in rel["inputs"]:
        if not i["carried_forward"]:
            transition(db, i["snapshot_id"], "REJECTED", actor, note=reason)
    db.approvals.insert_one({"release_id": release_id, "decision": "rejected", "actor": actor, "comment": reason, "decided_at": now})
    db.releases.update_one({"release_id": release_id}, {"$set": {"state": "REJECTED"}})
    audit.log(db, actor, "release.rejected", release_id, {"reason": reason}, now)
    notify(db, "dataset_rejected", f"Release {release_id} rejected", at=now)


def publish(db, sources: dict, release_id: str, actor: str, now: str | None = None) -> None:
    now = now or audit.utcnow()
    rel = _release(db, release_id, "APPROVED")
    approval = db.approvals.find_one({"release_id": release_id, "decision": "approved"}, sort=[("decided_at", -1)])
    if approval is None:
        raise ReleaseError("release must be approved")
    for bound in approval["inputs"]:
        snap = db.snapshots.find_one({"_id": bound["snapshot_id"]})
        if snap is None or snap["sha256"] != bound["sha256"] or snap["state"] not in ("IN_REVIEW", "PUBLISHED"):
            raise ReleaseError(f"input {bound['source_id']} changed after approval")
        src = sources.get(bound["source_id"])
        if src is None or not can_publish(src, aggregate=True):
            raise ReleaseError(f"license for {bound['source_id']} no longer allows publication")
    live = _current_output_hashes(db, rel)
    for bound in approval["outputs"]:
        if live.get(bound["collection"]) != bound["hash"]:
            raise ReleaseError("outputs changed after approval")
    pointer = db.pointers.find_one({"_id": "current_release"})
    prev_id = pointer["release_id"] if pointer else None
    new_pointer = {"release_id": release_id, "previous_release_id": prev_id, "published_at": now}
    if prev_id is None:
        try:
            db.pointers.insert_one({"_id": "current_release", **new_pointer})
        except Exception as exc:
            raise ReleaseError("another publication happened concurrently") from exc
    else:
        res = db.pointers.update_one({"_id": "current_release", "release_id": prev_id}, {"$set": new_pointer})
        if res.modified_count != 1:
            raise ReleaseError("another publication happened concurrently")
    new_snaps = {i["snapshot_id"] for i in rel["inputs"]}
    db.releases.update_one({"release_id": release_id}, {"$set": {"state": "PUBLISHED", "published_at": now,
                                                                "previous_release_id": prev_id}})
    for i in rel["inputs"]:
        if not i["carried_forward"]:
            transition(db, i["snapshot_id"], "PUBLISHED", actor, note=f"release {release_id}")
    if prev_id:
        prev = db.releases.find_one({"release_id": prev_id})
        db.releases.update_one({"release_id": prev_id}, {"$set": {"state": "SUPERSEDED"}})
        for i in prev["inputs"]:
            if i["snapshot_id"] not in new_snaps:
                transition(db, i["snapshot_id"], "SUPERSEDED", actor, note=f"replaced by {release_id}")
    audit.log(db, actor, "release.published", release_id, {"previous": prev_id}, now)
    notify(db, "release_published", f"Release {release_id} published", at=now)


def rollback(db, actor: str, reason: str, now: str | None = None) -> None:
    now = now or audit.utcnow()
    if not (reason or "").strip():
        raise ReleaseError("a reason is required to roll back")
    pointer = db.pointers.find_one({"_id": "current_release"})
    if pointer is None or not pointer.get("previous_release_id"):
        raise ReleaseError("no previous release to roll back to")
    cur = db.releases.find_one({"release_id": pointer["release_id"]})
    prev = db.releases.find_one({"release_id": pointer["previous_release_id"]})
    if prev is None or prev["state"] != "SUPERSEDED" or any(db[o["collection"]].count_documents({}) == 0 and o["count"] for o in prev["outputs"]):
        raise ReleaseError("previous release is not available (pruned or invalid)")
    res = db.pointers.update_one({"_id": "current_release", "release_id": cur["release_id"]},
                                 {"$set": {"release_id": prev["release_id"], "previous_release_id": prev.get("previous_release_id"),
                                           "published_at": now}})
    if res.modified_count != 1:
        raise ReleaseError("another publication happened concurrently")
    cur_ids = {i["snapshot_id"] for i in cur["inputs"]}
    prev_ids = {i["snapshot_id"] for i in prev["inputs"]}
    for sid in cur_ids - prev_ids:
        transition(db, sid, "ROLLED_BACK", actor, note=reason)
    for sid in prev_ids - cur_ids:
        transition(db, sid, "PUBLISHED", actor, note=f"rollback of {cur['release_id']}")
    db.releases.update_one({"release_id": cur["release_id"]}, {"$set": {"state": "ROLLED_BACK"}})
    db.releases.update_one({"release_id": prev["release_id"]}, {"$set": {"state": "PUBLISHED"}})
    audit.log(db, actor, "release.rolled_back", cur["release_id"], {"to": prev["release_id"], "reason": reason}, now)
    notify(db, "rollback_completed", f"Rolled back {cur['release_id']} to {prev['release_id']}", at=now)


def current_release_view(db) -> dict | None:
    pointer = db.pointers.find_one({"_id": "current_release"})
    if not pointer:
        return None
    rel = db.releases.find_one({"release_id": pointer["release_id"]})
    return {"release_id": rel["release_id"], "published_at": pointer["published_at"],
            "previous_release_id": pointer.get("previous_release_id"),
            "outputs": [{"source_id": o["source_id"], "collection": o["collection"], "count": o["count"]} for o in rel["outputs"]]}


def prune_releases(db, keep: int = 3) -> list:
    pointer = db.pointers.find_one({"_id": "current_release"})
    current = pointer["release_id"] if pointer else None
    published = sorted((r for r in db.releases.find({"published_at": {"$exists": True}, "pruned": {"$ne": True}})),
                       key=lambda r: r["published_at"], reverse=True)
    dropped = []
    for rel in published[keep:]:
        if rel["release_id"] == current:
            continue
        for o in rel["outputs"]:
            db[o["collection"]].drop()
        db.releases.update_one({"release_id": rel["release_id"]}, {"$set": {"pruned": True}})
        audit.log(db, "system", "release.pruned", rel["release_id"], {})
        dropped.append(rel["release_id"])
    return sorted(dropped)
