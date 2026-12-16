"""INFINITY NET management API.

Safe-by-default prototype. Router integration is read-only; bandwidth policies
are stored and previewed, never applied to a live gateway by this service.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import subprocess
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent.parent
app = Flask(__name__, static_folder=None)
app.config["DATABASE"] = os.environ.get("INFINITYNET_DB", str(ROOT / "data" / "infinitynet.sqlite3"))
app.config["ADMIN_USERNAME"] = os.environ.get("INFINITYNET_ADMIN_USER", "admin")
app.config["ADMIN_PASSWORD_HASH"] = os.environ.get("INFINITYNET_ADMIN_PASSWORD_HASH", "")
app.config["TOKEN_TTL_HOURS"] = max(1, min(24, int(os.environ.get("INFINITYNET_TOKEN_TTL_HOURS", "12"))))
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
app.config["DEVICE_CHECKINS_PER_MINUTE"] = max(1, int(os.environ.get("INFINITYNET_DEVICE_CHECKINS_PER_MINUTE", "60")))
app.config["HEARTBEAT_TIMEOUT_SECONDS"] = max(30, min(86400, int(os.environ.get("INFINITYNET_HEARTBEAT_TIMEOUT_SECONDS", "180"))))


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def db():
    """Yield a short-lived SQLite connection and always close it."""
    path = Path(app.config["DATABASE"])
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS admin_tokens (
            token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, expires_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS login_attempts (
            ip_address TEXT NOT NULL, attempted_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_login_attempts_ip_time
            ON login_attempts(ip_address, attempted_at);
        CREATE TABLE IF NOT EXISTS devices (
            device_id TEXT PRIMARY KEY, label TEXT NOT NULL,
            token_hash TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
            last_seen TEXT, last_ip TEXT, created_at TEXT NOT NULL,
            policy_id INTEGER, rx_bytes INTEGER NOT NULL DEFAULT 0,
            tx_bytes INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS customers (
            customer_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
            contact TEXT, service_status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS device_checkin_limits (
            device_id TEXT PRIMARY KEY, window_started_at TEXT NOT NULL,
            request_count INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS policies (
            policy_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE, download_mbps REAL NOT NULL,
            upload_mbps REAL NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS usage_samples (
            id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT NOT NULL,
            rx_delta_bytes INTEGER NOT NULL, tx_delta_bytes INTEGER NOT NULL,
            rx_total_bytes INTEGER NOT NULL, tx_total_bytes INTEGER NOT NULL,
            recorded_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_usage_device_time
            ON usage_samples(device_id, recorded_at);
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL,
            subject TEXT, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS device_reports (
            device_id TEXT PRIMARY KEY, report_json TEXT NOT NULL,
            received_at TEXT NOT NULL,
            FOREIGN KEY(device_id) REFERENCES devices(device_id)
        );
        """)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(devices)")}
        if "policy_id" not in columns:
            conn.execute("ALTER TABLE devices ADD COLUMN policy_id INTEGER")
        if "rx_bytes" not in columns:
            conn.execute("ALTER TABLE devices ADD COLUMN rx_bytes INTEGER NOT NULL DEFAULT 0")
        if "tx_bytes" not in columns:
            conn.execute("ALTER TABLE devices ADD COLUMN tx_bytes INTEGER NOT NULL DEFAULT 0")
        if "customer_id" not in columns:
            conn.execute("ALTER TABLE devices ADD COLUMN customer_id TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_devices_customer ON devices(customer_id)")


def audit(event: str, subject: str | None = None) -> None:
    with db() as conn:
        conn.execute("INSERT INTO audit_log(event, subject, created_at) VALUES(?,?,?)",
                     (event, subject, utcnow().isoformat()))


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def bearer_token() -> str | None:
    header = request.headers.get("Authorization", "")
    scheme, _, value = header.partition(" ")
    return value.strip() if scheme.lower() == "bearer" and value.strip() else None


def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        token = bearer_token()
        if not token:
            return jsonify(error="administrator authentication required"), 401
        with db() as conn:
            row = conn.execute(
                "SELECT username, expires_at FROM admin_tokens WHERE token_hash=?",
                (token_digest(token),)
            ).fetchone()
        if not row or datetime.fromisoformat(row["expires_at"]) <= utcnow():
            return jsonify(error="invalid or expired administrator token"), 401
        request.admin_username = row["username"]
        request.admin_token_hash = token_digest(token)
        return fn(*args, **kwargs)
    return wrapped


