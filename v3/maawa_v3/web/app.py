"""Admin dashboard (server-rendered, no JavaScript) and the public read-only V3 API."""
from __future__ import annotations

import hmac
import os
import secrets
import time
from datetime import timedelta
from functools import wraps

from bson import ObjectId
from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request, send_from_directory, session,
                   url_for)

from .. import audit
from ..discovery import ingest_manual
from ..filetypes import FileTypeError
from ..mapping import CANONICAL, MappingError
from ..notifications import KINDS, list_unread, mark_read, notify
from ..registry import can_publish
from ..release import (ReleaseError, approve, build_candidate, current_release_view, publish, reject, rollback)
from ..schema import normalize_name
from ..staging import StagingError, confirm_mapping, stage_snapshot
from ..users import authenticate

PUBLIC_DIR = os.path.join(os.path.dirname(__file__), "public")
PUBLIC_FILES = {"map.html", "map.js", "map.css", "west-bank.json"}
MAP_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
           "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
MAX_UPLOAD = 50 * 1024 * 1024
LOCK_AFTER, LOCK_SECONDS = 5, 15 * 60
CSP = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
PUBLIC_NOTE = ("Verified updates: data change only when a person approves a release. Counts are source-specific "
               "and must not be summed across sources. Missing coverage is not zero.")


def _oid(value):
    try:
        return ObjectId(value)
    except Exception:
        abort(404)


