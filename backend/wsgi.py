"""Production WSGI entry point. Run with Gunicorn, never Flask's dev server."""
from __future__ import annotations

import os

from backend.app import app, init_db

if not os.environ.get("INFINITYNET_ADMIN_PASSWORD_HASH"):
    raise RuntimeError("INFINITYNET_ADMIN_PASSWORD_HASH must be configured before startup")

if not os.environ.get("INFINITYNET_DB"):
    raise RuntimeError("INFINITYNET_DB must point to persistent storage (for example /data/infinitynet.sqlite3)")

from backend.lifecycle import register_lifecycle

init_db()
register_lifecycle(app)
