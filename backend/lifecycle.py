"""Device lifecycle endpoints and valid-check-in heartbeat tracking."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, jsonify, request

from .app import admin_required, audit, db, utcnow

lifecycle = Blueprint("lifecycle", __name__)
HEARTBEAT_TIMEOUT_SECONDS = max(
    30, min(86400, int(os.environ.get("INFINITYNET_HEARTBEAT_TIMEOUT_SECONDS", "180")))
)


def ensure_lifecycle_schema() -> None:
    """Create the additive heartbeat table; safe to call on every startup."""
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS device_heartbeats (
                device_id TEXT PRIMARY KEY,
                checked_in_at TEXT NOT NULL,
                source_ip TEXT,
                FOREIGN KEY(device_id) REFERENCES devices(device_id)
            )
        """)


def heartbeat_state(status: str, checked_in_at: str | None, now: datetime) -> tuple[str, int | None]:
    if status != "active":
        return ("revoked" if status == "revoked" else "disabled", None)
    if not checked_in_at:
        return "offline", None
    try:
        seen = datetime.fromisoformat(checked_in_at)
        if seen.tzinfo is None:
            seen = seen.replace(tzinfo=timezone.utc)
        age = max(0, int((now - seen).total_seconds()))
    except (TypeError, ValueError):
        return "unknown", None
    if age <= HEARTBEAT_TIMEOUT_SECONDS:
        return "online", age
    if age <= HEARTBEAT_TIMEOUT_SECONDS * 3:
        return "stale", age
    return "offline", age


@lifecycle.after_app_request
def record_successful_checkin(response):
    """Only successful, authenticated check-ins refresh the operational heartbeat."""
    if (request.method == "POST" and request.path == "/api/device/checkin"
            and 200 <= response.status_code < 300
            and getattr(request, "device_id", None)):
        with db() as conn:
            conn.execute("""
                INSERT INTO device_heartbeats(device_id, checked_in_at, source_ip)
                VALUES(?,?,?)
                ON CONFLICT(device_id) DO UPDATE SET
                    checked_in_at=excluded.checked_in_at,
                    source_ip=excluded.source_ip
            """, (request.device_id, utcnow().isoformat(), request.remote_addr))
    return response


@lifecycle.get("/api/devices/heartbeat")
@admin_required
def device_heartbeat_overview():
    now = utcnow()
    with db() as conn:
        rows = conn.execute("""
            SELECT d.device_id,d.label,d.status,d.created_at,
                   h.checked_in_at,h.source_ip
            FROM devices d LEFT JOIN device_heartbeats h ON h.device_id=d.device_id
            ORDER BY d.created_at DESC
        """).fetchall()
    devices = []
    counts = {"online": 0, "stale": 0, "offline": 0, "revoked": 0, "disabled": 0, "unknown": 0}
    for row in rows:
        state, age = heartbeat_state(row["status"], row["checked_in_at"], now)
        counts[state] = counts.get(state, 0) + 1
        devices.append({
            "device_id": row["device_id"], "label": row["label"],
            "credential_status": row["status"], "heartbeat_status": state,
            "last_valid_checkin": row["checked_in_at"],
            "seconds_since_checkin": age,
            "source_ip_observed_by_server": row["source_ip"],
        })
    return jsonify(
        generated_at=now.isoformat(),
        heartbeat_timeout_seconds=HEARTBEAT_TIMEOUT_SECONDS,
        counts=counts, devices=devices,
        provenance="online status is based on successful authenticated API check-ins; not proof of internet service or gateway enforcement",
    )


@lifecycle.post("/api/devices/<device_id>/revoke")
@admin_required
def revoke_device(device_id: str):
    with db() as conn:
        cur = conn.execute(
            "UPDATE devices SET status='revoked' WHERE device_id=? AND status!='revoked'",
            (device_id,),
        )
    if not cur.rowcount:
        with db() as conn:
            exists = conn.execute("SELECT 1 FROM devices WHERE device_id=?", (device_id,)).fetchone()
        if not exists:
            return jsonify(error="device not found"), 404
        return jsonify(device_id=device_id, status="revoked", already_revoked=True)
    audit("device_revoked", device_id)
    return jsonify(device_id=device_id, status="revoked",
                   note="Device credential is rejected immediately; this does not disconnect Wi-Fi or change gateway access.")


def register_lifecycle(app) -> None:
    if "lifecycle" not in app.blueprints:
        app.register_blueprint(lifecycle)
    ensure_lifecycle_schema()
