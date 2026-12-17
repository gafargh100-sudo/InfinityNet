"""Unit tests for the Linux gateway data-plane configuration and rule generation."""
import ipaddress
import json
import tempfile
import unittest
from pathlib import Path

from infinitynet import dataplane


class GatewayDataPlaneTests(unittest.TestCase):
    def setUp(self):
        self.config = dataplane._load_config_from_values(
            "br-lan", "eth1",
            ipaddress.ip_interface("192.168.50.1/24"),
            ipaddress.ip_network("192.168.50.0/24"),
            ["1.1.1.1", "9.9.9.9"],
        )

    def test_config_has_explicit_lan_wan_and_dns(self):
        self.assertEqual(self.config["lan_interface"], "br-lan")
        self.assertEqual(self.config["wan_interface"], "eth1")
        self.assertEqual(self.config["lan_cidr"], "192.168.50.0/24")
        self.assertEqual(self.config["upstream_dns"], ["1.1.1.1", "9.9.9.9"])

    def test_rejects_lan_address_outside_subnet(self):
        with self.assertRaises(dataplane.DataPlaneError):
            dataplane._load_config_from_values(
                "br-lan", "eth1",
                ipaddress.ip_interface("192.168.60.1/24"),
                ipaddress.ip_network("192.168.50.0/24"),
                ["1.1.1.1"],
            )

    def test_rejects_mismatched_prefix(self):
        with self.assertRaises(dataplane.DataPlaneError):
            dataplane._load_config_from_values(
                "br-lan", "eth1",
                ipaddress.ip_interface("192.168.50.1/25"),
                ipaddress.ip_network("192.168.50.0/24"),
                ["1.1.1.1"],
            )

    def test_rejects_same_lan_and_wan_interface(self):
        with self.assertRaises(dataplane.DataPlaneError):
            dataplane._load_config_from_values(
                "eth0", "eth0",
                ipaddress.ip_interface("192.168.50.1/24"),
                ipaddress.ip_network("192.168.50.0/24"),
                ["1.1.1.1"],
            )

    def test_nft_rules_only_forward_declared_lan_to_wan(self):
        rules = dataplane.render_nft(self.config)
        self.assertIn("policy drop", rules)
        self.assertIn('iifname "br-lan" oifname "eth1"', rules)
        self.assertIn("ip saddr 192.168.50.0/24", rules)
        self.assertIn('iifname "eth1" oifname "br-lan"', rules)
        self.assertIn("ct state established,related", rules)
        self.assertIn('oifname "eth1" ip saddr 192.168.50.0/24 counter masquerade', rules)
        self.assertIn("udp dport 53", rules)
        self.assertIn("tcp dport 53", rules)

    def test_saved_config_is_validated_before_use(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gateway.json"
            path.write_text(json.dumps(self.config))
            loaded = dataplane._load_config(path)
            self.assertEqual(loaded, self.config)

    def test_rejects_invalid_saved_config_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gateway.json"
            path.write_text(json.dumps({"schema": "wrong"}))
            with self.assertRaises(dataplane.DataPlaneError):
                dataplane._load_config(path)


if __name__ == "__main__":
    unittest.main()
