#!/usr/bin/env python3
"""Real, two-sided Linux gateway connectivity proof. No mocks or heartbeat checks."""
import argparse
import ipaddress
import http.client
import json
import os
import re
import secrets
import socket
import struct
import subprocess
import sys
import urllib.request
from urllib.parse import urlparse
from datetime import datetime, timezone
from pathlib import Path

TABLE = "infinitynet_proof"
PUBLIC_TEST_IP = "1.1.1.1"


def run(command, *, input_text=None):
    result = subprocess.run(command, input=input_text, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(
            f"Command failed ({result.returncode}): {' '.join(command)}: "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )
    return result.stdout.strip()


def require_linux_root():
    if not sys.platform.startswith("linux"):
        raise RuntimeError("Gateway-side evidence requires a Linux gateway.")
    if os.geteuid() != 0:
        raise RuntimeError("Run the gateway-side command as root (sudo).")


def valid_interface(value):
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", value):
        raise argparse.ArgumentTypeError("Invalid Linux interface name.")
    return value


def read_interface_stats(interface):
    base = Path("/sys/class/net") / interface / "statistics"
    if not base.is_dir():
        raise RuntimeError(f"Interface does not exist: {interface}")
    fields = ("rx_packets", "tx_packets", "rx_bytes", "tx_bytes")
    return {field: int((base / field).read_text().strip()) for field in fields}


def route_get(destination):
    data = json.loads(run(["ip", "-j", "route", "get", destination]))
    if not data:
        raise RuntimeError(f"No route result for {destination}")
    return data[0]


def nft_counters():
    data = json.loads(run(["nft", "-j", "list", "table", "inet", TABLE]))
    found = {}
    for item in data.get("nftables", []):
        rule = item.get("rule")
        if not rule:
            continue
        comment = rule.get("comment")
        if comment not in ("infinitynet-proof-out", "infinitynet-proof-in"):
            continue
        for expression in rule.get("expr", []):
            counter = expression.get("counter")
            if counter is not None:
                found[comment] = {
                    "packets": int(counter.get("packets", 0)),
                    "bytes": int(counter.get("bytes", 0)),
                }
    return found


def gateway_prepare(args):
    require_linux_root()
    client = str(ipaddress.IPv4Address(args.client_ip))
    # Counter-only rules observe forwarded packets; they do not accept, drop,
    # NAT, redirect, or otherwise change packet treatment.
    rules = "\n".join([
        f"add table inet {TABLE}",
        f"add chain inet {TABLE} forward {{ type filter hook forward priority -300; policy accept; }}",
        f'add rule inet {TABLE} forward iifname "{args.lan_interface}" oifname "{args.wan_interface}" ip saddr {client} counter comment "infinitynet-proof-out"',
        f'add rule inet {TABLE} forward iifname "{args.wan_interface}" oifname "{args.lan_interface}" ip daddr {client} counter comment "infinitynet-proof-in"',
    ]) + "\n"
    run(["nft", "-f", "-"], input_text=rules)
    print(json.dumps({
        "prepared": True,
        "table": f"inet {TABLE}",
        "lan_interface": args.lan_interface,
        "wan_interface": args.wan_interface,
        "client_ip": client,
        "note": "Counter-only observation rules installed; existing firewall policy remains responsible for allowing traffic."
    }, indent=2))
    return 0


def gateway_snapshot(args):
    require_linux_root()
    snapshot = {
        "schema": "infinitynet-gateway-proof-v1",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "lan_interface": args.lan_interface,
        "wan_interface": args.wan_interface,
        "client_ip": str(ipaddress.IPv4Address(args.client_ip)),
        "lan": read_interface_stats(args.lan_interface),
        "wan": read_interface_stats(args.wan_interface),
        "default_route": route_get(PUBLIC_TEST_IP),
        "client_route": route_get(args.client_ip),
        "forward_counters": nft_counters(),
    }
    Path(args.output).write_text(json.dumps(snapshot, indent=2) + "\n")
    print(json.dumps({"snapshot": args.output, "default_route_dev": snapshot["default_route"].get("dev"),
                      "forward_counters": snapshot["forward_counters"]}, indent=2))
    return 0


def gateway_verify(args):
    require_linux_root()
    before = json.loads(Path(args.before).read_text())
    after = json.loads(Path(args.after).read_text())
    client_report = json.loads(Path(args.client_report).read_text())
    failures = []
    checks = {}

    def check(name, passed, detail):
        checks[name] = {"passed": bool(passed), "detail": detail}
        if not passed:
            failures.append(name)

    same_topology = all(
        before.get(key) == after.get(key)
        for key in ("lan_interface", "wan_interface", "client_ip")
    )
    check("matching_gateway_snapshots", same_topology, {
        "before": {key: before.get(key) for key in ("lan_interface", "wan_interface", "client_ip")},
        "after": {key: after.get(key) for key in ("lan_interface", "wan_interface", "client_ip")}
    })
    client_time = datetime.fromisoformat(client_report["tested_at"])
    before_time = datetime.fromisoformat(before["captured_at"])
    after_time = datetime.fromisoformat(after["captured_at"])
    in_window = before_time <= client_time <= after_time
    check("client_report_matches_window", client_report.get("passed") is True
          and client_report.get("client_ip") == after.get("client_ip") and in_window, {
              "client_passed": client_report.get("passed"),
              "client_ip": client_report.get("client_ip"),
              "gateway_client_ip": after.get("client_ip"),
              "baseline": before["captured_at"],
              "client_probe": client_report["tested_at"],
              "final": after["captured_at"]
          })
    check("gateway_wan_route", after["default_route"].get("dev") == after["wan_interface"],
          {"route": after["default_route"], "expected_interface": after["wan_interface"]})
    check("client_route_via_lan", after["client_route"].get("dev") == after["lan_interface"],
          {"route": after["client_route"], "expected_interface": after["lan_interface"]})

    for direction in ("infinitynet-proof-out", "infinitynet-proof-in"):
        start = before["forward_counters"].get(direction, {})
        end = after["forward_counters"].get(direction, {})
        packet_delta = int(end.get("packets", 0)) - int(start.get("packets", 0))
        byte_delta = int(end.get("bytes", 0)) - int(start.get("bytes", 0))
        check(direction, packet_delta > 0 and byte_delta > 0,
              {"packets_delta": packet_delta, "bytes_delta": byte_delta})

    for interface in ("lan", "wan"):
        delta = {
            key: int(after[interface][key]) - int(before[interface][key])
            for key in ("rx_packets", "tx_packets", "rx_bytes", "tx_bytes")
        }
        check(f"{interface}_interface_traffic", any(value > 0 for value in delta.values()), delta)

    report = {
        "schema": "infinitynet-gateway-verification-v1",
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "passed": not failures,
        "checks": checks,
        "scope": "Linux gateway route selection, interface traffic deltas, and client-scoped nftables forward-hook packet/byte deltas.",
        "limitations": [
            "This proves forwarding observed by this gateway during the client probe window; it does not prove provider ownership.",
            "Upstream independence is evaluated separately by the client-side public egress ASN check."
        ]
    }
    Path(args.output).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if not failures else 1


def parse_dns_response(response, transaction_id):
    if len(response) < 12:
        raise RuntimeError("DNS response was shorter than its header.")
    response_id, flags, questions, answers, _, _ = struct.unpack("!HHHHHH", response[:12])
    if response_id != transaction_id or not (flags & 0x8000):
        raise RuntimeError("DNS response ID/QR validation failed.")
    if flags & 0x000F:
        raise RuntimeError(f"DNS server returned RCODE {flags & 0x000F}.")
    if questions < 1 or answers < 1:
        raise RuntimeError("DNS response contained no answer records.")
    return {"answer_records": answers, "rcode": 0}


def normalize_asn(value):
    return str(value).strip().upper().removeprefix("AS")


def upstream_asn_matches(observed, expected, forbidden):
    observed = normalize_asn(observed)
    expected = normalize_asn(expected)
    blocked = {normalize_asn(value) for value in forbidden}
    return bool(observed and observed == expected and observed not in blocked)


def dns_query(server, hostname, timeout):
    transaction_id = secrets.randbits(16)
    labels = hostname.rstrip(".").split(".")
    question = b"".join(bytes([len(label)]) + label.encode("idna") for label in labels) + b"\0"
    packet = struct.pack("!HHHHHH", transaction_id, 0x0100, 1, 0, 0, 0) + question + struct.pack("!HH", 1, 1)
    family = socket.AF_INET6 if ":" in server else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        destination = (server, 53, 0, 0) if family == socket.AF_INET6 else (server, 53)
        sock.sendto(packet, destination)
        response, _ = sock.recvfrom(4096)
    parsed = parse_dns_response(response, transaction_id)
    return {"server": server, "hostname": hostname, **parsed}


def configured_dns_servers():
    servers = []
    for line in Path("/etc/resolv.conf").read_text().splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] == "nameserver":
            try:
                servers.append(str(ipaddress.ip_address(fields[1])))
            except ValueError:
                continue
    return servers


