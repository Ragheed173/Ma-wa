"""Serve the V3 web app with synthetic published data for browser tests. Never uses real data or a real database."""
import os
import sys
import tempfile

import mongomock

HERE = os.path.dirname(__file__)
sys.path[:0] = [os.path.join(HERE, "..", ".."), os.path.join(HERE, "..")]

from helpers import add_validated, publishable_source  # noqa: E402
from maawa_v3.db import ensure_indexes  # noqa: E402
from maawa_v3.release import approve, build_candidate, publish  # noqa: E402
from maawa_v3.storage import LocalRawStore  # noqa: E402
from maawa_v3.web.app import create_app  # noqa: E402

db = mongomock.MongoClient().maawa_v3
ensure_indexes(db)
A, B = publishable_source("synthetic-a"), publishable_source("synthetic-b")
srcs = {"synthetic-a": A, "synthetic-b": B}
rec = lambda i, d, g, n: (i, {"event_date": d, "governorate": g, "measures": {"structures": n}})  # noqa: E731


def release(rid, day, a_records):
    add_validated(db, "synthetic-a", a_records, discovered_at=f"2026-12-{day}T00:00:00Z")
    if rid == "r1":
        add_validated(db, "synthetic-b", [rec("x", "2026-01-09", "Jenin", 100)])
    build_candidate(db, srcs, actor="e2e", release_id=rid, now=f"2026-12-{day}T00:00:00Z")
    approve(db, rid, actor="e2e", confirm=rid)
    publish(db, srcs, rid, actor="e2e", now=f"2026-12-{day}T01:00:00Z")


A1 = [rec("1", "2026-01-05", "Jenin", 2), rec("2", "2026-01-20", "Jenin", 3), rec("3", "2026-02-02", "Tulkarm", 4),
      rec("4", "2026-03-03", "Hebron", 7),
      rec("g1", "2026-02-10", "Gaza Strip", 5), rec("g2", "2026-03-10", "Gaza Strip", 6)]  # region-level only: not mappable
release("r1", "12", A1)
app = create_app(db, srcs, LocalRawStore(tempfile.mkdtemp(prefix="maawa-e2e-")), secret_key="e2e", secure_cookies=False,
                 public_rate_limit=10_000)


@app.get("/__test/publish2")  # exists only in this test server
def publish2():
    release("r2", "20", A1 + [rec("5", "2026-04-04", "Nablus", 9)])
    return "ok"


if __name__ == "__main__":
    app.run(port=int(sys.argv[1]) if len(sys.argv) > 1 else 8765)
