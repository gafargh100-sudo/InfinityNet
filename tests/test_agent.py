import json
import os
import tempfile
import unittest
from unittest.mock import patch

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
        second = agent.load_or_create_node_id()
        self.assertEqual(first, second)
        self.assertRegex(first, r"^android-[a-f0-9]{32}$")
        self.assertEqual((agent.config_dir() / "node.json").stat().st_mode & 0o777, 0o600)

    def test_snapshot_contains_only_allowlisted_fields(self):
        snapshot = agent.collect_snapshot()
        self.assertEqual(set(snapshot), {
            "agent_version", "platform", "os_release", "python_version",
            "interfaces", "default_route"
        })
        self.assertIsInstance(snapshot["interfaces"], list)
        self.assertLessEqual(len(snapshot["interfaces"]), 32)

    def test_remote_http_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            agent.checkin("http://example.com", "token", "android-" + "a" * 32, {})

    def test_url_credentials_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "credentials"):
            agent.checkin("https://user:pass@example.com", "token", "node", {})


if __name__ == "__main__":
    unittest.main()