def device_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        token = bearer_token()
        if not token:
            return jsonify(error="device token required"), 401
        now = utcnow()
        now_text = now.isoformat()
        cutoff = (now - timedelta(minutes=1)).isoformat()
        with db() as conn:
            row = conn.execute(
                """SELECT d.device_id,d.status,c.service_status
                   FROM devices d LEFT JOIN customers c ON c.customer_id=d.customer_id
                   WHERE d.token_hash=?""",
                (token_digest(token),)
            ).fetchone()
            if not row or row["status"] != "active":
                return jsonify(error="unknown or disabled device"), 401
            if row["service_status"] == "suspended":
                return jsonify(error="customer service is suspended; contact the network operator",
                               enforcement="backend-check-in-only; Wi-Fi access is not changed"), 403
            device_id = row["device_id"]
            conn.execute("""
                INSERT INTO device_checkin_limits(device_id,window_started_at,request_count)
                VALUES(?,?,1)
                ON CONFLICT(device_id) DO UPDATE SET
                    request_count=CASE
                        WHEN device_checkin_limits.window_started_at <= ? THEN 1
                        ELSE device_checkin_limits.request_count + 1 END,
                    window_started_at=CASE
                        WHEN device_checkin_limits.window_started_at <= ? THEN excluded.window_started_at
                        ELSE device_checkin_limits.window_started_at END
            """, (device_id, now_text, cutoff, cutoff))
            limit_row = conn.execute(
                "SELECT request_count FROM device_checkin_limits WHERE device_id=?",
                (device_id,)
            ).fetchone()
            if limit_row["request_count"] > app.config["DEVICE_CHECKINS_PER_MINUTE"]:
                return jsonify(error="device check-in rate limit exceeded; retry shortly"), 429
            conn.execute("UPDATE devices SET last_seen=?, last_ip=? WHERE device_id=?",
                         (now_text, request.remote_addr, device_id))
        request.device_id = device_id
        return fn(*args, **kwargs)
    return wrapped


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
    return response


@app.get("/")
def dashboard():
    return send_from_directory(ROOT / "dashboard", "index.html")


@app.get("/api/health")
def health():
    return jsonify(service="INFINITY NET", status="ok", mode="safe-prototype")


@app.post("/api/login")
def login():
    body = request.get_json(silent=True) or {}
    username = str(body.get("username", ""))
    password = str(body.get("password", ""))
    password_hash = app.config["ADMIN_PASSWORD_HASH"]
    if not password_hash:
        return jsonify(error="administrator password hash is not configured"), 503
    client_ip = request.remote_addr or "unknown"
    cutoff = (utcnow() - timedelta(minutes=10)).isoformat()
    with db() as conn:
        conn.execute("DELETE FROM login_attempts WHERE attempted_at < ?", (cutoff,))
        attempts = conn.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE ip_address=? AND attempted_at>=?",
            (client_ip, cutoff)
        ).fetchone()[0]
    if attempts >= 5:
        return jsonify(error="too many login attempts; try again in 10 minutes"), 429
    valid = hmac.compare_digest(username, app.config["ADMIN_USERNAME"]) and check_password_hash(password_hash, password)
    if not valid:
        with db() as conn:
            conn.execute("INSERT INTO login_attempts(ip_address,attempted_at) VALUES(?,?)",
                         (client_ip, utcnow().isoformat()))
        audit("admin_login_failed", username[:80])
        return jsonify(error="invalid credentials"), 401
    with db() as conn:
        conn.execute("DELETE FROM login_attempts WHERE ip_address=?", (client_ip,))
    token = secrets.token_urlsafe(32)
    expires = utcnow() + timedelta(hours=app.config["TOKEN_TTL_HOURS"])
    with db() as conn:
        conn.execute("INSERT INTO admin_tokens(token_hash, username, expires_at) VALUES(?,?,?)",
                     (token_digest(token), username, expires.isoformat()))
    audit("admin_login", username)
    return jsonify(token=token, expires_at=expires.isoformat())


