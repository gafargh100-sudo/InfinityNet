"""Tests for secure gateway enrollment and heartbeat lifecycle."""
import os
import tempfile
import unittest

from werkzeug.security import generate_password_hash

from backend.app import app, init_db, db, token_digest
from backend.gateway import gateways, ensure_gateway_schema

# Register routes during test discovery, before Flask handles its first request.
app.register_blueprint(gateways)


class GatewayLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app.config.update(TESTING=True,
            DATABASE=os.path.join(self.tmp.name, "gateway-test.sqlite3"),
            ADMIN_USERNAME="gateway-admin",
            ADMIN_PASSWORD_HASH=generate_password_hash("gateway-test-password"))
        init_db()
        ensure_gateway_schema()
        self.client = app.test_client()
        login = self.client.post("/api/login", json={
            "username": "gateway-admin", "password": "gateway-test-password"})
        self.assertEqual(login.status_code, 200)
        self.admin = login.get_json()["token"]

    def tearDown(self):
        self.tmp.cleanup()

    def admin_headers(self):
        return {"Authorization": "Bearer " + self.admin}

    def create_enrollment(self):
        response = self.client.post("/api/gateways", headers=self.admin_headers(),
                                    json={"label": "Lab gateway"})
        self.assertEqual(response.status_code, 201)
        return response.get_json()

    def activate(self, enrollment):
        return self.client.post("/api/gateways/enroll", json={
            "gateway_id": enrollment["gateway_id"],
            "enrollment_token": enrollment["enrollment_token"],
            "agent_version": "0.1.0", "platform": "OpenWrt",
            "firmware": "test-build"})

    def test_admin_authentication_is_required(self):
        self.assertEqual(self.client.post("/api/gateways", json={"label": "x"}).status_code, 401)
        self.assertEqual(self.client.get("/api/gateways").status_code, 401)

    def test_one_time_enrollment_stores_only_hashes(self):
        enrollment = self.create_enrollment()
        response = self.activate(enrollment)
        self.assertEqual(response.status_code, 201)
        token = response.get_json()["gateway_token"]
        with db() as conn:
            row = conn.execute("SELECT * FROM gateways WHERE gateway_id=?",
                               (enrollment["gateway_id"],)).fetchone()
        self.assertEqual(row["token_hash"], token_digest(token))
        self.assertNotEqual(row["token_hash"], token)
        self.assertIsNone(row["enrollment_token_hash"])
        self.assertIsNone(row["enrollment_expires_at"])

    def test_enrollment_credential_cannot_be_reused(self):
        enrollment = self.create_enrollment()
        self.assertEqual(self.activate(enrollment).status_code, 201)
        self.assertEqual(self.activate(enrollment).status_code, 401)

    def test_pending_gateway_cannot_heartbeat(self):
        enrollment = self.create_enrollment()
        response = self.client.post("/api/gateway/heartbeat",
            headers={"Authorization": "Bearer " + enrollment["enrollment_token"]}, json={})
        self.assertEqual(response.status_code, 401)

    def test_authenticated_heartbeat_appears_online(self):
        enrollment = self.create_enrollment()
        token = self.activate(enrollment).get_json()["gateway_token"]
        response = self.client.post("/api/gateway/heartbeat",
            headers={"Authorization": "Bearer " + token},
            json={"agent_version": "0.1.0", "platform": "OpenWrt",
                  "firmware": "snapshot", "uptime_seconds": 120,
                  "interfaces": ["wan", "lan"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "accepted")
        overview = self.client.get("/api/gateways", headers=self.admin_headers()).get_json()
        self.assertEqual(overview["counts"]["online"], 1)
        self.assertEqual(overview["gateways"][0]["report"]["uptime_seconds"], 120)
        self.assertIn("does not prove packet forwarding", overview["provenance"])

    def test_unknown_and_invalid_telemetry_are_rejected(self):
        enrollment = self.create_enrollment()
        token = self.activate(enrollment).get_json()["gateway_token"]
        headers = {"Authorization": "Bearer " + token}
        self.assertEqual(self.client.post("/api/gateway/heartbeat", headers=headers,
            json={"wifi_password": "never-accept"}).status_code, 400)
        self.assertEqual(self.client.post("/api/gateway/heartbeat", headers=headers,
            json={"uptime_seconds": -1}).status_code, 400)

    def test_revocation_immediately_blocks_heartbeat(self):
        enrollment = self.create_enrollment()
        token = self.activate(enrollment).get_json()["gateway_token"]
        response = self.client.post("/api/gateways/" + enrollment["gateway_id"] + "/revoke",
                                    headers=self.admin_headers())
        self.assertEqual(response.status_code, 200)
        denied = self.client.post("/api/gateway/heartbeat",
            headers={"Authorization": "Bearer " + token}, json={})
        self.assertEqual(denied.status_code, 401)
        overview = self.client.get("/api/gateways", headers=self.admin_headers()).get_json()
        self.assertEqual(overview["counts"]["revoked"], 1)

    def test_enrollment_rejects_unknown_fields(self):
        response = self.client.post("/api/gateways/enroll",
            json={"gateway_id": "gw_x", "enrollment_token": "x", "command": "uci set"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
