import os
import tempfile
import unittest

from werkzeug.security import generate_password_hash

from backend.app import app, init_db


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app.config.update(
            TESTING=True,
            DATABASE=os.path.join(self.tmp.name, "test.sqlite3"),
            ADMIN_USERNAME="test-admin",
            ADMIN_PASSWORD_HASH=generate_password_hash("test-password-strong"),
        )
        init_db()
        self.client = app.test_client()
        response = self.client.post("/api/login", json={
            "username": "test-admin", "password": "test-password-strong"
        })
        self.assertEqual(response.status_code, 200)
        self.admin = response.get_json()["token"]

    def tearDown(self):
        self.tmp.cleanup()

    def admin_headers(self):
        return {"Authorization": "Bearer " + self.admin}

    def test_admin_routes_require_auth(self):
        self.assertEqual(self.client.get("/api/devices").status_code, 401)

    def test_device_enrollment_and_checkin(self):
        response = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "phone-001", "label": "Test phone"})
        self.assertEqual(response.status_code, 201)
        device_token = response.get_json()["device_token"]
        checkin = self.client.post("/api/device/checkin",
                                   headers={"Authorization": "Bearer " + device_token})
        self.assertEqual(checkin.status_code, 200)
        self.assertEqual(checkin.get_json()["device_id"], "phone-001")

    def test_bandwidth_policy_is_preview_only(self):
        response = self.client.post("/api/policies", headers=self.admin_headers(),
                                    json={"name": "standard", "download_mbps": 10, "upload_mbps": 2})
        self.assertEqual(response.status_code, 201)
        preview = self.client.get("/api/policies/preview", headers=self.admin_headers())
        self.assertFalse(preview.get_json()["applied"])
        self.assertEqual(preview.get_json()["policies"][0]["status"], "preview-only")

    def test_invalid_bandwidth_rejected(self):
        response = self.client.post("/api/policies", headers=self.admin_headers(),
                                    json={"name": "bad", "download_mbps": -1, "upload_mbps": 2})
        self.assertEqual(response.status_code, 400)

    def test_logout_revokes_admin_token(self):
        response = self.client.post("/api/logout", headers=self.admin_headers())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/devices", headers=self.admin_headers()).status_code, 401)

    def test_login_rate_limit(self):
        for _ in range(5):
            response = self.client.post("/api/login", json={
                "username": "test-admin", "password": "wrong-password"
            })
            self.assertEqual(response.status_code, 401)
        limited = self.client.post("/api/login", json={
            "username": "test-admin", "password": "wrong-password"
        })
        self.assertEqual(limited.status_code, 429)

    def test_security_headers_are_present(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")


if __name__ == "__main__":
    unittest.main()
