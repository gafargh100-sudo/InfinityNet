import struct
import unittest

from scripts.connectivity_proof import (
    normalize_asn,
    parse_dns_response,
    upstream_asn_matches,
)


class DNSResponseTests(unittest.TestCase):
    def make_response(self, transaction_id=1234, flags=0x8180, questions=1, answers=1):
        return struct.pack("!HHHHHH", transaction_id, flags, questions, answers, 0, 0)

    def test_accepts_matching_dns_response_with_answer(self):
        result = parse_dns_response(self.make_response(), 1234)
        self.assertEqual(result, {"answer_records": 1, "rcode": 0})

    def test_rejects_wrong_transaction_id(self):
        with self.assertRaisesRegex(RuntimeError, "ID/QR"):
            parse_dns_response(self.make_response(transaction_id=4321), 1234)

    def test_rejects_dns_error_rcode(self):
        with self.assertRaisesRegex(RuntimeError, "RCODE"):
            parse_dns_response(self.make_response(flags=0x8183), 1234)

    def test_rejects_empty_answer(self):
        with self.assertRaisesRegex(RuntimeError, "no answer"):
            parse_dns_response(self.make_response(answers=0), 1234)


class UpstreamIdentityTests(unittest.TestCase):
    def test_normalizes_as_prefix(self):
        self.assertEqual(normalize_asn("AS64500"), "64500")

    def test_accepts_only_expected_upstream(self):
        self.assertTrue(upstream_asn_matches("AS64500", "64500", ["AS64501"]))
        self.assertFalse(upstream_asn_matches("AS64501", "64500", []))
        self.assertFalse(upstream_asn_matches("AS64500", "64500", ["64500"]))
        self.assertFalse(upstream_asn_matches(None, "64500", []))


if __name__ == "__main__":
    unittest.main()
