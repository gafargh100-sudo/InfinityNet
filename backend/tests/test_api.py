import os
import tempfile
import unittest
from datetime import timedelta

from werkzeug.security import generate_password_hash

from backend.app import app, db, init_db, utcnow


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app.config.update(
            TESTING=True,
            DATABASE=os.path.join(self.tmp.name, "test.sqlite3"),
            ADMIN_USERNAME="test-admin",
            ADMIN_PASSWORD_HASH=generate_password_hash("test-password-strong"),
            DEVICE_CHECKINS_PER_MINUTE=60,
            HEARTBEAT_TIMEOUT_SECONDS=60,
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

    def test_heartbeat_states_are_derived_from_server_checkins(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "heartbeat-phone", "label": "Heartbeat phone"})
        self.assertEqual(enrolled.status_code, 201)
        headers = self.admin_headers()
        listing = self.client.get("/api/monitoring/heartbeats", headers=headers).get_json()
        self.assertEqual(listing["devices"][0]["heartbeat_state"], "never_seen")
        token = enrolled.get_json()["device_token"]
        self.client.post("/api/device/checkin",
                         headers={"Authorization": "Bearer " + token})
        online = self.client.get("/api/monitoring/heartbeats", headers=headers).get_json()
        self.assertEqual(online["devices"][0]["heartbeat_state"], "online")
        with db() as conn:
            old = (utcnow() - timedelta(seconds=120)).isoformat()
            conn.execute("UPDATE devices SET last_seen=? WHERE device_id=?",
                         (old, "heartbeat-phone"))
        stale = self.client.get("/api/monitoring/heartbeats", headers=headers).get_json()
        self.assertEqual(stale["devices"][0]["heartbeat_state"], "stale")
        with db() as conn:
            old = (utcnow() - timedelta(seconds=240)).isoformat()
            conn.execute("UPDATE devices SET last_seen=? WHERE device_id=?",
                         (old, "heartbeat-phone"))
        offline = self.client.get("/api/monitoring/heartbeats", headers=headers).get_json()
        self.assertEqual(offline["devices"][0]["heartbeat_state"], "offline")

    def test_heartbeat_endpoint_is_admin_only_and_disabled_is_distinct(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "disabled-heartbeat", "label": "Disabled"})
        self.assertEqual(self.client.get("/api/monitoring/heartbeats").status_code, 401)
        self.client.post("/api/devices/disabled-heartbeat/disable",
                         headers=self.admin_headers())
        listing = self.client.get("/api/monitoring/heartbeats",
                                  headers=self.admin_headers()).get_json()
        self.assertEqual(listing["devices"][0]["heartbeat_state"], "disabled")
        token = enrolled.get_json()["device_token"]
        denied = self.client.post("/api/device/checkin",
                                  headers={"Authorization": "Bearer " + token})
        self.assertEqual(denied.status_code, 401)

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

    def test_agent_report_is_stored_and_admin_only(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "agent-phone", "label": "First Android"})
        token = enrolled.get_json()["device_token"]
        report = {
            "agent_version": "0.1.0", "platform": "Linux", "os_release": "Android",
            "python_version": "3.12.0",
            "interfaces": [{"name": "wlan0", "up": True}],
            "default_route": True,
        }
        checkin = self.client.post("/api/device/checkin",
                                   headers={"Authorization": "Bearer " + token},
                                   json={"agent": report})
        self.assertEqual(checkin.status_code, 200)
        self.assertTrue(checkin.get_json()["report_received"])
        self.assertEqual(self.client.get("/api/devices/agent-phone/report").status_code, 401)
        visible = self.client.get("/api/devices/agent-phone/report",
                                  headers=self.admin_headers())
        self.assertEqual(visible.status_code, 200)
        self.assertEqual(visible.get_json()["report"], report)
        self.assertIn("not independently verified", visible.get_json()["provenance"])

    def test_agent_report_rejects_unknown_fields(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "bad-agent", "label": "Bad report"})
        token = enrolled.get_json()["device_token"]
        response = self.client.post("/api/device/checkin",
                                    headers={"Authorization": "Bearer " + token},
                                    json={"agent": {"unexpected": "data"}})
        self.assertEqual(response.status_code, 400)

    def test_device_checkin_rate_limit(self):
        app.config["DEVICE_CHECKINS_PER_MINUTE"] = 2
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "rate-phone", "label": "Rate phone"})
        headers = {"Authorization": "Bearer " + enrolled.get_json()["device_token"]}
        self.assertEqual(self.client.post("/api/device/checkin", headers=headers).status_code, 200)
        self.assertEqual(self.client.post("/api/device/checkin", headers=headers).status_code, 200)
        limited = self.client.post("/api/device/checkin", headers=headers)
        self.assertEqual(limited.status_code, 429)
        self.assertIn("rate limit", limited.get_json()["error"])

    def test_device_checkin_requires_json_object(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "shape-phone", "label": "Shape phone"})
        headers = {"Authorization": "Bearer " + enrolled.get_json()["device_token"]}
        response = self.client.post("/api/device/checkin", headers=headers, json=["not", "an", "object"])
        self.assertEqual(response.status_code, 400)
        self.assertIn("JSON object", response.get_json()["error"])

    def test_device_token_rotation_revokes_previous_token(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "rotate-phone", "label": "Rotate phone"})
        old_token = enrolled.get_json()["device_token"]
        rotated = self.client.post("/api/devices/rotate-phone/rotate-token",
                                   headers=self.admin_headers())
        self.assertEqual(rotated.status_code, 200)
        new_token = rotated.get_json()["device_token"]
        self.assertNotEqual(old_token, new_token)
        old_checkin = self.client.post("/api/device/checkin",
                                       headers={"Authorization": "Bearer " + old_token})
        self.assertEqual(old_checkin.status_code, 401)
        new_checkin = self.client.post("/api/device/checkin",
                                       headers={"Authorization": "Bearer " + new_token})
        self.assertEqual(new_checkin.status_code, 200)
        events = self.client.get("/api/audit", headers=self.admin_headers()).get_json()["events"]
        self.assertTrue(any(e["event"] == "device_token_rotated" for e in events))

    def test_disabled_device_token_cannot_be_rotated(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "disabled-rotate", "label": "Disabled"})
        self.client.post("/api/devices/disabled-rotate/disable", headers=self.admin_headers())
        response = self.client.post("/api/devices/disabled-rotate/rotate-token",
                                    headers=self.admin_headers())
        self.assertEqual(response.status_code, 409)

    def test_device_usage_counters_record_deltas(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "usage-phone", "label": "Usage phone"})
        device_token = enrolled.get_json()["device_token"]
        headers = {"Authorization": "Bearer " + device_token}
        first = self.client.post("/api/device/checkin", headers=headers,
                                 json={"rx_bytes": 1000, "tx_bytes": 200})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json()["usage"]["rx_delta_bytes"], 1000)
        second = self.client.post("/api/device/checkin", headers=headers,
                                  json={"rx_bytes": 1450, "tx_bytes": 275})
        self.assertEqual(second.get_json()["usage"]["rx_delta_bytes"], 450)
        self.assertEqual(second.get_json()["usage"]["tx_delta_bytes"], 75)
        usage = self.client.get("/api/usage", headers=self.admin_headers()).get_json()
        self.assertEqual(usage["devices"][0]["rx_bytes"], 1450)
        self.assertEqual(usage["source"], "device-reported counters; not router-verified")

    def test_device_usage_counter_reset_never_goes_negative(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "reset-phone", "label": "Reset phone"})
        headers = {"Authorization": "Bearer " + enrolled.get_json()["device_token"]}
        self.client.post("/api/device/checkin", headers=headers, json={"rx_bytes": 900})
        reset = self.client.post("/api/device/checkin", headers=headers, json={"rx_bytes": 20})
        self.assertEqual(reset.get_json()["usage"]["rx_delta_bytes"], 0)

    def test_assign_and_remove_device_policy(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "policy-phone", "label": "Policy phone"})
        created = self.client.post("/api/policies", headers=self.admin_headers(),
                                   json={"name": "family", "download_mbps": 20, "upload_mbps": 5})
        policy_id = created.get_json()["policy_id"]
        assigned = self.client.post("/api/devices/policy-phone/policy",
                                    headers=self.admin_headers(), json={"policy_id": policy_id})
        self.assertEqual(assigned.status_code, 200)
        device_token = enrolled.get_json()["device_token"]
        checkin = self.client.post("/api/device/checkin",
                                   headers={"Authorization": "Bearer " + device_token})
        self.assertEqual(checkin.get_json()["policy"]["policy_id"], policy_id)
        self.assertEqual(checkin.get_json()["policy"]["name"], "family")
        device = self.client.get("/api/devices", headers=self.admin_headers()).get_json()["devices"][0]
        self.assertEqual(device["policy_id"], policy_id)
        removed = self.client.post("/api/devices/policy-phone/policy",
                                   headers=self.admin_headers(), json={"policy_id": None})
        self.assertEqual(removed.status_code, 200)
        self.assertIsNone(self.client.get("/api/devices", headers=self.admin_headers())
                          .get_json()["devices"][0]["policy_id"])

    def test_usage_counter_rejects_invalid_values(self):
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "bad-counter", "label": "Bad counter"})
        headers = {"Authorization": "Bearer " + enrolled.get_json()["device_token"]}
        response = self.client.post("/api/device/checkin", headers=headers,
                                    json={"rx_bytes": -1})
        self.assertEqual(response.status_code, 400)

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


    def test_customer_create_list_and_device_assignment(self):
        created = self.client.post("/api/customers", headers=self.admin_headers(),
                                   json={"display_name": "Pilot household", "contact": "optional-ref"})
        self.assertEqual(created.status_code, 201)
        customer_id = created.get_json()["customer_id"]
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "customer-phone", "label": "Customer phone"})
        assigned = self.client.post("/api/devices/customer-phone/customer",
                                    headers=self.admin_headers(), json={"customer_id": customer_id})
        self.assertEqual(assigned.status_code, 200)
        listing = self.client.get("/api/customers", headers=self.admin_headers()).get_json()
        self.assertEqual(listing["customers"][0]["device_count"], 1)
        device = self.client.get("/api/devices", headers=self.admin_headers()).get_json()["devices"][0]
        self.assertEqual(device["customer_id"], customer_id)
        self.assertEqual(device["customer_name"], "Pilot household")
        self.assertEqual(device["customer_service_status"], "active")

    def test_suspended_customer_blocks_backend_checkin_only(self):
        customer = self.client.post("/api/customers", headers=self.admin_headers(),
                                    json={"display_name": "Suspension test"}).get_json()
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "suspended-phone", "label": "Suspended phone"})
        token = enrolled.get_json()["device_token"]
        self.client.post("/api/devices/suspended-phone/customer",
                         headers=self.admin_headers(), json={"customer_id": customer["customer_id"]})
        suspended = self.client.patch("/api/customers/" + customer["customer_id"],
                                      headers=self.admin_headers(),
                                      json={"service_status": "suspended"})
        self.assertEqual(suspended.status_code, 200)
        denied = self.client.post("/api/device/checkin",
                                  headers={"Authorization": "Bearer " + token})
        self.assertEqual(denied.status_code, 403)
        self.assertIn("backend-check-in-only", denied.get_json()["enforcement"])
        self.assertIn("Wi-Fi access is not changed", denied.get_json()["enforcement"])

    def test_unassigned_device_still_checks_in_when_customer_suspended(self):
        customer = self.client.post("/api/customers", headers=self.admin_headers(),
                                    json={"display_name": "Other customer"}).get_json()
        self.client.patch("/api/customers/" + customer["customer_id"],
                          headers=self.admin_headers(), json={"service_status": "suspended"})
        enrolled = self.client.post("/api/devices", headers=self.admin_headers(),
                                    json={"device_id": "unassigned-phone", "label": "Unassigned"})
        response = self.client.post("/api/device/checkin",
                                    headers={"Authorization": "Bearer " + enrolled.get_json()["device_token"]})
        self.assertEqual(response.status_code, 200)

    def test_customer_status_validation_and_reactivation(self):
        customer = self.client.post("/api/customers", headers=self.admin_headers(),
                                    json={"display_name": "Lifecycle"}).get_json()
        invalid = self.client.patch("/api/customers/" + customer["customer_id"],
                                    headers=self.admin_headers(),
                                    json={"service_status": "disconnected"})
        self.assertEqual(invalid.status_code, 400)
        active = self.client.patch("/api/customers/" + customer["customer_id"],
                                   headers=self.admin_headers(),
                                   json={"service_status": "active"})
        self.assertEqual(active.status_code, 200)
        missing = self.client.post("/api/devices/missing-device/customer",
                                   headers=self.admin_headers(), json={"customer_id": None})
        self.assertEqual(missing.status_code, 404)

    def test_customer_update_rejects_unknown_fields(self):
        customer = self.client.post("/api/customers", headers=self.admin_headers(),
                                    json={"display_name": "Validation"}).get_json()
        response = self.client.patch("/api/customers/" + customer["customer_id"],
                                     headers=self.admin_headers(),
                                     json={"router_command": "disconnect"})
        self.assertEqual(response.status_code, 400)



    def test_router_capabilities_are_read_only_and_fail_closed(self):
        response = self.client.get("/api/router/capabilities", headers=self.admin_headers())
        self.assertEqual(response.status_code, 200)
        adapter = response.get_json()["adapter"]
        self.assertEqual(adapter["access_mode"], "read-only")
        self.assertFalse(adapter["configuration_changes_enabled"])
        self.assertIn("network.interface.status", adapter["capabilities"])
        self.assertIn("bandwidth_enforcement", adapter["unsupported_capabilities"])
        self.assertEqual(response.get_json()["status"],
                         "adapter-contract-only; hardware not verified")

    def test_router_status_without_configuration_does_not_connect(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {"OPENWRT_HOST": "", "OPENWRT_SSH_KEY": ""}):
            response = self.client.get("/api/router/status", headers=self.admin_headers())
        router = response.get_json()["router"]
        self.assertFalse(router["configured"])
        self.assertFalse(router["reachable"])
        self.assertEqual(router["access_mode"], "read-only")

    def test_router_rejects_unsafe_host_before_ssh(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {
            "OPENWRT_HOST": "-oProxyCommand=bad", "OPENWRT_SSH_KEY": "/tmp/not-used"
        }), patch("backend.app.subprocess.run") as run:
            response = self.client.get("/api/router/status", headers=self.admin_headers())
        self.assertFalse(response.get_json()["router"]["reachable"])
        run.assert_not_called()

    def test_router_status_uses_fixed_read_only_command_and_bounds_output(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        key_path = os.path.join(self.tmp.name, "router_key")
        with open(key_path, "w", encoding="utf-8") as key_file:
            key_file.write("test-only-placeholder")
        payload = '{"interface":[{"interface":"wan","up":true}]}'
        with patch.dict(os.environ, {
            "OPENWRT_HOST": "router.example", "OPENWRT_USER": "netops",
            "OPENWRT_SSH_KEY": key_path
        }), patch("backend.app.subprocess.run",
                 return_value=SimpleNamespace(returncode=0, stdout=payload, stderr="")) as run:
            response = self.client.get("/api/router/status", headers=self.admin_headers())
        self.assertTrue(response.get_json()["router"]["reachable"])
        self.assertEqual(response.get_json()["router"]["interfaces"][0]["interface"], "wan")
        args, kwargs = run.call_args
        command = args[0]
        self.assertEqual(command[-1], "ubus call network.interface dump")
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertEqual(kwargs["timeout"], 8)
        self.assertNotIn("uci", " ".join(command))

if __name__ == "__main__":
    unittest.main()
