"""Gateway agent tests: secure enrollment, credential storage and heartbeat client."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from infinitynet import gateway_agent as agent


class GatewayAgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"INFINITYNET_GATEWAY_HOME": self.temp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_remote_http_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            agent._server_url("http://router.example", "/gateway/heartbeat")

    def test_localhost_http_is_allowed_for_lab_only(self):
        self.assertEqual(agent._server_url("http://127.0.0.1:8080", "/gateways/enroll"),
                         "http://127.0.0.1:8080/api/gateways/enroll")

    def test_server_url_rejects_embedded_credentials_and_query(self):
        with self.assertRaises(ValueError):
            agent._server_url("https://user:pass@example.com", "/gateway/heartbeat")
        with self.assertRaises(ValueError):
            agent._server_url("https://example.com?token=secret", "/gateway/heartbeat")

    def test_credential_file_is_private_and_never_overwritten(self):
        path = agent.save_credentials("https://control.example", "gw_test", "secret-token")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(agent.load_credentials()["gateway_token"], "secret-token")
        with self.assertRaises(FileExistsError):
            agent.save_credentials("https://other.example", "gw_other", "other-token")

    def test_enrollment_exchanges_one_time_token_and_saves_permanent_token(self):
        response = {"gateway_id": "gw_test", "gateway_token": "permanent-secret", "status": "active"}
        with patch.object(agent, "_post_json", return_value=response) as post:
            result = agent.enroll("https://control.example", "gw_test", "e" * 48)
        payload = post.call_args.args[1]
        self.assertEqual(payload["enrollment_token"], "e" * 48)
        self.assertEqual(result["status"], "enrolled")
        self.assertEqual(agent.load_credentials()["gateway_token"], "permanent-secret")
        self.assertNotIn("gateway_token", result)

    def test_enrollment_rejects_invalid_server_response(self):
        with patch.object(agent, "_post_json", return_value={"status": "active", "gateway_id": "wrong"}):
            with self.assertRaises(agent.GatewayAgentError):
                agent.enroll("https://control.example", "gw_test", "e" * 48)

    def test_heartbeat_sends_only_allowlisted_report_and_bearer(self):
        credentials = {"server": "https://control.example", "gateway_id": "gw_test",
                       "gateway_token": "permanent-secret"}
        report = {"agent_version": "0.1.0", "uptime_seconds": 123, "interfaces": ["eth0"]}
        with patch.object(agent, "_post_json", return_value={"status": "accepted"}) as post:
            result = agent.heartbeat(credentials, report)
        self.assertEqual(result["status"], "accepted")
        self.assertEqual(post.call_args.args[1], report)
        self.assertEqual(post.call_args.kwargs["token"], "permanent-secret")
        self.assertTrue(post.call_args.args[0].endswith("/api/gateway/heartbeat"))

    def test_snapshot_contains_limited_telemetry(self):
        with patch.object(agent, "interface_names", return_value=["eth0", "wan"]):
            with patch("infinitynet.gateway_agent.Path.read_text", return_value="123.4 0.0"):
                snapshot = agent.collect_heartbeat()
        self.assertEqual(snapshot["interfaces"], ["eth0", "wan"])
        self.assertEqual(snapshot["uptime_seconds"], 123)
        self.assertLessEqual(set(snapshot), {"agent_version", "platform", "firmware",
                                             "interfaces", "uptime_seconds"})

    def test_auth_failure_stops_without_retry(self):
        with patch.object(agent, "load_credentials", return_value={"server": "https://host",
             "gateway_id": "gw", "gateway_token": "bad"}), patch.object(
             agent, "heartbeat", side_effect=agent.GatewayAgentError("HTTP 401", False)):
            result = agent.run_periodic(wait_fn=lambda _: None, report=lambda _: None)
        self.assertEqual(result, 2)


if __name__ == "__main__":
    unittest.main()
