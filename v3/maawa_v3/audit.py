"""Append-only audit log. Callers never update or delete entries."""
from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(db, actor: str, action: str, target: str, details: dict | None = None, at: str | None = None) -> None:
    db.audit_log.insert_one({"at": at or utcnow(), "actor": actor, "action": action, "target": target,
                             "details": details or {}})
