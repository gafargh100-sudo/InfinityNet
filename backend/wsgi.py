"""Production WSGI entry point. Run with Gunicorn, never Flask's dev server."""
from __future__ import annotations

import os

from werkzeug.security import check_password_hash

from backend.app import app, init_db

password_hash = os.environ.get("INFINITYNET_ADMIN_PASSWORD_HASH", "")
if not password_hash or password_hash.startswith("REPLACE_"):
    raise RuntimeError("Set INFINITYNET_ADMIN_PASSWORD_HASH to a real Werkzeug password hash")
try:
    check_password_hash(password_hash, "startup-hash-format-check")
except (TypeError, ValueError) as exc:
    raise RuntimeError("INFINITYNET_ADMIN_PASSWORD_HASH is not a valid Werkzeug hash") from exc

if not os.environ.get("INFINITYNET_ADMIN_USER", "admin").strip():
    raise RuntimeError("INFINITYNET_ADMIN_USER must not be empty")

if not os.environ.get("INFINITYNET_DB"):
    raise RuntimeError("INFINITYNET_DB must point to persistent storage (for example /data/infinitynet.sqlite3)")

init_db()

from backend.lifecycle import register_lifecycle
from backend.gateway import register_gateway

register_lifecycle(app)
register_gateway(app)
