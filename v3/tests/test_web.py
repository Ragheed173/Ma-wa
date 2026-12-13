import io
import re
import tempfile
import unittest

import mongomock

from maawa_v3.db import ensure_indexes
from maawa_v3.discovery import ingest_manual
from maawa_v3.release import approve, build_candidate, publish
from maawa_v3.storage import LocalRawStore
from maawa_v3.users import UserError, authenticate, create_user
from maawa_v3.web.app import create_app
from helpers import add_validated, make_source, publishable_source

PW = "correct horse battery"
A = publishable_source("src-a")
PRIV = make_source(id="src-p", adapter="manual", endpoint=None, raw={"identity_fields": ["record_id"]})
RECS = [("1", {"event_date": "2026-01-05", "governorate": "Jenin", "measures": {"structures": 2}})]


def csrf_from(html: str) -> str:
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


class WebBase(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().maawa_v3
        ensure_indexes(self.db)
        self.store = LocalRawStore(tempfile.mkdtemp(prefix="maawa-raw-"))
        self.sources = {"src-a": A, "src-p": PRIV}
        create_user(self.db, "admin", PW, "admin")
        create_user(self.db, "rev", PW, "reviewer")
        self.app = create_app(self.db, self.sources, self.store, secret_key="test-secret", secure_cookies=False)
        self.client = self.app.test_client()

    def login(self, client=None, user="admin", password=PW):
        c = client or self.client
        page = c.get("/admin/login").get_data(as_text=True)
        return c.post("/admin/login", data={"username": user, "password": password, "csrf": csrf_from(page)})

    def token(self, client=None, path="/admin"):
        return csrf_from((client or self.client).get(path).get_data(as_text=True))


class UsersTest(WebBase):
    def test_passwords_are_hashed_and_weak_ones_refused(self):
        doc = self.db.users.find_one({"username": "admin"})
        self.assertNotIn(PW, str(doc))
        self.assertIsNotNone(authenticate(self.db, "admin", PW))
        self.assertIsNone(authenticate(self.db, "admin", "wrong password!!"))
        self.assertIsNone(authenticate(self.db, "nobody", PW))
        with self.assertRaises(UserError):
            create_user(self.db, "x", "short", "admin")
        with self.assertRaises(UserError):
            create_user(self.db, "y", PW, "superuser")


class AuthTest(WebBase):
    def test_admin_pages_require_login(self):
        for path in ("/admin", "/admin/inbox", "/admin/releases", "/admin/activity", "/admin/sources"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 302, path)
            self.assertIn("/admin/login", r.headers["Location"])

    def test_login_flow_and_generic_error(self):
        bad = self.login(password="nope nope nope nope")
        self.assertEqual(bad.status_code, 401)
        self.assertNotIn("password is wrong", bad.get_data(as_text=True).lower())
        self.assertEqual(self.client.get("/admin").status_code, 302)
        ok = self.login()
        self.assertEqual(ok.status_code, 302)
        self.assertEqual(self.client.get("/admin").status_code, 200)

    def test_login_requires_csrf_token(self):
        r = self.client.post("/admin/login", data={"username": "admin", "password": PW})
        self.assertEqual(r.status_code, 400)

    def test_repeated_failures_lock_the_account_temporarily(self):
        for _ in range(5):
            self.login(password="bad bad bad bad bad")
        locked = self.login()  # correct password, but locked
        self.assertEqual(locked.status_code, 429)

    def test_security_headers_and_cookie_flags(self):
        r = self.client.get("/admin/login")
        self.assertIn("default-src 'self'", r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("no-store", r.headers["Cache-Control"])
        resp = self.login()
        cookies = [c for c in resp.headers.getlist("Set-Cookie") if c.startswith("session=")]
        self.assertTrue(cookies)
        self.assertTrue(all("HttpOnly" in c and "SameSite=Strict" in c for c in cookies))
        secure_app = create_app(self.db, self.sources, self.store, secret_key="s", secure_cookies=True)
        c2 = secure_app.test_client()
        page = c2.get("/admin/login", base_url="https://localhost").get_data(as_text=True)
        resp2 = c2.post("/admin/login", base_url="https://localhost",
                        data={"username": "admin", "password": PW, "csrf": csrf_from(page)})
        self.assertTrue(all("Secure" in c for c in resp2.headers.getlist("Set-Cookie") if c.startswith("session=")))

    def test_logout_ends_session(self):
        self.login()
        tok = self.token()
        self.client.post("/admin/logout", data={"csrf": tok})
        self.assertEqual(self.client.get("/admin").status_code, 302)


class WorkflowTest(WebBase):
    def make_candidate(self):
        add_validated(self.db, "src-a", RECS)
        return build_candidate(self.db, self.sources, actor="admin", release_id="r1", now="2026-12-12T00:00:00Z")

    def test_post_without_csrf_is_rejected(self):
        self.login()
        self.make_candidate()
        r = self.client.post("/admin/releases/r1/approve", data={"confirm": "r1"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.db.releases.find_one({"release_id": "r1"})["state"], "CANDIDATE")

    def test_review_page_shows_rights_diff_and_excluded_sources(self):
        self.login()
        self.make_candidate()
        html = self.client.get("/admin/releases/r1").get_data(as_text=True)
        self.assertIn("src-a", html)
        self.assertIn("cleared_aggregates_only", html)
        self.assertIn("Approve", html)

    def test_admin_can_approve_and_publish_through_the_web_ui(self):
        self.login()
        self.make_candidate()
        tok = self.token(path="/admin/releases/r1")
        r = self.client.post("/admin/releases/r1/approve", data={"confirm": "r1", "csrf": tok, "comment": "ok"})
        self.assertEqual(r.status_code, 302)
        r = self.client.post("/admin/releases/r1/publish", data={"csrf": tok})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db.pointers.find_one({"_id": "current_release"})["release_id"], "r1")
        self.assertEqual(self.db.audit_log.find_one({"action": "release.published"})["actor"], "admin")

    def test_wrong_confirmation_text_is_refused_with_message(self):
        self.login()
        self.make_candidate()
        tok = self.token(path="/admin/releases/r1")
        r = self.client.post("/admin/releases/r1/approve", data={"confirm": "nope", "csrf": tok}, follow_redirects=True)
        self.assertIn("confirm", r.get_data(as_text=True).lower())
        self.assertEqual(self.db.releases.find_one({"release_id": "r1"})["state"], "CANDIDATE")

    def test_reviewer_can_approve_but_not_publish_rollback_or_upload(self):
        rc = self.app.test_client()
        self.login(rc, "rev")
        self.make_candidate()
        tok = self.token(rc, "/admin/releases/r1")
        self.assertEqual(rc.post("/admin/releases/r1/approve", data={"confirm": "r1", "csrf": tok}).status_code, 302)
        self.assertEqual(rc.post("/admin/releases/r1/publish", data={"csrf": tok}).status_code, 403)
        self.assertEqual(rc.post("/admin/rollback", data={"csrf": tok, "reason": "x"}).status_code, 403)
        self.assertEqual(rc.post("/admin/upload", data={"csrf": tok, "source_id": "src-p"}).status_code, 403)
        self.assertIsNone(self.db.pointers.find_one({"_id": "current_release"}))

    def test_rollback_via_ui_requires_reason(self):
        self.login()
        add_validated(self.db, "src-a", RECS)
        build_candidate(self.db, self.sources, actor="admin", release_id="r1", now="2026-12-12T00:00:00Z")
        approve(self.db, "r1", actor="admin", confirm="r1")
        publish(self.db, self.sources, "r1", actor="admin", now="2026-12-12T01:00:00Z")
        tok = self.token(path="/admin/releases")
        r = self.client.post("/admin/rollback", data={"csrf": tok, "reason": ""}, follow_redirects=True)
        self.assertIn("reason", r.get_data(as_text=True).lower())

    def test_upload_rejects_unsafe_files_and_stages_valid_ones(self):
        self.login()
        tok = self.token(path="/admin/inbox")
        bad = self.client.post("/admin/upload", data={"csrf": tok, "source_id": "src-p",
                               "file": (io.BytesIO(b"<html><script>x</script></html>"), "x.csv")},
                               content_type="multipart/form-data", follow_redirects=True)
        self.assertIn("not accepted", bad.get_data(as_text=True))
        self.assertEqual(self.db.snapshots.count_documents({}), 0)
        good = self.client.post("/admin/upload", data={"csrf": tok, "source_id": "src-p",
                                "file": (io.BytesIO(b"id,date\n1,2026-01-01\n"), "ok.csv")},
                                content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(self.db.snapshots.count_documents({}), 1)
        self.assertEqual(self.db.snapshots.find_one({})["state"], "MAPPING_REQUIRED")
        self.assertIn("mapping", good.get_data(as_text=True).lower())

    def test_inbox_hides_already_staged_documents_unless_all_is_requested(self):
        self.login()
        base = {"source_id": "src-p", "file_type": "html", "discovered_at": "2026-12-12T00:00:00Z", "url": "x", "sha256": "0" * 64}
        self.db.snapshots.insert_one({**base, "title": "Contact Us (noise)", "state": "STAGED", "sha256": "1" * 64})
        self.db.snapshots.insert_one({**base, "title": "Needs mapping file", "state": "MAPPING_REQUIRED", "file_type": "xlsx", "sha256": "2" * 64})
        page = self.client.get("/admin/inbox").get_data(as_text=True)
        self.assertIn("Needs mapping file", page)
        self.assertNotIn("Contact Us (noise)", page)
        self.assertIn("/admin/inbox?all=1", page)
        full = self.client.get("/admin/inbox?all=1").get_data(as_text=True)
        self.assertIn("Contact Us (noise)", full)

    def test_unknown_source_upload_is_refused(self):
        self.login()
        tok = self.token(path="/admin/inbox")
        r = self.client.post("/admin/upload", data={"csrf": tok, "source_id": "not-registered",
                             "file": (io.BytesIO(b"id\n1\n"), "a.csv")}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 400)

    def test_mapping_form_confirms_and_stages(self):
        self.login()
        tok = self.token(path="/admin/inbox")
        self.client.post("/admin/upload", data={"csrf": tok, "source_id": "src-p",
                         "file": (io.BytesIO(b"id,date\n1,2026-01-01\n"), "ok.csv")}, content_type="multipart/form-data")
        sid = str(self.db.snapshots.find_one({})["_id"])
        page = self.client.get(f"/admin/snapshots/{sid}/mapping").get_data(as_text=True)
        self.assertIn("event_date", page)
        r = self.client.post(f"/admin/snapshots/{sid}/mapping", data={"csrf": csrf_from(page), "col__id": "record_id", "col__date": "event_date"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.db.snapshots.find_one({})["state"], "VALIDATED")


class PublicApiTest(WebBase):
    def publish_one(self):
        add_validated(self.db, "src-a", RECS)
        build_candidate(self.db, self.sources, actor="admin", release_id="r1", now="2026-12-12T00:00:00Z")
        approve(self.db, "r1", actor="admin", confirm="r1")
        publish(self.db, self.sources, "r1", actor="admin", now="2026-12-12T01:00:00Z")

    def test_no_release_yet(self):
        r = self.client.get("/api/v3/release")
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.get_json()["release"])

    def test_current_release_and_data_are_public_without_internal_fields(self):
        self.publish_one()
        rel = self.client.get("/api/v3/release").get_json()["release"]
        self.assertEqual(rel["release_id"], "r1")
        data = self.client.get("/api/v3/data/src-a").get_json()
        self.assertEqual(data["rows"][0]["month"], "2026-01")
        self.assertEqual(data["rows"][0]["region"], "Jenin")
        self.assertEqual(data["precision"], "governorate")
        self.assertEqual(data["release_id"], "r1")
        def keys(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    yield k
                    yield from keys(v)
            elif isinstance(x, list):
                for v in x:
                    yield from keys(v)

        for k in list(keys(rel)) + list(keys(data)):
            self.assertNotIn(k, {"_id", "storage_key", "sha256", "snapshot_id", "collection", "inputs"})
        self.assertNotIn("raw/", str(rel) + str(data))

    def test_unpublished_or_private_sources_are_not_served(self):
        self.publish_one()
        self.assertEqual(self.client.get("/api/v3/data/src-p").status_code, 404)
        self.assertEqual(self.client.get("/api/v3/data/unknown").status_code, 404)

    def test_etag_allows_cheap_polling(self):
        self.publish_one()
        first = self.client.get("/api/v3/release")
        again = self.client.get("/api/v3/release", headers={"If-None-Match": first.headers["ETag"]})
        self.assertEqual(again.status_code, 304)

    def test_public_api_rate_limits_per_client(self):
        app = create_app(self.db, self.sources, self.store, secret_key="s", secure_cookies=False, public_rate_limit=3)
        c = app.test_client()
        codes = [c.get("/api/v3/release").status_code for _ in range(5)]
        self.assertEqual(codes[:3], [200, 200, 200])
        self.assertEqual(codes[3], 429)

    def test_public_map_page_has_strict_csp_and_serves_only_whitelisted_assets(self):
        page = self.client.get("/v3/map")
        self.assertEqual(page.status_code, 200)
        csp = page.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertIn("connect-src 'self'", csp)
        self.assertIn(b'lang="en"', page.data)
        js = self.client.get("/v3/static/map.js")
        self.assertEqual(js.status_code, 200)
        self.assertIn("javascript", js.headers["Content-Type"])
        geo = self.client.get("/v3/static/west-bank.json").get_json()
        self.assertEqual(len(geo["features"]), 11)
        for bad in ("../app.py", "secret.txt", "..%2fapp.py", "map.html/../../app.py"):
            self.assertEqual(self.client.get(f"/v3/static/{bad}").status_code, 404, bad)

    def test_admin_session_is_not_needed_and_not_exposed_publicly(self):
        self.assertEqual(self.client.get("/api/v3/admin/anything").status_code, 404)


if __name__ == "__main__":
    unittest.main()
