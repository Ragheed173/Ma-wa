"""Production entry point: `gunicorn --chdir v3 wsgi:app`. Reads configuration from the environment only."""
import os

from maawa_v3.cli import _store_from_env
from maawa_v3.db import ensure_indexes, get_db
from maawa_v3.registry import load_registry
from maawa_v3.web.app import create_app

db = get_db()
ensure_indexes(db)
read_db = get_db(os.environ["MONGO_V3_READONLY_URI"]) if os.environ.get("MONGO_V3_READONLY_URI") else None
registry = os.path.join(os.path.dirname(__file__), "..", "config", "sources.yaml")
app = create_app(db, {s.id: s for s in load_registry(registry)}, _store_from_env(),
                 secret_key=os.environ["V3_SECRET_KEY"], secure_cookies=os.environ.get("V3_INSECURE_COOKIES") != "1",
                 read_db=read_db)
