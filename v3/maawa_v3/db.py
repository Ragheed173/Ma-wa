"""MongoDB access for the isolated `maawa_v3` database, with the indexes the workflow relies on."""
from __future__ import annotations

import os

DB_NAME = "maawa_v3"


def get_db(uri: str | None = None, name: str = DB_NAME):
    from pymongo import MongoClient

    uri = uri or os.environ["MONGO_V3_URI"]
    if name != DB_NAME:
        raise ValueError("V3 code only writes to the maawa_v3 database")
    return MongoClient(uri, serverSelectionTimeoutMS=5000)[name]


def ensure_indexes(db) -> None:
    db.snapshots.create_index([("source_id", 1), ("sha256", 1)], unique=True)
    db.snapshots.create_index([("source_id", 1), ("url", 1), ("discovered_at", -1)])
    db.snapshots.create_index([("state", 1)])
    db.source_status.create_index([("source_id", 1)], unique=True)
    db.audit_log.create_index([("at", -1)])
    db.audit_log.create_index([("target", 1)])
    db.releases.create_index([("release_id", 1)], unique=True)
    db.approvals.create_index([("release_id", 1), ("decided_at", -1)])
    db.mappings.create_index([("source_id", 1), ("schema_fingerprint", 1)], unique=True)
    db.users.create_index([("username", 1)], unique=True)
