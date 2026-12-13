"""Dataset snapshot lifecycle: nine states, explicit transitions, every change audited."""
from __future__ import annotations

from . import audit

TRANSITIONS = {
    "DISCOVERED": {"STAGED", "FAILED"},
    "STAGED": {"MAPPING_REQUIRED", "VALIDATED", "FAILED"},
    "MAPPING_REQUIRED": {"STAGED", "REJECTED"},
    "VALIDATED": {"IN_REVIEW", "FAILED", "REJECTED"},
    "IN_REVIEW": {"PUBLISHED", "REJECTED", "VALIDATED"},
    "PUBLISHED": {"SUPERSEDED", "ROLLED_BACK"},
    "FAILED": {"DISCOVERED"},
    "REJECTED": set(),
    "SUPERSEDED": {"PUBLISHED"},  # only by rollback to the previous release
    "ROLLED_BACK": set(),
}


class LifecycleError(RuntimeError):
    pass


def allowed_next(state: str) -> set:
    return set(TRANSITIONS.get(state, set()))


def transition(db, snapshot_id, new_state: str, actor: str, note: str | None = None) -> None:
    if new_state not in TRANSITIONS:
        raise LifecycleError(f"unknown state {new_state}")
    snap = db.snapshots.find_one({"_id": snapshot_id})
    if snap is None:
        raise LifecycleError("snapshot not found")
    current = snap["state"]
    if new_state not in TRANSITIONS.get(current, set()):
        raise LifecycleError(f"{current} -> {new_state} is not allowed")
    res = db.snapshots.update_one({"_id": snapshot_id, "state": current}, {"$set": {"state": new_state}})
    if res.modified_count != 1:
        raise LifecycleError("snapshot changed concurrently; reload and retry")
    audit.log(db, actor, "snapshot.state", f"{snap['source_id']}:{snap['sha256'][:12]}" if "sha256" in snap else snap["source_id"],
              {"from": current, "to": new_state, "note": note})