@app.post("/api/logout")
@admin_required
def logout():
    with db() as conn:
        conn.execute("DELETE FROM admin_tokens WHERE token_hash=?", (request.admin_token_hash,))
    audit("admin_logout", request.admin_username)
    return jsonify(status="signed-out")


@app.get("/api/customers")
@admin_required
def list_customers():
    with db() as conn:
        rows = conn.execute("""
            SELECT c.customer_id,c.display_name,c.contact,c.service_status,
                   c.created_at,c.updated_at,COUNT(d.device_id) AS device_count
            FROM customers c LEFT JOIN devices d ON d.customer_id=c.customer_id
            GROUP BY c.customer_id ORDER BY c.created_at DESC
        """).fetchall()
    return jsonify(customers=[dict(row) for row in rows],
                   mode="account-management-only; no router access enforcement")


@app.post("/api/customers")
@admin_required
def create_customer():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="request body must be a JSON object"), 400
    name = str(body.get("display_name", "")).strip()
    contact = str(body.get("contact", "")).strip() or None
    if not name or len(name) > 100:
        return jsonify(error="display_name must be 1-100 characters"), 400
    if contact is not None and len(contact) > 120:
        return jsonify(error="contact must be 120 characters or fewer"), 400
    customer_id = "cust_" + secrets.token_hex(6)
    now = utcnow().isoformat()
    with db() as conn:
        conn.execute("""INSERT INTO customers
            (customer_id,display_name,contact,service_status,created_at,updated_at)
            VALUES(?,?,?,'active',?,?)""", (customer_id,name,contact,now,now))
    audit("customer_created", customer_id)
    return jsonify(customer_id=customer_id,display_name=name,contact=contact,
                   service_status="active",
                   note="Account record created; no network access has been provisioned."), 201


@app.patch("/api/customers/<customer_id>")
@admin_required
def update_customer(customer_id: str):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not body:
        return jsonify(error="request body must be a non-empty JSON object"), 400
    allowed = {"display_name", "contact", "service_status"}
    if set(body) - allowed:
        return jsonify(error="only display_name, contact and service_status may be updated"), 400
    with db() as conn:
        customer = conn.execute("SELECT * FROM customers WHERE customer_id=?",
                                (customer_id,)).fetchone()
        if not customer:
            return jsonify(error="customer not found"), 404
        name = str(body.get("display_name", customer["display_name"])).strip()
        contact_value = body.get("contact", customer["contact"])
        contact = str(contact_value).strip() if contact_value is not None else None
        status = body.get("service_status", customer["service_status"])
        if not name or len(name) > 100:
            return jsonify(error="display_name must be 1-100 characters"), 400
        if contact is not None and len(contact) > 120:
            return jsonify(error="contact must be 120 characters or fewer"), 400
        if status not in ("active", "suspended"):
            return jsonify(error="service_status must be active or suspended"), 400
        now = utcnow().isoformat()
        conn.execute("""UPDATE customers SET display_name=?,contact=?,
            service_status=?,updated_at=? WHERE customer_id=?""",
            (name,contact,status,now,customer_id))
    audit("customer_service_" + status if status != customer["service_status"]
          else "customer_updated", customer_id)
    return jsonify(customer_id=customer_id,display_name=name,contact=contact,
                   service_status=status,
                   enforcement="backend-check-in-only; Wi-Fi access is not changed")


@app.post("/api/devices/<device_id>/customer")
@admin_required
def assign_device_customer(device_id: str):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or "customer_id" not in body:
        return jsonify(error="customer_id is required; use null to unassign"), 400
    customer_id = body["customer_id"]
    if customer_id is not None and not isinstance(customer_id, str):
        return jsonify(error="customer_id must be a string or null"), 400
    with db() as conn:
        if not conn.execute("SELECT 1 FROM devices WHERE device_id=?", (device_id,)).fetchone():
            return jsonify(error="device not found"), 404
        if customer_id is not None and not conn.execute(
            "SELECT 1 FROM customers WHERE customer_id=?", (customer_id,)
        ).fetchone():
            return jsonify(error="customer not found"), 404
        conn.execute("UPDATE devices SET customer_id=? WHERE device_id=?",
                     (customer_id,device_id))
    audit("device_customer_assigned" if customer_id else "device_customer_unassigned",
          device_id)
    return jsonify(device_id=device_id,customer_id=customer_id,
                   note="Ownership record only; this does not configure Wi-Fi or a gateway.")


