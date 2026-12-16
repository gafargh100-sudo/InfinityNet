import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from backend.app import app, init_db
from backend.lifecycle import HEARTBEAT_TIMEOUT_SECONDS, heartbeat_state, ensure_lifecycle_schema, lifecycle

# Register routes before the shared Flask app handles its first test request.
app.register_blueprint(lifecycle)

# Register before any test client sends the application's first request.
register_lifecycle(app)


class DeviceLifecycleTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app.config.update(
            TESTING=True, DATABASE=os.path.join(self.tmp.name, "lifecycle.sqlite3"),
            ADMIN_USERNAME="lifecycle-admin",
            ADMIN_PASSWORD_HASH=generate_password_hash("lifecycle-test-password"),
            DEVICE_CHECKINS_PER_MINUTE=60,
        )
        init_db()
        ensure_lifecycle_schema()
        self.client = app.test_client()
        login = self.client.post("/api/login", json={
            "username": "lifecycle-admin", "password": "lifecycle-test-password"
        })
        self.admin = {"Authorization": "Bearer " + login.get_json()["token"]}

    def tearDown(self):
        self.tmp.cleanup()

    def enroll(self, device_id):
        response = self.client.post("/api/devices", headers=self.admin,
                                    json={"device_id": device_id, "label": device_id})
        self.assertEqual(response.status_code, 201)
        return response.get_json()["device_token"]

    def test_heartbeat_only_records_successful_authenticated_checkin(self):
        token = self.enroll("heartbeat-phone")
        invalid = self.client.post("/api/device/checkin",
            headers={"Authorization": "Bearer " + token}, json={"unexpected": True})
        self.assertEqual(invalid.status_code, 400)
        before = self.client.get("/api/devices/heartbeat", headers=self.admin).get_json()
        self.assertEqual(before["devices"][0]["heartbeat_status"], "offline")
        good = self.client.post("/api/device/checkin",
            headers={"Authorization": "Bearer " + token}, json={})
        self.assertEqual(good.status_code, 200)
        after = self.client.get("/api/devices/heartbeat", headers=self.admin).get_json()
        self.assertEqual(after["devices"][0]["heartbeat_status"], "online")
        self.assertEqual(after["counts"]["online"], 1)

    def test_revocation_immediately_rejects_device_token(self):
        token = self.enroll("revoke-phone")
        revoked = self.client.post("/api/devices/revoke-phone/revoke", headers=self.admin)
        self.assertEqual(revoked.status_code, 200)
        rejected = self.client.post("/api/device/checkin",
            headers={"Authorization": "Bearer " + token}, json={})
        self.assertEqual(rejected.status_code, 401)
        heartbeat = self.client.get("/api/devices/heartbeat", headers=self.admin).get_json()
        self.assertEqual(heartbeat["devices"][0]["heartbeat_status"], "revoked")

    def test_heartbeat_endpoint_requires_admin(self):
        self.assertEqual(self.client.get("/api/devices/heartbeat").status_code, 401)

    def test_state_thresholds(self):
        now = datetime.now(timezone.utc)
        recent = (now - timedelta(seconds=HEARTBEAT_TIMEOUT_SECONDS)).isoformat()
        stale = (now - timedelta(seconds=HEARTBEAT_TIMEOUT_SECONDS * 2)).isoformat()
        old = (now - timedelta(seconds=HEARTBEAT_TIMEOUT_SECONDS * 4)).isoformat()
        self.assertEqual(heartbeat_state("active", recent, now)[0], "online")
        self.assertEqual(heartbeat_state("active", stale, now)[0], "stale")
        self.assertEqual(heartbeat_state("active", old, now)[0], "offline")
        self.assertEqual(heartbeat_state("revoked", recent, now)[0], "revoked")
        self.assertEqual(heartbeat_state("active", None, now)[0], "offline")


if __name__ == "__main__":
    unittest.main()