class IPv4HTTPSConnection(http.client.HTTPSConnection):
    """Force the probe onto IPv4, which is the address family observed by nft."""

    def connect(self):
        address = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)[0][4]
        raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw.settimeout(self.timeout)
        if self.source_address:
            raw.bind(self.source_address)
        raw.connect(address)
        context = self._context or __import__("ssl").create_default_context()
        self.sock = context.wrap_socket(raw, server_hostname=self.host)


class IPv4HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, request):
        return self.do_open(
            IPv4HTTPSConnection,
            request,
            context=self._context,
            check_hostname=self._check_hostname,
        )


def direct_https(url, timeout):
    # Ignore HTTP(S)_PROXY environment variables and force IPv4: the probe
    # must originate from this client and match the gateway's IPv4 counters.
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        IPv4HTTPSHandler(),
    )
    request = urllib.request.Request(url, headers={"User-Agent": "InfinityNet-Connectivity-Proof/1.0"})
    with opener.open(request, timeout=timeout) as response:
        body = response.read(65536).decode("utf-8", "replace")
        return {"url": url, "status": response.status, "tls_verified": True, "body": body}


def client_probe(args):
    checks = {}
    failures = []

    def record(name, passed, detail):
        checks[name] = {"passed": bool(passed), "detail": detail}
        if not passed:
            failures.append(name)

    try:
        route = route_get(PUBLIC_TEST_IP)
        actual_gateway = route.get("gateway")
        route_ok = actual_gateway == args.expected_gateway
        source_ok = route.get("prefsrc") == args.client_ip
        if not source_ok and route.get("dev"):
            addresses = json.loads(run(["ip", "-j", "addr", "show", "dev", route["dev"]]))
            source_ok = any(
                item.get("local") == args.client_ip
                for interface in addresses for item in interface.get("addr_info", [])
            )
        record("default_route", route_ok and source_ok, {
            "destination": PUBLIC_TEST_IP, "route": route,
            "expected_gateway": args.expected_gateway,
            "expected_client_ip": args.client_ip,
            "source_address_present": source_ok
        })
    except Exception as exc:
        route = {}
        record("default_route", False, str(exc))

    dns_result = None
    try:
        servers = configured_dns_servers()
        if not servers:
            raise RuntimeError("No IP nameserver is configured in /etc/resolv.conf.")
        errors = []
        for server in servers:
            try:
                dns_result = dns_query(server, args.dns_name, args.timeout)
                break
            except Exception as exc:
                errors.append(f"{server}: {exc}")
        if dns_result is None:
            raise RuntimeError("; ".join(errors))
        record("dns", True, dns_result)
    except Exception as exc:
        record("dns", False, str(exc))

    try:
        destinations = {}
        for url in (args.https_url, "https://ipinfo.io/json"):
            host = urlparse(url).hostname
            addresses = sorted({
                item[4][0] for item in socket.getaddrinfo(host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
            })
            routes = [route_get(address) for address in addresses]
            destinations[host] = {
                "addresses": addresses,
                "routes": routes,
                "via_expected_gateway": bool(routes) and all(item.get("gateway") == args.expected_gateway for item in routes)
            }
        route_passed = all(item["via_expected_gateway"] for item in destinations.values())
        record("https_destination_routes", route_passed, destinations)
    except Exception as exc:
        record("https_destination_routes", False, str(exc))

    try:
        https = direct_https(args.https_url, args.timeout)
        record("https_tls", https["status"] == 200, {
            "url": https["url"], "http_status": https["status"],
            "certificate_validation": "Python default TLS trust store; no verification bypass"
        })
    except Exception as exc:
        record("https_tls", False, str(exc))

    try:
        egress = direct_https("https://ipinfo.io/json", args.timeout)
        info = json.loads(egress["body"])
        org = info.get("org", "")
        match = re.match(r"AS(\d+)", org)
        actual_asn = match.group(1) if match else None
        expected_asn = normalize_asn(args.expected_upstream_asn)
        forbidden = sorted({normalize_asn(value) for value in args.forbidden_upstream_asn})
        asn_ok = upstream_asn_matches(actual_asn, expected_asn, forbidden)
        record("upstream_independence", asn_ok, {
            "public_ip": info.get("ip"),
            "observed_asn": actual_asn,
            "observed_organization": org,
            "expected_asn": expected_asn,
            "forbidden_asns": sorted(forbidden),
            "provider_identity_source": "HTTPS ipinfo.io response; verify ASN ownership independently before accepting result"
        })
    except Exception as exc:
        record("upstream_independence", False, str(exc))

    report = {
        "schema": "infinitynet-client-proof-v1",
        "tested_at": datetime.now(timezone.utc).isoformat(),
        "client_ip": args.client_ip,
        "expected_gateway": args.expected_gateway,
        "passed": not failures,
        "checks": checks,
        "limitations": [
            "The expected upstream ASN must identify an independently contracted/non-carrier upstream.",
            "ASN matching alone does not prove commercial ownership, transit contracts, or regulatory authorization.",
            "Pair this report with gateway-before and gateway-after snapshots and their verification report."
        ]
    }
    Path(args.output).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if not failures else 1


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    prepare = commands.add_parser("gateway-prepare", help="install isolated, counter-only forwarding observers")
    prepare.add_argument("--lan-interface", required=True, type=valid_interface)
    prepare.add_argument("--wan-interface", required=True, type=valid_interface)
    prepare.add_argument("--client-ip", required=True)
    prepare.set_defaults(func=gateway_prepare)

    snap = commands.add_parser("gateway-snapshot", help="capture route and packet-counter baseline/final evidence")
    snap.add_argument("--lan-interface", required=True, type=valid_interface)
    snap.add_argument("--wan-interface", required=True, type=valid_interface)
    snap.add_argument("--client-ip", required=True)
    snap.add_argument("--output", required=True)
    snap.set_defaults(func=gateway_snapshot)

    verify = commands.add_parser("gateway-verify", help="compare snapshots after the client probe")
    verify.add_argument("--before", required=True)
    verify.add_argument("--after", required=True)
    verify.add_argument("--client-report", required=True)
    verify.add_argument("--output", required=True)
    verify.set_defaults(func=gateway_verify)

    client = commands.add_parser("client", help="test a separate client through the gateway")
    client.add_argument("--expected-gateway", required=True)
    client.add_argument("--client-ip", required=True)
    client.add_argument("--expected-upstream-asn", required=True)
    client.add_argument("--forbidden-upstream-asn", action="append", default=[])
    client.add_argument("--dns-name", default="example.com")
    client.add_argument("--https-url", default="https://www.cloudflare.com/cdn-cgi/trace")
    client.add_argument("--timeout", type=float, default=10.0)
    client.add_argument("--output", default="infinitynet-client-proof.json")
    client.set_defaults(func=client_probe)

    cleanup = commands.add_parser("gateway-cleanup", help="remove only the InfinityNet proof counter table")
    cleanup.set_defaults(func=lambda args: (require_linux_root(), run(["nft", "delete", "table", "inet", TABLE]), print("Removed inet infinitynet_proof table."), 0)[-1])
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"CONNECTIVITY PROOF ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