@app.get("/api/devices")
@admin_required
def list_devices():
    with db() as conn:
        rows = conn.execute(
            """SELECT d.device_id,d.label,d.status,d.last_seen,d.last_ip,d.created_at,
                      d.policy_id,p.name AS policy_name,d.rx_bytes,d.tx_bytes,
                      d.customer_id,c.display_name AS customer_name,c.service_status AS customer_service_status
               FROM devices d LEFT JOIN policies p ON p.policy_id=d.policy_id
               LEFT JOIN customers c ON c.customer_id=d.customer_id
               ORDER BY d.created_at DESC"""
        ).fetchall()
    return jsonify(devices=[dict(row) for row in rows])


@app.post("/api/devices")
@admin_required
def create_device():
    body = request.get_json(silent=True) or {}
    device_id = str(body.get("device_id", "")).strip()
    label = str(body.get("label", "")).strip()
    if not device_id or len(device_id) > 64 or not all(c.isalnum() or c in "-_." for c in device_id):
        return jsonify(error="device_id must be 1-64 letters, numbers, dots, dashes or underscores"), 400
    if not label or len(label) > 100:
        return jsonify(error="label must be 1-100 characters"), 400
    raw_token = secrets.token_urlsafe(32)
    try:
        with db() as conn:
            conn.execute(
                "INSERT INTO devices(device_id,label,token_hash,status,created_at) VALUES(?,?,?,?,?)",
                (device_id, label, token_digest(raw_token), "active", utcnow().isoformat())
            )
    except sqlite3.IntegrityError:
        return jsonify(error="device_id already exists"), 409
    audit("device_enrolled", device_id)
    # The raw credential is returned once; only its hash is persisted.
    return jsonify(device_id=device_id, device_token=raw_token, warning="Copy this token now. It cannot be retrieved later."), 201


@app.post("/api/devices/<device_id>/rotate-token")
@admin_required
def rotate_device_token(device_id: str):
    """Replace a device credential; the previous token stops working immediately."""
    raw_token = secrets.token_urlsafe(32)
    with db() as conn:
        cur = conn.execute(
            "UPDATE devices SET token_hash=? WHERE device_id=? AND status='active'",
            (token_digest(raw_token), device_id)
        )
    if not cur.rowcount:
        with db() as conn:
            exists = conn.execute("SELECT status FROM devices WHERE device_id=?",
                                  (device_id,)).fetchone()
        if not exists:
            return jsonify(error="device not found"), 404
        return jsonify(error="device is disabled; enablement workflow is not available"), 409
    audit("device_token_rotated", device_id)
    return jsonify(device_id=device_id, device_token=raw_token,
                   warning="Copy this token now. The previous token is revoked and this token cannot be retrieved later.")


@app.post("/api/devices/<device_id>/disable")
@admin_required
def disable_device(device_id: str):
    with db() as conn:
        cur = conn.execute("UPDATE devices SET status='disabled' WHERE device_id=?", (device_id,))
    if not cur.rowcount:
        return jsonify(error="device not found"), 404
    audit("device_disabled", device_id)
    return jsonify(device_id=device_id, status="disabled")


