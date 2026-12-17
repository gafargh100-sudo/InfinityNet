import os
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

from infinitynet import agent


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"INFINITYNET_AGENT_HOME": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_identity_is_stable_and_private(self):
        first = agent.load_or_create_node_id()
        self.assertEqual(first, agent.load_or_create_node_id())
        self.assertRegex(first, r"^android-[a-f0-9]{32}$")
        self.assertEqual((agent.config_dir() / "node.json").stat().st_mode & 0o777, 0o600)

    def test_snapshot_contains_only_allowlisted_fields(self):
        with patch.object(agent, "connectivity_probe", return_value={"status": "online"}):
            snapshot = agent.collect_snapshot()
        self.assertEqual(set(snapshot), {"agent_version", "platform", "os_release",
            "python_version", "interfaces", "default_route", "connectivity"})
        self.assertLessEqual(len(snapshot["interfaces"]), 32)

    def test_probe_reports_successful_https_204_without_body(self):
        response = MagicMock()
        response.status = 204
        response.__enter__.return_value = response
        response.read.return_value = b""
        with patch.object(agent.socket, "getaddrinfo", return_value=[("ok",)]), patch.object(
            agent.urllib.request, "urlopen", return_value=response
        ) as open_url:
            result = agent.connectivity_probe("https://probe.example/204")
        self.assertEqual(result["status"], "online")
        self.assertTrue(result["dns_resolved"])
        self.assertTrue(result["https_reachable"])
        self.assertEqual(result["http_status"], 204)
        self.assertIsInstance(result["latency_ms"], float)
        self.assertEqual(result["probe_host"], "probe.example")
        self.assertEqual(open_url.call_args.kwargs["timeout"], agent.PROBE_TIMEOUT_SECONDS)
        response.read.assert_called_once_with(1)

    def test_probe_reports_dns_failure_without_http_request(self):
        with patch.object(agent.socket, "getaddrinfo", side_effect=OSError("no DNS")), patch.object(
            agent.urllib.request, "urlopen"
        ) as open_url:
            result = agent.connectivity_probe("https://probe.example/204")
        self.assertEqual(result["status"], "offline")
        self.assertFalse(result["dns_resolved"])
        self.assertFalse(result["https_reachable"])
        self.assertIsNone(result["http_status"])
        open_url.assert_not_called()

    def test_probe_rejects_non_https_and_embedded_credentials(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            agent.connectivity_probe("http://probe.example/check")
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            agent.connectivity_probe("https://user:pass@probe.example/check")

    def test_probe_distinguishes_unexpected_http_response(self):
        response = MagicMock()
        response.status = 200
        response.__enter__.return_value = response
        with patch.object(agent.socket, "getaddrinfo", return_value=[("ok",)]), patch.object(
            agent.urllib.request, "urlopen", return_value=response
        ):
            result = agent.connectivity_probe("https://probe.example/204")
        self.assertEqual(result["status"], "unexpected_response")
        self.assertTrue(result["https_reachable"])
        self.assertEqual(result["http_status"], 200)

    def test_remote_http_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            agent.checkin("http://example.com", "token", "node", {})

    def test_url_credentials_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "credentials"):
            agent.checkin("https://user:pass@example.com", "token", "node", {})

    def test_transient_failure_retries_then_recovers(self):
        waits, reports = [], []
        outcomes = [agent.CheckinError("offline", True), {"checked_in_at": "now"}]
        def fake_checkin(*args):
            value = outcomes.pop(0)
            if isinstance(value, Exception):
                raise value
            return value
        def wait(seconds):
            waits.append(seconds)
            return len(waits) == 2
        with patch.object(agent, "collect_snapshot", return_value={}), patch.object(agent, "checkin", side_effect=fake_checkin):
            result = agent.run_periodic("https://host", "secret", "node",
                wait_fn=wait, random_fn=lambda: 0.5, report=reports.append)
        self.assertEqual(result, 0)
        self.assertEqual(waits, [5, 60])
        self.assertTrue(any("retrying" in item for item in reports))
        self.assertTrue(any("accepted" in item for item in reports))

    def test_auth_failure_stops_without_retry(self):
        with patch.object(agent, "collect_snapshot", return_value={}), patch.object(
            agent, "checkin", side_effect=agent.CheckinError("HTTP 401", False)
        ):
            result = agent.run_periodic("https://host", "bad", "node", report=lambda _: None)
        self.assertEqual(result, 2)

    def test_retry_backoff_is_capped(self):
        waits = []
        def fail(*args):
            raise agent.CheckinError("offline", True)
        def wait(seconds):
            waits.append(seconds)
            return len(waits) == 4
        with patch.object(agent, "collect_snapshot", return_value={}), patch.object(agent, "checkin", side_effect=fail):
            agent.run_periodic("https://host", "token", "node", retry_base=5,
                max_backoff=10, wait_fn=wait, random_fn=lambda: 0.5, report=lambda _: None)
        self.assertEqual(waits, [5, 10, 10, 10])


if __name__ == "__main__":
    unittest.main()
