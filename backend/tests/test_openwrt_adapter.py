"""Safety tests for the OpenWrt read-only gateway adapter.

All SSH calls are mocked: these tests verify command construction and failure
handling, not connectivity to physical router hardware.
"""
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.app import openwrt_status


class OpenWrtAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.key_path = os.path.join(self.tmp.name, "router_key")
        with open(self.key_path, "w", encoding="utf-8") as key_file:
            key_file.write("test-only-placeholder")
        self.env = {
            "OPENWRT_HOST": "192.0.2.1",
            "OPENWRT_USER": "netops",
            "OPENWRT_SSH_KEY": self.key_path,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_configuration_fails_closed_without_ssh(self):
        with patch.dict(os.environ, {
            "OPENWRT_HOST": "", "OPENWRT_SSH_KEY": ""
        }), patch("backend.app.subprocess.run") as run:
            result = openwrt_status()
        self.assertFalse(result["configured"])
        self.assertFalse(result["reachable"])
        run.assert_not_called()

    def test_invalid_host_is_rejected_before_ssh(self):
        for host in ("-oProxyCommand=bad", "router..example", "bad host", "router;id"):
            with self.subTest(host=host), patch.dict(os.environ, {
                **self.env, "OPENWRT_HOST": host
            }), patch("backend.app.subprocess.run") as run:
                result = openwrt_status()
            self.assertFalse(result["reachable"])
            run.assert_not_called()

    def test_invalid_username_is_rejected_before_ssh(self):
        with patch.dict(os.environ, {
            **self.env, "OPENWRT_USER": "netops;id"
        }), patch("backend.app.subprocess.run") as run:
            result = openwrt_status()
        self.assertFalse(result["reachable"])
        run.assert_not_called()

    def test_missing_key_is_rejected_before_ssh(self):
        with patch.dict(os.environ, {
            **self.env, "OPENWRT_SSH_KEY": os.path.join(self.tmp.name, "missing")
        }), patch("backend.app.subprocess.run") as run:
            result = openwrt_status()
        self.assertFalse(result["reachable"])
        run.assert_not_called()

    def test_success_uses_fixed_command_strict_host_key_and_timeout(self):
        payload = '{"interface":[{"interface":"wan","up":true}]}'
        completed = SimpleNamespace(returncode=0, stdout=payload, stderr="")
        with patch.dict(os.environ, self.env), patch(
            "backend.app.subprocess.run", return_value=completed
        ) as run:
            result = openwrt_status()
        self.assertTrue(result["reachable"])
        self.assertEqual(result["interfaces"][0]["interface"], "wan")
        args, kwargs = run.call_args
        command = args[0]
        self.assertEqual(command[-1], "ubus call network.interface dump")
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertIn("BatchMode=yes", command)
        self.assertEqual(kwargs["timeout"], 8)
        self.assertNotIn("uci", " ".join(command))

    def test_oversized_output_is_rejected(self):
        completed = SimpleNamespace(returncode=0, stdout="x" * 65537, stderr="")
        with patch.dict(os.environ, self.env), patch(
            "backend.app.subprocess.run", return_value=completed
        ):
            result = openwrt_status()
        self.assertFalse(result["reachable"])
        self.assertIn("64 KiB", result["error"])

    def test_invalid_json_and_unexpected_schema_are_rejected(self):
        for payload in ("not-json", '{"interface":{}}', '[]'):
            completed = SimpleNamespace(returncode=0, stdout=payload, stderr="")
            with self.subTest(payload=payload), patch.dict(
                os.environ, self.env
            ), patch("backend.app.subprocess.run", return_value=completed):
                result = openwrt_status()
            self.assertFalse(result["reachable"])

    def test_ssh_failure_does_not_leak_stderr(self):
        completed = SimpleNamespace(
            returncode=255, stdout="", stderr="private-hostname and key details"
        )
        with patch.dict(os.environ, self.env), patch(
            "backend.app.subprocess.run", return_value=completed
        ):
            result = openwrt_status()
        self.assertFalse(result["reachable"])
        self.assertNotIn("private-hostname", str(result))
        self.assertNotIn("key details", str(result))

    def test_ssh_timeout_is_reported(self):
        import subprocess
        with patch.dict(os.environ, self.env), patch(
            "backend.app.subprocess.run",
            side_effect=subprocess.TimeoutExpired("ssh", 8)
        ):
            result = openwrt_status()
        self.assertFalse(result["reachable"])
        self.assertIn("timed out", result["error"])


if __name__ == "__main__":
    unittest.main()