@app.post("/api/device/checkin")
@device_required
def device_checkin():
    body = request.get_json(silent=True)
    if body is None:
        body = {}
    if not isinstance(body, dict):
        return jsonify(error="request body must be a JSON object"), 400
    allowed_fields = {"rx_bytes", "tx_bytes", "agent"}
    if set(body) - allowed_fields:
        return jsonify(error="unsupported check-in fields"), 400
    counters = {}
    for field in ("rx_bytes", "tx_bytes"):
        if field in body:
            value = body[field]
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 9_223_372_036_854_775_807:
                return jsonify(error=f"{field} must be a non-negative integer"), 400
            counters[field] = value
    report = body.get("agent")
    if report is not None:
        expected = {"agent_version", "platform", "os_release", "python_version", "interfaces", "default_route"}
        if not isinstance(report, dict) or set(report) != expected:
            return jsonify(error="agent report has an invalid schema"), 400
        for field, limit in (("agent_version", 32), ("platform", 64), ("os_release", 64), ("python_version", 32)):
            value = report.get(field)
            if not isinstance(value, str) or not value or len(value) > limit:
                return jsonify(error=f"agent.{field} must be a non-empty string of at most {limit} characters"), 400
        interfaces = report.get("interfaces")
        if not isinstance(interfaces, list) or len(interfaces) > 32:
            return jsonify(error="agent.interfaces must be a list of at most 32 entries"), 400
        for interface in interfaces:
            if (not isinstance(interface, dict) or set(interface) != {"name", "up"}
                    or not isinstance(interface["name"], str) or not interface["name"]
                    or len(interface["name"]) > 15 or not isinstance(interface["up"], bool)):
                return jsonify(error="agent interface entry is invalid"), 400
        if not isinstance(report.get("default_route"), bool):
            return jsonify(error="agent.default_route must be boolean"), 400
    now = utcnow().isoformat()
    if report is not None:
        with db() as conn:
            conn.execute(
                "INSERT INTO device_reports(device_id,report_json,received_at) VALUES(?,?,?) "
                "ON CONFLICT(device_id) DO UPDATE SET report_json=excluded.report_json, received_at=excluded.received_at",
                (request.device_id, json.dumps(report, separators=(",", ":")), now))
    with db() as conn:
        assigned = conn.execute("""SELECT p.policy_id,p.name,p.download_mbps,p.upload_mbps
            FROM devices d LEFT JOIN policies p ON p.policy_id=d.policy_id AND p.enabled=1
            WHERE d.device_id=?""", (request.device_id,)).fetchone()
    policy = dict(assigned) if assigned and assigned["policy_id"] is not None else None
    usage = {"rx_delta_bytes": 0, "tx_delta_bytes": 0}
    if counters:
        with db() as conn:
            row = conn.execute("SELECT rx_bytes,tx_bytes FROM devices WHERE device_id=?",
                               (request.device_id,)).fetchone()
            old_rx, old_tx = row["rx_bytes"], row["tx_bytes"]
            new_rx = counters.get("rx_bytes", old_rx)
            new_tx = counters.get("tx_bytes", old_tx)
            delta_rx = new_rx - old_rx if new_rx >= old_rx else 0
            delta_tx = new_tx - old_tx if new_tx >= old_tx else 0
            conn.execute("UPDATE devices SET rx_bytes=?,tx_bytes=? WHERE device_id=?",
                         (new_rx, new_tx, request.device_id))
            conn.execute("""INSERT INTO usage_samples
                (device_id,rx_delta_bytes,tx_delta_bytes,rx_total_bytes,tx_total_bytes,recorded_at)
                VALUES(?,?,?,?,?,?)""", (request.device_id,delta_rx,delta_tx,new_rx,new_tx,now))
            usage = {"rx_delta_bytes": delta_rx, "tx_delta_bytes": delta_tx}
    return jsonify(device_id=request.device_id, status="accepted", checked_in_at=now,
                   usage=usage, policy=policy, report_received=report is not None)


@app.get("/api/monitoring/heartbeats")
@admin_required
def monitoring_heartbeats():
    """Return server-derived liveness states from authenticated device check-ins."""
    now = utcnow()
    timeout = app.config["HEARTBEAT_TIMEOUT_SECONDS"]
    stale_after = timeout * 3
    with db() as conn:
        rows = conn.execute(
            "SELECT device_id,label,status,last_seen FROM devices ORDER BY created_at DESC"
        ).fetchall()
    devices = []
    for row in rows:
        last_seen = datetime.fromisoformat(row["last_seen"]) if row["last_seen"] else None
        age = max(0, int((now - last_seen).total_seconds())) if last_seen else None
        if row["status"] != "active":
            state = "disabled"
        elif age is None:
            state = "never_seen"
        elif age <= timeout:
            state = "online"
        elif age <= stale_after:
            state = "stale"
        else:
            state = "offline"
        devices.append({
            "device_id": row["device_id"],
            "label": row["label"],
            "enrollment_status": row["status"],
            "heartbeat_state": state,
            "last_seen": row["last_seen"],
            "seconds_since_checkin": age,
        })
    return jsonify(
        generated_at=now.isoformat(),
        heartbeat_timeout_seconds=timeout,
        stale_after_seconds=stale_after,
        source="server-observed authenticated check-in timestamps",
        devices=devices,
    )


