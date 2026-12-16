import unittest
from infinitynet.cli import build_parser


class NativeCliTests(unittest.TestCase):
    def test_status(self):
        self.assertEqual(build_parser().parse_args(["status"]).command, "status")

    def test_netcheck(self):
        self.assertEqual(build_parser().parse_args(["netcheck"]).command, "netcheck")

    def test_help(self):
        self.assertEqual(build_parser().parse_args(["help"]).command, "help")


if __name__ == "__main__":
    unittest.main()
