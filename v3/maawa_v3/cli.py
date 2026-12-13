"""Command line entry point: python -m maawa_v3 <command>. Used by the scheduled discovery job and for local runs."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import audit
from .discovery import run_discovery
from .fetch import HttpFetcher
from .netguard import allowed_hosts_for
from .notifications import notify, notify_discovery_summary
from .registry import load_registry
from .staging import StagingError, stage_snapshot

DEFAULT_REGISTRY = os.path.join(os.path.dirname(__file__), "..", "..", "config", "sources.yaml")


def _store_from_env(env=os.environ):
    if env.get("R2_ENDPOINT_URL"):
        from .storage import s3_store_from_env

        return s3_store_from_env(env)
    from .storage import LocalRawStore

    return LocalRawStore(env.get("V3_RAW_DIR") or os.path.expanduser("~/maawa-raw"))


def main(argv=None, db=None, store=None, fetcher=None, out=print, password_fn=None) -> int:
    parser = argparse.ArgumentParser(prog="maawa_v3")
    parser.add_argument("--registry", default=DEFAULT_REGISTRY)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("discover", "status", "mapping-review", "publish-approved"):
        sub.add_parser(name)
    st = sub.add_parser("stage")
    st.add_argument("--ai", action="store_true", help="add AI column suggestions for cleared sources (Gemini/Groq)")
    dm = sub.add_parser("dismiss", help="reject waiting files of one source whose title does not match --keep-title")
    dm.add_argument("--source", required=True)
    dm.add_argument("--keep-title", required=True, help="case-insensitive regex; matching files are kept")
    cs = sub.add_parser("confirm-suggested", help="apply the suggested column mapping to waiting files of the named sources, then validate")
    cs.add_argument("--source", action="append", required=True, help="source id (repeatable)")
    cu = sub.add_parser("create-user")
    cu.add_argument("username")
    cu.add_argument("--role", choices=["admin", "reviewer"], required=True)
    args = parser.parse_args(argv)

    sources = load_registry(args.registry)
    if db is None:
        from .db import ensure_indexes, get_db

        db = get_db()
        ensure_indexes(db)
    store = store or _store_from_env()

    if args.command == "discover":
        if fetcher is None:
            hosts = sorted({h for s in sources for h in allowed_hosts_for(s)})
            fetcher = HttpFetcher(hosts)
        summary = run_discovery(sources, fetcher, store, db)
        notify_discovery_summary(db, summary)
        out(json.dumps(summary, sort_keys=True))
        return 0

    if args.command == "stage":
        by_id = {s.id: s for s in sources}
        ai_client = None
        if args.ai:
            from .ai.client import AIClient
            from .ai.providers import providers_from_env

            ai_client = AIClient(providers_from_env(os.environ), db)
        results = []
        for snap in list(db.snapshots.find({"state": {"$in": ["DISCOVERED", "STAGED"]}})):
            src = by_id.get(snap["source_id"])
            if src is None:
                continue
            try:
                res = stage_snapshot(db, store, src, snap["_id"], ai_client=ai_client)
            except StagingError as exc:
                res = {"status": "error", "error": str(exc)}
            if res["status"] == "mapping_required":
                notify(db, "mapping_required", f"{src.id}: new or changed schema needs a mapping")
            elif res["status"] == "failed":
                notify(db, "validation_failed", f"{src.id}: {res['error']}", severity="error")
            results.append({"source_id": src.id, "status": res["status"]})
        out(json.dumps(results, sort_keys=True))
        return 0

    if args.command == "create-user":
        import getpass

        from .users import create_user

        password = (password_fn or (lambda: getpass.getpass("Password (min 12 chars): ")))()
        if db.users.find_one({"username": args.username.lower()}):
            raise SystemExit(f"user {args.username} already exists")
        create_user(db, args.username, password, args.role)
        audit.log(db, "cli", "user.created", args.username.lower(), {"role": args.role})
        out(f"created {args.role} {args.username.lower()}")
        return 0

    if args.command == "mapping-review":
        from .mapping import suggest_mapping

        groups: dict = {}
        for snap in db.snapshots.find({"state": "MAPPING_REQUIRED"}):
            schema = db.schemas.find_one({"snapshot_id": snap["_id"]})
            if schema is None:
                continue
            g = groups.setdefault((snap["source_id"], schema["fingerprint"]), {"schema": schema, "files": []})
            g["files"].append(snap.get("title") or snap.get("url") or str(snap["_id"]))
        if not groups:
            out("Nothing waiting for a mapping.")
            return 0
        for (source_id, fingerprint), g in sorted(groups.items()):
            profile = g["schema"]["profile"]
            suggestions = suggest_mapping(profile)
            out(f"=== {source_id}  schema {fingerprint[:8]}  ({len(g['files'])} file(s) share this schema)")
            for title in g["files"]:
                out(f"  file: {title}")
            for col in profile["columns"]:
                sug = suggestions.get(col["name"])
                samples = " | ".join(str(x)[:30] for x in col.get("samples", [])[:2])
                out(f"  - {col['name']!r} [{col['type']}] e.g. {samples}  ->  "
                    f"{sug['target'] + ' (' + sug['confidence'] + ')' if sug else 'ignore'}")
        return 0

    if args.command == "confirm-suggested":
        from .mapping import MappingError, suggest_mapping
        from .staging import confirm_mapping

        by_id = {s.id: s for s in sources}
        for sid in args.source:
            src = by_id.get(sid)
            if src is None:
                raise SystemExit(f"unknown source {sid}")
            for snap in list(db.snapshots.find({"source_id": sid, "state": "MAPPING_REQUIRED"})):
                schema = db.schemas.find_one({"snapshot_id": snap["_id"]})
                if schema is None:
                    continue
                suggestions = suggest_mapping(schema["profile"])
                mapping = {c["name"]: (suggestions[c["name"]]["target"] if c["name"] in suggestions else "ignore")
                           for c in schema["profile"]["columns"]}
                title = snap.get("title") or sid
                try:
                    confirm_mapping(db, src, snap["_id"], mapping, actor="cli")
                    res = stage_snapshot(db, store, src, snap["_id"], actor="cli")
                    out(f"{sid}: {title}: {res['status']}" + (f" ({res['error']})" if res.get("error") else ""))
                except (MappingError, StagingError) as exc:
                    out(f"{sid}: {title}: not confirmed ({exc})")
        return 0

    if args.command == "publish-approved":
        from .release import ReleaseError, publish

        rel = db.releases.find_one({"state": "APPROVED"}, sort=[("created_at", -1)])
        if rel is None:
            out("No approved release to publish (approve a candidate first).")
            return 1
        try:
            publish(db, {s.id: s for s in sources}, rel["release_id"], actor="cli")
        except ReleaseError as exc:
            out(f"Not published: {exc}")
            return 1
        out(f"Published {rel['release_id']}")
        return 0

    if args.command == "dismiss":
        import re

        from .lifecycle import transition

        keep = re.compile(args.keep_title, re.IGNORECASE)
        n = 0
        for snap in list(db.snapshots.find({"source_id": args.source, "state": "MAPPING_REQUIRED"})):
            if not keep.search(snap.get("title") or ""):
                transition(db, snap["_id"], "REJECTED", "cli", note="dismissed: out of scope or superseded")
                n += 1
        out(f"dismissed {n} file(s) of {args.source}")
        return 0

    if args.command == "status":
        states: dict = {}
        for s in db.snapshots.find({}):
            states[s["state"]] = states.get(s["state"], 0) + 1
        out(json.dumps({"snapshots_by_state": states, "checked_at": audit.utcnow()}, sort_keys=True))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