@app.get("/api/devices/<device_id>/report")
@admin_required
def device_report(device_id: str):
    with db() as conn:
        row = conn.execute("SELECT report_json,received_at FROM device_reports WHERE device_id=?",
                           (device_id,)).fetchone()
    if not row:
        return jsonify(error="device report not found"), 404
    return jsonify(device_id=device_id, report=json.loads(row["report_json"]),
                   received_at=row["received_at"],
                   provenance="device-reported; not independently verified")


@app.get("/api/policies")
@admin_required
def list_policies():
    with db() as conn:
        rows = conn.execute("SELECT * FROM policies ORDER BY name").fetchall()
    return jsonify(policies=[dict(row) for row in rows])


@app.post("/api/policies")
@admin_required
def create_policy():
    body = request.get_json(silent=True) or {}
    name = str(body.get("name", "")).strip()
    try:
        down = float(body.get("download_mbps"))
        up = float(body.get("upload_mbps"))
    except (TypeError, ValueError):
        return jsonify(error="download_mbps and upload_mbps must be numbers"), 400
    if not name or len(name) > 80 or not (0 < down <= 10000 and 0 < up <= 10000):
        return jsonify(error="name required; bandwidth values must be between 0 and 10000 Mbps"), 400
    try:
        with db() as conn:
            cur = conn.execute(
                "INSERT INTO policies(name,download_mbps,upload_mbps,enabled,created_at) VALUES(?,?,?,?,?)",
                (name, down, up, 1, utcnow().isoformat())
            )
            policy_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify(error="policy name already exists"), 409
    audit("bandwidth_policy_created", name)
    return jsonify(policy_id=policy_id, name=name, download_mbps=down, upload_mbps=up,
                   note="Stored only; not applied to router."), 201


@app.post("/api/devices/<device_id>/policy")
@admin_required
def assign_device_policy(device_id: str):
    body = request.get_json(silent=True) or {}
    policy_id = body.get("policy_id")
    if policy_id is not None and (isinstance(policy_id, bool) or not isinstance(policy_id, int)):
        return jsonify(error="policy_id must be an integer or null"), 400
    with db() as conn:
        device = conn.execute("SELECT device_id FROM devices WHERE device_id=?", (device_id,)).fetchone()
        if not device:
            return jsonify(error="device not found"), 404
        if policy_id is not None and not conn.execute(
            "SELECT 1 FROM policies WHERE policy_id=? AND enabled=1", (policy_id,)
        ).fetchone():
            return jsonify(error="enabled policy not found"), 404
        conn.execute("UPDATE devices SET policy_id=? WHERE device_id=?", (policy_id, device_id))
    audit("device_policy_assigned" if policy_id is not None else "device_policy_removed", device_id)
    return jsonify(device_id=device_id, policy_id=policy_id,
                   note="Assignment is recorded only; no live router enforcement.")


@app.get("/api/usage")
@admin_required
def usage_summary():
    with db() as conn:
        rows = conn.execute("""SELECT d.device_id,d.label,d.rx_bytes,d.tx_bytes,
            p.name AS policy_name FROM devices d LEFT JOIN policies p ON p.policy_id=d.policy_id
            ORDER BY d.label""").fetchall()
        samples = conn.execute("""SELECT device_id,rx_delta_bytes,tx_delta_bytes,recorded_at
            FROM usage_samples ORDER BY id DESC LIMIT 100""").fetchall()
    return jsonify(devices=[dict(row) for row in rows], recent_samples=[dict(row) for row in samples],
                   units="bytes", source="device-reported counters; not router-verified")


@app.get("/api/policies/preview")
@admin_required
def policy_preview():
    with db() as conn:
        rows = conn.execute("SELECT name,download_mbps,upload_mbps,enabled FROM policies ORDER BY name").fetchall()
    preview = []
    for row in rows:
        # Deliberately illustrative. No shell command is executed and no router is modified.
        preview.append({
            "name": row["name"], "enabled": bool(row["enabled"]),
            "download_mbps": row["download_mbps"], "upload_mbps": row["upload_mbps"],
            "implementation": "OpenWrt SQM/CAKE policy mapping required",
            "status": "preview-only"
        })
    return jsonify(policies=preview, applied=False)