def create_app(db, sources: dict, store, secret_key: str, secure_cookies: bool = True, public_rate_limit: int = 120,
               read_db=None, clock=time.time) -> Flask:
    app = Flask(__name__, static_url_path="/admin/static")
    app.config.update(SECRET_KEY=secret_key, MAX_CONTENT_LENGTH=MAX_UPLOAD, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_SECURE=secure_cookies,
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
    rdb = read_db if read_db is not None else db
    failures: dict = {}
    hits: dict = {}

    # ---------- common ----------
    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token
    app.jinja_env.globals["CANONICAL"] = sorted(CANONICAL - {"ignore"})

    @app.before_request
    def guard():
        if request.method == "POST" and request.path.startswith("/admin"):
            sent = request.form.get("csrf", "")
            if not sent or not hmac.compare_digest(sent, session.get("csrf", "")):
                abort(400, "missing or invalid CSRF token")

    @app.after_request
    def headers(resp):
        if request.path.startswith("/admin"):
            resp.headers["Cache-Control"] = "no-store"
            resp.headers["Content-Security-Policy"] = CSP
            resp.headers["X-Frame-Options"] = "DENY"
            resp.headers["Referrer-Policy"] = "no-referrer"
        else:
            resp.headers.setdefault("Content-Security-Policy", "default-src 'none'")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    def auth(role=None):
        def deco(fn):
            @wraps(fn)
            def wrapper(*a, **kw):
                if "user" not in session:
                    return redirect(url_for("login"))
                if role == "admin" and session.get("role") != "admin":
                    abort(403)
                g.user, g.role = session["user"], session["role"]
                return fn(*a, **kw)
            return wrapper
        return deco

    def back(endpoint="dashboard", **kw):
        return redirect(url_for(endpoint, **kw))

    # ---------- login ----------
    @app.route("/admin/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return render_template("login.html")
        name = request.form.get("username", "").strip().lower()
        now = clock()
        recent = [t for t in failures.get(name, []) if now - t < LOCK_SECONDS]
        failures[name] = recent
        if len(recent) >= LOCK_AFTER:
            audit.log(db, name or "?", "auth.locked", name or "?", {})
            return render_template("login.html", error="Too many attempts. Try again later."), 429
        user = authenticate(db, name, request.form.get("password", ""))
        if user is None:
            failures[name].append(now)
            audit.log(db, name or "?", "auth.failed", name or "?", {})
            return render_template("login.html", error="Invalid credentials."), 401
        failures.pop(name, None)
        session.clear()
        session.permanent = True
        session.update(user=user["username"], role=user["role"], csrf=secrets.token_urlsafe(24))
        audit.log(db, user["username"], "auth.login", user["username"], {})
        return back()

    @app.post("/admin/logout")
    @auth()
    def logout():
        audit.log(db, g.user, "auth.logout", g.user, {})
        session.clear()
        return redirect(url_for("login"))

    # ---------- pages ----------
    @app.get("/admin")
    @auth()
    def dashboard():
        states: dict = {}
        for s in db.snapshots.find({}):
            states[s["state"]] = states.get(s["state"], 0) + 1
        pending = db.releases.count_documents({"state": {"$in": ["CANDIDATE", "APPROVED"]}})
        unread = list_unread(db)
        return render_template("dashboard.html", states=states, pending=pending, view=current_release_view(db),
                               statuses=list(db.source_status.find({})), unread=unread,
                               last_error=db.snapshots.count_documents({"state": "FAILED"}))

    @app.get("/admin/sources")
    @auth()
    def sources_page():
        status = {s["source_id"]: s for s in db.source_status.find({})}
        return render_template("sources.html", sources=list(sources.values()), status=status)

    @app.get("/admin/inbox")
    @auth()
    def inbox():
        show_all = request.args.get("all") == "1"
        states = ["DISCOVERED", "MAPPING_REQUIRED", "VALIDATED", "FAILED"] + (["STAGED"] if show_all else [])
        snaps = list(db.snapshots.find({"state": {"$in": states}}).sort("discovered_at", -1).limit(200))
        return render_template("inbox.html", snaps=snaps, sources=list(sources.values()), show_all=show_all)

    @app.post("/admin/upload")
    @auth("admin")
    def upload():
        src = sources.get(request.form.get("source_id", ""))
        file = request.files.get("file")
        if src is None or file is None:
            abort(400, "unknown source or no file")
        data = file.read(MAX_UPLOAD + 1)
        try:
            snap = ingest_manual(src, file.filename or "upload", data, store, db, actor=g.user)
        except FileTypeError as exc:
            flash(f"File not accepted: {exc}")
            return back("inbox")
        notify(db, "dataset_uploaded", f"{src.id}: {file.filename} uploaded")
        if snap["state"] == "DISCOVERED":
            out = stage_snapshot(db, store, src, snap["_id"], actor=g.user)
            if out["status"] == "mapping_required":
                notify(db, "mapping_required", f"{src.id}: schema needs a mapping")
                flash("Uploaded. A column mapping is required before validation.")
            else:
                flash(f"Uploaded: {out['status']}")
        else:
            flash("This exact file was already uploaded.")
        return back("inbox")

    @app.route("/admin/snapshots/<sid>/mapping", methods=["GET", "POST"])
    @auth()
    def mapping_page(sid):
        oid = _oid(sid)
        snap = db.snapshots.find_one({"_id": oid})
        schema = db.schemas.find_one({"snapshot_id": oid})
        if snap is None or schema is None:
            abort(404)
        src = sources.get(snap["source_id"])
        if request.method == "POST":
            chosen = {}
            for col in schema["profile"]["columns"]:
                target = request.form.get(f"col__{col['name']}", "").strip() or "ignore"
                chosen[col["name"]] = target
            try:
                confirm_mapping(db, src, oid, chosen, actor=g.user)
                out = stage_snapshot(db, store, src, oid, actor=g.user)
                flash(f"Mapping saved; validation: {out['status']}")
            except (MappingError, StagingError) as exc:
                flash(f"Mapping not saved: {exc}")
                return redirect(url_for("mapping_page", sid=sid))
            return back("inbox")
        return render_template("mapping.html", snap=snap, schema=schema, source=src)

    @app.post("/admin/build")
    @auth("admin")
    def build():
        try:
            rel = build_candidate(db, sources, actor=g.user, rebuild=request.form.get("rebuild") == "1")
            flash(f"Candidate release {rel['release_id']} built.")
            return back("release_page", release_id=rel["release_id"])
        except ReleaseError as exc:
            flash(str(exc))
            return back("inbox")

    @app.get("/admin/releases")
    @auth()
    def releases():
        rels = list(db.releases.find({}).sort("created_at", -1).limit(100))
        return render_template("releases.html", rels=rels, view=current_release_view(db))

    @app.get("/admin/releases/<release_id>")
    @auth()
    def release_page(release_id):
        rel = db.releases.find_one({"release_id": release_id})
        if rel is None:
            abort(404)
        rows = []
        for i in rel["inputs"]:
            src = sources.get(i["source_id"])
            rep = db.validation_reports.find_one({"snapshot_id": i["snapshot_id"]})
            out = next(o for o in rel["outputs"] if o["source_id"] == i["source_id"])
            rows.append({"input": i, "source": src, "report": rep, "output": out})
        approval = db.approvals.find_one({"release_id": release_id}, sort=[("decided_at", -1)])
        return render_template("release.html", rel=rel, rows=rows, approval=approval)

    def act(fn, release_id, ok_message):
        try:
            fn()
            flash(ok_message)
        except ReleaseError as exc:
            flash(str(exc))
        return back("release_page", release_id=release_id)

    @app.post("/admin/releases/<release_id>/approve")
    @auth()
    def approve_route(release_id):
        return act(lambda: approve(db, release_id, g.user, request.form.get("confirm", ""), request.form.get("comment")),
                   release_id, "Release approved.")

    @app.post("/admin/releases/<release_id>/reject")
    @auth()
    def reject_route(release_id):
        return act(lambda: reject(db, release_id, g.user, request.form.get("reason", "")), release_id, "Release rejected.")

    @app.post("/admin/releases/<release_id>/publish")
    @auth("admin")
    def publish_route(release_id):
        return act(lambda: publish(db, sources, release_id, g.user), release_id, "Release published.")

    @app.post("/admin/rollback")
    @auth("admin")
    def rollback_route():
        try:
            rollback(db, g.user, request.form.get("reason", ""))
            flash("Rolled back to the previous release.")
        except ReleaseError as exc:
            flash(str(exc))
        return back("releases")

    @app.get("/admin/activity")
    @auth()
    def activity():
        return render_template("activity.html", log=list(db.audit_log.find({}).sort("at", -1).limit(100)),
                               notes=list(db.notifications.find({}).sort("at", -1).limit(50)))

    @app.post("/admin/notifications/<nid>/read")
    @auth()
    def read_note(nid):
        mark_read(db, _oid(nid), g.user)
        return back("activity")

    # ---------- public read-only API ----------
    def limited():
        now = clock()
        key = request.remote_addr or "?"
        window = [t for t in hits.get(key, []) if now - t < 60]
        if len(window) >= public_rate_limit:
            hits[key] = window
            return True
        window.append(now)
        hits[key] = window
        return False

    @app.before_request
    def public_limit():
        if request.path.startswith("/api/v3/") and limited():
            return jsonify(error="rate limit exceeded"), 429

    def public_source(src, rows):
        return {"id": src.id, "name": src.name, "publisher": src.get("publisher"), "category": src.category,
                "attribution": (src.get("license") or {}).get("attribution"), "rows": rows}

    @app.get("/api/v3/release")
    def api_release():
        view = current_release_view(rdb)
        if view is None:
            return jsonify(release=None, mode="verified_update", note=PUBLIC_NOTE)
        etag = f'"{view["release_id"]}"'
        if request.headers.get("If-None-Match") == etag:
            resp = app.response_class(status=304)
            resp.headers["ETag"] = etag
            return resp
        pub = [public_source(sources[o["source_id"]], o["count"]) for o in view["outputs"]
               if o["source_id"] in sources and can_publish(sources[o["source_id"]], aggregate=True)]
        resp = jsonify(release={"release_id": view["release_id"], "published_at": view["published_at"], "sources": pub},
                       mode="verified_update", note=PUBLIC_NOTE)
        resp.headers["ETag"] = etag
        resp.headers["Cache-Control"] = "public, max-age=60"
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp

    @app.get("/api/v3/data/<source_id>")
    def api_data(source_id):
        view = current_release_view(rdb)
        src = sources.get(source_id)
        out = next((o for o in (view or {}).get("outputs", []) if o["source_id"] == source_id), None)
        if view is None or src is None or out is None or not can_publish(src, aggregate=True):
            abort(404)
        rows = [{"month": d["month"], "region": d["region"], "records": d["records"], "measures": d["measures"]}
                for d in rdb[out["collection"]].find({}).sort([("month", 1), ("region", 1)])]
        resp = jsonify(release_id=view["release_id"], source=public_source(src, len(rows)), precision="governorate",
                       note=PUBLIC_NOTE, rows=rows)
        resp.headers["Cache-Control"] = "public, max-age=60"
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp

    @app.get("/v3/map")
    def public_map():
        resp = send_from_directory(PUBLIC_DIR, "map.html", mimetype="text/html")
        resp.headers["Content-Security-Policy"] = MAP_CSP
        resp.headers["Cache-Control"] = "public, max-age=300"
        return resp

    @app.get("/v3/static/<name>")
    def public_asset(name):
        if name not in PUBLIC_FILES:
            abort(404)
        resp = send_from_directory(PUBLIC_DIR, name)
        resp.headers["Content-Security-Policy"] = MAP_CSP
        resp.headers["Cache-Control"] = "public, max-age=300"
        return resp

    @app.errorhandler(400)
    def bad_request(e):
        return (render_template("error.html", message=getattr(e, "description", "Bad request")), 400) \
            if request.path.startswith("/admin") else (jsonify(error="bad request"), 400)

    @app.errorhandler(403)
    def forbidden(e):
        return (render_template("error.html", message="Not allowed for your role."), 403) \
            if request.path.startswith("/admin") else (jsonify(error="forbidden"), 403)

    return app
