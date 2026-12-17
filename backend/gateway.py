"""Secure enrollment and heartbeat API for physical network gateways.

Enrollment credentials are one-time and expire. Permanent bearer credentials are
returned only at activation and stored as SHA-256 digests. Heartbeats are
gateway-reported telemetry, not proof of packet forwarding or policy enforcement.
"""
from __future__ import annotations

import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, jsonify, request

from .app import admin_required, audit, db, token_digest, utcnow

gateways = Blueprint("gateways", __name__)
ENROLLMENT_TTL_MINUTES = max(5, min(1440, int(os.environ.get("INFINITYNET_GATEWAY_ENROLLMENT_TTL_MINUTES", "30"))))
HEARTBEAT_TIMEOUT_SECONDS = max(30, min(86400, int(os.environ.get("INFINITYNET_GATEWAY_HEARTBEAT_TIMEOUT_SECONDS", "180"))))
CHECKINS_PER_MINUTE = max(1, int(os.environ.get("INFINITYNET_GATEWAY_CHECKINS_PER_MINUTE", "60")))


def ensure_gateway_schema() -> None:
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gateways (
                gateway_id TEXT PRIMARY KEY, label TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                enrollment_token_hash TEXT, enrollment_expires_at TEXT,
                token_hash TEXT, created_at TEXT NOT NULL, activated_at TEXT,
                last_seen TEXT, last_ip TEXT, report_json TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gateway_checkin_limits (
                gateway_id TEXT PRIMARY KEY, window_started_at TEXT NOT NULL,
                request_count INTEGER NOT NULL DEFAULT 0
            )
        """)


def gateway_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return jsonify(error="gateway credential required"), 401
        now_text = utcnow().isoformat()
        cutoff = (utcnow() - timedelta(minutes=1)).isoformat()
        with db() as conn:
            row = conn.execute(
                "SELECT gateway_id,status FROM gateways WHERE token_hash=?",
                (token_digest(token.strip()),)
            ).fetchone()
            if not row or row["status"] != "active":
                return jsonify(error="unknown, pending or revoked gateway credential"), 401
            gateway_id = row["gateway_id"]
            conn.execute("""
                INSERT INTO gateway_checkin_limits(gateway_id,window_started_at,request_count)
                VALUES(?,?,1)
                ON CONFLICT(gateway_id) DO UPDATE SET
                    request_count=CASE WHEN gateway_checkin_limits.window_started_at <= ? THEN 1
                        ELSE gateway_checkin_limits.request_count + 1 END,
                    window_started_at=CASE WHEN gateway_checkin_limits.window_started_at <= ?
                        THEN excluded.window_started_at ELSE gateway_checkin_limits.window_started_at END
            """, (gateway_id, now_text, cutoff, cutoff))
            count = conn.execute("SELECT request_count FROM gateway_checkin_limits WHERE gateway_id=?",
                                 (gateway_id,)).fetchone()["request_count"]
            if count > CHECKINS_PER_MINUTE:
                return jsonify(error="gateway heartbeat rate limit exceeded"), 429
        request.gateway_id = gateway_id
        return fn(*args, **kwargs)
    return wrapped


@gateways.post("/api/gateways")
@admin_required
def create_gateway_enrollment():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) != {"label"}:
        return jsonify(error="request body must contain only label"), 400
    label = body.get("label")
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > 100:
        return jsonify(error="label must be 1-100 characters"), 400
    gateway_id = "gw_" + secrets.token_hex(12)
    enrollment_token = secrets.token_urlsafe(32)
    now = utcnow()
    expires = now + timedelta(minutes=ENROLLMENT_TTL_MINUTES)
    with db() as conn:
        conn.execute("""
            INSERT INTO gateways(gateway_id,label,status,enrollment_token_hash,
                                 enrollment_expires_at,created_at)
            VALUES(?,?,'pending',?,?,?)
        """, (gateway_id, label.strip(), token_digest(enrollment_token),
              expires.isoformat(), now.isoformat()))
    audit("gateway_enrollment_created", gateway_id)
    return jsonify(gateway_id=gateway_id, enrollment_token=enrollment_token,
                   enrollment_expires_at=expires.isoformat(),
                   warning="Enrollment token is shown once; it cannot be retrieved later."), 201


@gateways.post("/api/gateways/enroll")
def activate_gateway():
    body = request.get_json(silent=True)
    allowed = {"gateway_id", "enrollment_token", "agent_version", "platform", "firmware"}
    if (not isinstance(body, dict) or not {"gateway_id", "enrollment_token"} <= set(body)
            or set(body) - allowed):
        return jsonify(error="gateway_id and enrollment_token are required; unsupported fields rejected"), 400
    gateway_id, enrollment_token = body["gateway_id"], body["enrollment_token"]
    if (not isinstance(gateway_id, str) or not 1 <= len(gateway_id) <= 64
            or not isinstance(enrollment_token, str) or not 32 <= len(enrollment_token) <= 256):
        return jsonify(error="invalid enrollment credentials"), 400
    now = utcnow()
    gateway_token = secrets.token_urlsafe(48)
    with db() as conn:
        row = conn.execute(
            "SELECT status,enrollment_expires_at FROM gateways WHERE gateway_id=? AND enrollment_token_hash=?",
            (gateway_id, token_digest(enrollment_token))
        ).fetchone()
        if not row or row["status"] != "pending":
            return jsonify(error="invalid or already-used enrollment credential"), 401
        try:
            expires = datetime.fromisoformat(row["enrollment_expires_at"])
        except (TypeError, ValueError):
            return jsonify(error="enrollment credential is invalid"), 401
        if expires <= now:
            return jsonify(error="enrollment credential expired"), 401
        metadata = {key: body[key] for key in ("agent_version", "platform", "firmware") if key in body}
        for value in metadata.values():
            if not isinstance(value, str) or not value.strip() or len(value) > 80:
                return jsonify(error="gateway metadata values must be non-empty strings of at most 80 characters"), 400
        cur = conn.execute("""
            UPDATE gateways SET status='active',token_hash=?,enrollment_token_hash=NULL,
                enrollment_expires_at=NULL,activated_at=?,last_seen=?,last_ip=?,report_json=?
            WHERE gateway_id=? AND status='pending' AND enrollment_token_hash=?
        """, (token_digest(gateway_token), now.isoformat(), now.isoformat(),
              request.remote_addr, json.dumps(metadata), gateway_id, token_digest(enrollment_token)))
        if cur.rowcount != 1:
            return jsonify(error="enrollment credential already consumed"), 409
    audit("gateway_enrolled", gateway_id)
    return jsonify(gateway_id=gateway_id, gateway_token=gateway_token, status="active",
                   warning="Gateway credential is returned once; only its hash is stored."), 201


@gateways.post("/api/gateway/heartbeat")
@gateway_required
def gateway_heartbeat():
    body = request.get_json(silent=True)
    allowed = {"agent_version", "platform", "firmware", "uptime_seconds", "interfaces"}
    if not isinstance(body, dict) or set(body) - allowed:
        return jsonify(error="heartbeat must be a JSON object with supported fields only"), 400
    report = {}
    for field in ("agent_version", "platform", "firmware"):
        value = body.get(field)
        if value is not None:
            if not isinstance(value, str) or not value.strip() or len(value) > 80:
                return jsonify(error=f"{field} must be a non-empty string of at most 80 characters"), 400
            report[field] = value.strip()
    uptime = body.get("uptime_seconds")
    if uptime is not None:
        if isinstance(uptime, bool) or not isinstance(uptime, int) or not 0 <= uptime <= 10**9:
            return jsonify(error="uptime_seconds must be a non-negative integer"), 400
        report["uptime_seconds"] = uptime
    interfaces = body.get("interfaces")
    if interfaces is not None:
        if (not isinstance(interfaces, list) or len(interfaces) > 16
                or any(not isinstance(item, str) or not item or len(item) > 32 for item in interfaces)):
            return jsonify(error="interfaces must be a list of at most 16 short names"), 400
        report["interfaces"] = interfaces
    now = utcnow().isoformat()
    with db() as conn:
        conn.execute("UPDATE gateways SET last_seen=?,last_ip=?,report_json=? "
                     "WHERE gateway_id=? AND status='active'",
                     (now, request.remote_addr, json.dumps(report, separators=(",", ":")),
                      request.gateway_id))
    return jsonify(gateway_id=request.gateway_id, status="accepted", checked_in_at=now,
                   report_received=bool(report),
                   provenance="gateway-reported telemetry; not independently verified")


@gateways.get("/api/gateways")
@admin_required
def list_gateways():
    now = utcnow()
    with db() as conn:
        rows = conn.execute("""
            SELECT gateway_id,label,status,created_at,activated_at,last_seen,last_ip,report_json
            FROM gateways ORDER BY created_at DESC
        """).fetchall()
    items = []
    counts = {"pending": 0, "online": 0, "stale": 0, "offline": 0, "revoked": 0}
    for row in rows:
        state = row["status"]
        if state == "active":
            state = "offline"
            if row["last_seen"]:
                try:
                    seen = datetime.fromisoformat(row["last_seen"])
                    if seen.tzinfo is None:
                        seen = seen.replace(tzinfo=timezone.utc)
                    age = max(0, int((now - seen).total_seconds()))
                    state = "online" if age <= HEARTBEAT_TIMEOUT_SECONDS else (
                        "stale" if age <= HEARTBEAT_TIMEOUT_SECONDS * 3 else "offline")
                except ValueError:
                    pass
        counts[state] = counts.get(state, 0) + 1
        items.append({
            "gateway_id": row["gateway_id"], "label": row["label"],
            "credential_status": row["status"], "heartbeat_status": state,
            "created_at": row["created_at"], "activated_at": row["activated_at"],
            "last_heartbeat": row["last_seen"],
            "source_ip_observed_by_server": row["last_ip"],
            "report": json.loads(row["report_json"]) if row["report_json"] else None
        })
    return jsonify(generated_at=now.isoformat(), heartbeat_timeout_seconds=HEARTBEAT_TIMEOUT_SECONDS,
                   counts=counts, gateways=items,
                   provenance="heartbeat state uses authenticated gateway reports; it does not prove packet forwarding or service availability")


@gateways.post("/api/gateways/<gateway_id>/revoke")
@admin_required
def revoke_gateway(gateway_id: str):
    with db() as conn:
        cur = conn.execute("""
            UPDATE gateways SET status='revoked',token_hash=NULL,
                enrollment_token_hash=NULL,enrollment_expires_at=NULL
            WHERE gateway_id=? AND status!='revoked'
        """, (gateway_id,))
    if not cur.rowcount:
        with db() as conn:
            exists = conn.execute("SELECT 1 FROM gateways WHERE gateway_id=?", (gateway_id,)).fetchone()
        if not exists:
            return jsonify(error="gateway not found"), 404
        return jsonify(gateway_id=gateway_id, status="revoked", already_revoked=True)
    audit("gateway_revoked", gateway_id)
    return jsonify(gateway_id=gateway_id, status="revoked",
                   note="Gateway API credential revoked; router configuration and client connectivity are unchanged.")


def register_gateway(app) -> None:
    if "gateways" not in app.blueprints:
        app.register_blueprint(gateways)
    ensure_gateway_schema()