def openwrt_adapter_contract() -> dict:
    """Describe implemented adapter capabilities, not inferred router features."""
    return {
        "adapter": "openwrt-ssh-readonly",
        "adapter_version": "1.0.0",
        "vendor": "OpenWrt",
        "model": "not-detected",
        "firmware": "not-detected",
        "access_mode": "read-only",
        "capabilities": ["network.interface.status"],
        "unsupported_capabilities": [
            "device_identity_from_gateway", "per_client_usage",
            "bandwidth_enforcement", "wifi_client_control",
            "firewall_configuration", "configuration_write"
        ],
        "telemetry_provenance": "gateway-observed-interface-status",
        "configuration_changes_enabled": False
    }


def openwrt_status() -> dict:
    contract = openwrt_adapter_contract()
    host = os.environ.get("OPENWRT_HOST", "").strip()
    user = os.environ.get("OPENWRT_USER", "root").strip()
    key_path = os.environ.get("OPENWRT_SSH_KEY", "").strip()
    if not host or not key_path:
        return {**contract, "configured": False, "reachable": False,
                "message": "Set OPENWRT_HOST and OPENWRT_SSH_KEY on the backend host."}
    # Validate SSH destination fields before constructing argv; never accept API-supplied commands.
    import re
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", host) or ".." in host:
        return {**contract, "configured": True, "reachable": False,
                "error": "OPENWRT_HOST must be a hostname or IPv4-style address without options."}
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", user):
        return {**contract, "configured": True, "reachable": False,
                "error": "OPENWRT_USER contains unsupported characters."}
    key = Path(key_path).expanduser()
    if not key.is_file():
        return {**contract, "configured": True, "reachable": False,
                "error": "SSH key file not found on backend host."}
    command = ["ssh", "-i", str(key), "-o", "BatchMode=yes",
               "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=5",
               "-o", "ServerAliveInterval=3", "-o", "ServerAliveCountMax=1",
               f"{user}@{host}", "ubus call network.interface dump"]
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                timeout=8, check=False)
        if result.returncode != 0:
            # Do not return raw SSH stderr: it may disclose host or environment details.
            return {**contract, "configured": True, "reachable": False,
                    "error": "SSH command failed; verify routing, credentials and trusted host key."}
        if len(result.stdout) > 65536:
            return {**contract, "configured": True, "reachable": False,
                    "error": "Router response exceeded the 64 KiB safety limit."}
        payload = json.loads(result.stdout)
        if not isinstance(payload, dict) or not isinstance(payload.get("interface", []), list):
            return {**contract, "configured": True, "reachable": False,
                    "error": "Router returned an unexpected interface-status format."}
        return {**contract, "configured": True, "reachable": True,
                "interfaces": payload.get("interface", [])}
    except subprocess.TimeoutExpired:
        return {**contract, "configured": True, "reachable": False,
                "error": "Router status request timed out after 8 seconds."}
    except (OSError, json.JSONDecodeError):
        return {**contract, "configured": True, "reachable": False,
                "error": "Unable to execute SSH or parse the router response."}


@app.get("/api/router/capabilities")
@admin_required
def router_capabilities():
    return jsonify(adapter=openwrt_adapter_contract(),
                   status="adapter-contract-only; hardware not verified")


@app.get("/api/router/status")
@admin_required
def router_status():
    return jsonify(router=openwrt_status())


@app.get("/api/audit")
@admin_required
def audit_events():
    with db() as conn:
        rows = conn.execute("SELECT event,subject,created_at FROM audit_log ORDER BY id DESC LIMIT 100").fetchall()
    return jsonify(events=[dict(row) for row in rows])


if __name__ == "__main__":
    init_db()
    if not app.config["ADMIN_PASSWORD_HASH"]:
        raise SystemExit("Set INFINITYNET_ADMIN_PASSWORD_HASH before starting the service.")
    app.run(host=os.environ.get("INFINITYNET_BIND", "127.0.0.1"),
            port=int(os.environ.get("INFINITYNET_PORT", "8080")), debug=False)
