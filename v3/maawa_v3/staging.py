"""Staging: profile a discovered file, require a confirmed mapping for any new schema, validate, diff, report."""
from __future__ import annotations

from . import audit
from .diff import diff_records
from .lifecycle import transition
from .ai.mapping_ai import suggest_columns_ai
from .mapping import MappingError, suggest_mapping, validate_mapping
from .registry import can_send_to_llm
from .schema import profile_table
from .storage import IntegrityError
from .tabular import TabularError, read_table
from .validate import validate_table

TABULAR = {"csv", "xlsx", "json"}
BASELINE_STATES = ["VALIDATED", "IN_REVIEW", "PUBLISHED", "SUPERSEDED"]
LIST_CAP = 1000


class StagingError(RuntimeError):
    pass


def _fail(db, snap, message, actor):
    db.snapshots.update_one({"_id": snap["_id"]}, {"$set": {"error": message}})
    transition(db, snap["_id"], "FAILED", actor, note=message)
    return {"status": "failed", "error": message}


def _baseline(db, snap):
    cur = db.snapshots.find({"source_id": snap["source_id"], "_id": {"$ne": snap["_id"]},
                             "state": {"$in": BASELINE_STATES}, "discovered_at": {"$lte": snap["discovered_at"]}})
    prior = sorted(cur, key=lambda s: s["discovered_at"])
    return prior[-1] if prior else None


def stage_snapshot(db, store, source, snapshot_id, actor: str = "staging", ai_client=None) -> dict:
    snap = db.snapshots.find_one({"_id": snapshot_id})
    if snap is None or snap["state"] not in ("DISCOVERED", "STAGED"):
        raise StagingError(f"snapshot must be DISCOVERED or STAGED, is {snap and snap['state']}")
    if snap["state"] == "DISCOVERED":
        transition(db, snapshot_id, "STAGED", actor)
    if snap["file_type"] not in TABULAR:
        db.snapshots.update_one({"_id": snapshot_id}, {"$set": {"staging_note": "document: needs text extraction"}})
        return {"status": "document"}
    try:
        data = store.get(snap["storage_key"])
        table = read_table(data, snap["file_type"])
    except (IntegrityError, TabularError, OSError) as exc:
        return _fail(db, snap, str(exc), actor)
    profile = profile_table(table)
    fp = profile["fingerprint"]
    suggestions = {c: {**s, "source": "rules"} for c, s in suggest_mapping(profile).items()}
    if ai_client is not None and can_send_to_llm(source):
        used = {s["target"] for s in suggestions.values() if s["confidence"] == "high"}
        for col, s in suggest_columns_ai(ai_client, source, profile).items():
            current = suggestions.get(col)
            if (current is None or current["confidence"] == "low") and s["target"] not in used:
                suggestions[col] = s
                used.add(s["target"])
    db.schemas.update_one({"snapshot_id": snapshot_id},
                          {"$set": {"source_id": source.id, "profile": profile, "fingerprint": fp,
                                    "suggestions": suggestions, "at": audit.utcnow()}}, upsert=True)
    mapping_doc = db.mappings.find_one({"source_id": source.id, "schema_fingerprint": fp})
    if mapping_doc is None:
        transition(db, snapshot_id, "MAPPING_REQUIRED", actor, note="new or changed schema")
        return {"status": "mapping_required", "fingerprint": fp}
    cfg = {k: source.get(k) for k in ("identity_fields", "required", "date_format", "geo_bounds") if source.get(k) is not None}
    if not cfg.get("identity_fields"):
        return _fail(db, snap, "source has no identity_fields configured in the registry", actor)
    result = validate_table(table, mapping_doc["mapping"], cfg)
    db.staged_records.delete_many({"snapshot_id": snapshot_id})
    if result.records:
        db.staged_records.insert_many([{"snapshot_id": snapshot_id, "source_id": source.id, "identity": r["identity"],
                                        "hash": r["hash"], "fields": r["fields"], "warnings": r["warnings"]}
                                       for r in result.records])
    base = _baseline(db, snap)
    prev = {d["identity"]: d["hash"] for d in db.staged_records.find({"snapshot_id": base["_id"]})} if base else {}
    cur = {r["identity"]: r["hash"] for r in result.records}
    diff = diff_records(prev, cur, conflicting={c["identity"] for c in result.conflicts})
    report = {"snapshot_id": snapshot_id, "source_id": source.id, "schema_fingerprint": fp, "created_at": audit.utcnow(),
              "stats": result.stats, "quarantined": result.quarantined[:LIST_CAP],
              "quarantined_total": len(result.quarantined), "conflicts": result.conflicts[:LIST_CAP],
              "baseline_snapshot_id": base["_id"] if base else None,
              "diff": {"counts": {k: len(v) for k, v in diff.items()},
                       **{k: v[:LIST_CAP] for k, v in diff.items()}},
              "quality_score": round(result.stats["valid_share"], 4)}
    db.validation_reports.update_one({"snapshot_id": snapshot_id}, {"$set": report}, upsert=True)
    transition(db, snapshot_id, "VALIDATED", actor)
    return {"status": "validated", "stats": result.stats, "diff_counts": report["diff"]["counts"]}


def confirm_mapping(db, source, snapshot_id, mapping: dict, actor: str, require_identity: bool = True) -> None:
    snap = db.snapshots.find_one({"_id": snapshot_id})
    schema = db.schemas.find_one({"snapshot_id": snapshot_id})
    if snap is None or schema is None or snap["state"] != "MAPPING_REQUIRED":
        raise StagingError("snapshot is not waiting for a mapping")
    identity = source.get("identity_fields") or [] if require_identity else []
    if require_identity and not identity:
        raise StagingError("source has no identity_fields configured in the registry")
    flat = validate_mapping(mapping, schema["profile"], identity)  # raises MappingError; nothing is saved
    db.mappings.update_one({"source_id": source.id, "schema_fingerprint": schema["fingerprint"]},
                           {"$set": {"mapping": flat, "confirmed_by": actor, "confirmed_at": audit.utcnow()}}, upsert=True)
    audit.log(db, actor, "mapping.confirmed", f"{source.id}:{schema['fingerprint'][:12]}", {"mapping": flat})
    transition(db, snapshot_id, "STAGED", actor, note="mapping confirmed")
