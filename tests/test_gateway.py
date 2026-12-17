"""Security and lifecycle tests for physical gateway enrollment and heartbeats."""
from __future__ import annotations

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from backend.app import app, db, init_db, token_digest, utcnow
from backend.gateway import register_gateway
import backend.gateway as gateway_module


class GatewayLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_database = app.config["DATABASE"]
        app.config["DATABASE"] = str(Path(self.tempdir.name) / "test.sqlite3")
        init_db()
        register_gateway(app)
        self.client = app.test_client()
        self.admin_token = "test-admin-token"
        with db() as conn:
            conn.execute(
                "INSERT INTO admin_tokens(token_hash,username,expires_at) VALUES(?,?,?)",
                (token_digest(self.admin_token), "test-admin",
                 (utcnow() + timedelta(hours=1)).isoformat()),
            )
        self.admin_headers = {"Authorization": f"Bearer {self.admin_token}"}

    def tearDown(self):
        app.config["DATABASE"] = self.old_database
        self.tempdir.cleanup()

    def create_enrollment(self):
        response = self.client.post(
            "/api/gateways", json={"label": "OpenWrt lab gateway"},
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()

    def activate(self, enrollment):
        response = self.client.post("/api/gateways/enroll", json={
            "gateway_id": enrollment["gateway_id"],
            "enrollment_token": enrollment["enrollment_token"],
            "platform": "OpenWrt",
            "firmware": "lab-build",
        })
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()

    def test_enrollment_requires_admin_and_token_is_stored_as_digest(self):
        denied = self.client.post("/api/gateways", json={"label": "router"})
        self.assertEqual(denied.status_code, 401)
        enrollment = self.create_enrollment()
        with db() as conn:
            row = conn.execute(
                "SELECT enrollment_token_hash,status FROM gateways WHERE gateway_id=?",
                (enrollment["gateway_id"],),
            ).fetchone()
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["enrollment_token_hash"], token_digest(enrollment["enrollment_token"]))
        self.assertNotEqual(row["enrollment_token_hash"], enrollment["enrollment_token"])

    def test_enrollment_is_one_time_and_permanent_token_is_hashed(self):
        enrollment = self.create_enrollment()
        activated = self.activate(enrollment)
        with db() as conn:
            row = conn.execute(
                "SELECT status,enrollment_token_hash,token_hash FROM gateways WHERE gateway_id=?",
                (enrollment["gateway_id"],),
            ).fetchone()
        self.assertEqual(row["status"], "active")
        self.assertIsNone(row["enrollment_token_hash"])
        self.assertEqual(row["token_hash"], token_digest(activated["gateway_token"]))
        self.assertNotEqual(row["token_hash"], activated["gateway_token"])
        replay = self.client.post("/api/gateways/enroll", json={
            "gateway_id": enrollment["gateway_id"],
            "enrollment_token": enrollment["enrollment_token"],
        })
        self.assertEqual(replay.status_code, 401)

    def test_heartbeat_requires_valid_credential_and_updates_admin_status(self):
        enrollment = self.create_enrollment()
        activated = self.activate(enrollment)
        bad = self.client.post("/api/gateway/heartbeat", json={},
                               headers={"Authorization": "Bearer invalid"})
        self.assertEqual(bad.status_code, 401)
        accepted = self.client.post(
            "/api/gateway/heartbeat",
            json={"platform": "OpenWrt", "uptime_seconds": 1234,
                  "interfaces": ["wan", "lan"]},
            headers={"Authorization": f"Bearer {activated['gateway_token']}"},
        )
        self.assertEqual(accepted.status_code, 200, accepted.get_json())
        overview = self.client.get("/api/gateways", headers=self.admin_headers)
        gateway = overview.get_json()["gateways"][0]
        self.assertEqual(gateway["heartbeat_status"], "online")
        self.assertEqual(gateway["report"]["uptime_seconds"], 1234)

    def test_heartbeat_rejects_unsupported_or_invalid_fields(self):
        enrollment = self.create_enrollment()
        activated = self.activate(enrollment)
        headers = {"Authorization": f"Bearer {activated['gateway_token']}"}
        response = self.client.post(
            "/api/gateway/heartbeat",
            json={"uptime_seconds": True, "shell_command": "id"},
            headers=headers,
        )
        self.assertEqual(response.status_code, 400)

    def test_expired_enrollment_cannot_be_activated(self):
        enrollment = self.create_enrollment()
        with db() as conn:
            conn.execute(
                "UPDATE gateways SET enrollment_expires_at=? WHERE gateway_id=?",
                ((utcnow() - timedelta(seconds=1)).isoformat(), enrollment["gateway_id"]),
            )
        response = self.client.post("/api/gateways/enroll", json={
            "gateway_id": enrollment["gateway_id"],
            "enrollment_token": enrollment["enrollment_token"],
        })
        self.assertEqual(response.status_code, 401)

    def test_revocation_immediately_rejects_heartbeat(self):
        enrollment = self.create_enrollment()
        activated = self.activate(enrollment)
        revoked = self.client.post(
            f"/api/gateways/{enrollment['gateway_id']}/revoke",
            headers=self.admin_headers,
        )
        self.assertEqual(revoked.status_code, 200)
        heartbeat = self.client.post(
            "/api/gateway/heartbeat", json={},
            headers={"Authorization": f"Bearer {activated['gateway_token']}"},
        )
        self.assertEqual(heartbeat.status_code, 401)

    def test_heartbeat_rate_limit_is_enforced(self):
        enrollment = self.create_enrollment()
        activated = self.activate(enrollment)
        headers = {"Authorization": f"Bearer {activated['gateway_token']}"}
        old_limit = gateway_module.CHECKINS_PER_MINUTE
        gateway_module.CHECKINS_PER_MINUTE = 1
        try:
            first = self.client.post("/api/gateway/heartbeat", json={}, headers=headers)
            second = self.client.post("/api/gateway/heartbeat", json={}, headers=headers)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 429)
        finally:
            gateway_module.CHECKINS_PER_MINUTE = old_limit


if __name__ == "__main__":
    unittest.main()
