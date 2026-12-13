"""Local development server (works on Windows, where gunicorn does not): `python v3/dev_server.py`.

Same configuration as wsgi.py (environment variables only). Binds to 127.0.0.1 only; never use it for deployment.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from wsgi import app  # noqa: E402

if __name__ == "__main__":
    print("Admin:  http://127.0.0.1:8000/admin\nMap:    http://127.0.0.1:8000/v3/map\nStop with Ctrl+C")
    app.run(host="127.0.0.1", port=8000, debug=False)
