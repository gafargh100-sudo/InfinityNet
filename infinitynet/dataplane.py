"""Linux IPv4 gateway data plane: forwarding, firewall, source NAT and DNS.

This module is intentionally Linux-only and requires an administrator. It never
changes the WAN default route or Wi-Fi configuration.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

TABLE = "infinitynet_dp"
CONFIG_DIR = Path("/etc/infinitynet")
CONFIG_PATH = CONFIG_DIR / "gateway.json"
DNS_CONFIG = Path("/etc/dnsmasq.d/90-infinitynet.conf")
SERVICE_FILE = Path("/etc/systemd/system/infinitynet-dataplane.service")
STATE_DIR = Path("/var/lib/infinitynet")
STATE_PATH = STATE_DIR / "dataplane-state.json"
TOOLS = ("ip", "nft", "sysctl", "systemctl")


class DataPlaneError(RuntimeError):
    pass


def _run(command: list[str], *, input_text: str | None = None) -> str:
    result = subprocess.run(command, input=input_text, text=True, capture_output=True)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise DataPlaneError(f"{' '.join(command)} failed ({result.returncode}): {detail}")
    return result.stdout.strip()


def _require_linux_root() -> None:
    if not sys.platform.startswith("linux"):
        raise DataPlaneError("The InfinityNet gateway data plane requires Linux.")
    if os.geteuid() != 0:
        raise DataPlaneError("Run this gateway operation as root.")
    missing = [name for name in TOOLS if shutil.which(name) is None]
    if missing:
        raise DataPlaneError("Missing required system tools: " + ", ".join(missing))


def _interface(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", value):
        raise DataPlaneError(f"Invalid Linux interface name: {value!r}")
    return value


def _load_config(path: str | Path = CONFIG_PATH) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DataPlaneError(f"Cannot read gateway config: {exc}") from None
    if not isinstance(data, dict) or data.get("schema") != "infinitynet-gateway-dataplane-v1":
        raise DataPlaneError("Unsupported or invalid gateway configuration.")
    lan = _interface(data.get("lan_interface"))
    wan = _interface(data.get("wan_interface"))
    if lan == wan:
        raise DataPlaneError("LAN and WAN interfaces must be different.")
    try:
        network = ipaddress.ip_network(data.get("lan_cidr"), strict=True)
        address = ipaddress.ip_interface(data.get("lan_address"))
    except (TypeError, ValueError) as exc:
        raise DataPlaneError(f"Invalid LAN IPv4 address/network: {exc}") from None
    if network.version != 4 or address.version != 4 or address.ip not in network:
        raise DataPlaneError("LAN address must be an IPv4 address inside the IPv4 LAN subnet.")
    if network.prefixlen < 8 or network.prefixlen > 30:
        raise DataPlaneError("LAN subnet must have a prefix between /8 and /30.")
    if address.network.prefixlen != network.prefixlen:
        raise DataPlaneError("LAN address prefix must match LAN subnet prefix.")
    dns = data.get("upstream_dns")
    if not isinstance(dns, list) or not dns:
        raise DataPlaneError("At least one upstream DNS resolver is required.")
    normalized_dns = []
    for item in dns:
        try:
            ip = ipaddress.ip_address(item)
        except (ValueError, TypeError):
            raise DataPlaneError(f"Upstream DNS must be a literal IP address: {item!r}") from None
        if ip.version != 4 or ip.is_unspecified or ip.is_multicast:
            raise DataPlaneError("Upstream DNS resolvers must be usable IPv4 addresses.")
        normalized_dns.append(str(ip))
    return {
        "schema": "infinitynet-gateway-dataplane-v1",
        "lan_interface": lan,
        "wan_interface": wan,
        "lan_address": str(address),
        "lan_cidr": str(network),
        "upstream_dns": normalized_dns,
    }


def _preflight(config: dict) -> dict:
    interfaces = json.loads(_run(["ip", "-j", "link", "show"]))
    names = {item.get("ifname") for item in interfaces}
    for name in (config["lan_interface"], config["wan_interface"]):
        if name not in names:
            raise DataPlaneError(f"Configured interface does not exist: {name}")
    addresses = json.loads(_run(["ip", "-j", "addr", "show", "dev", config["lan_interface"]]))
    assigned = {
        item.get("local") for iface in addresses for item in iface.get("addr_info", [])
        if item.get("family") == "inet"
    }
    lan_ip = config["lan_address"].split("/")[0]
    if lan_ip not in assigned:
        raise DataPlaneError(
            f"LAN address {config['lan_address']} is not assigned to {config['lan_interface']}; "
            "configure the LAN interface first."
        )
    wan_addresses = json.loads(_run(["ip", "-j", "addr", "show", "dev", config["wan_interface"]]))
    lan_network = ipaddress.ip_network(config["lan_cidr"])
    for iface in wan_addresses:
        for item in iface.get("addr_info", []):
            if item.get("family") == "inet":
                wan_network = ipaddress.ip_interface(f'{item["local"]}/{item["prefixlen"]}').network
                if lan_network.overlaps(wan_network):
                    raise DataPlaneError(f"LAN subnet {lan_network} overlaps WAN subnet {wan_network}.")
    defaults = json.loads(_run(["ip", "-j", "route", "show", "default"]))
    if not any(item.get("dev") == config["wan_interface"] for item in defaults):
        raise DataPlaneError(
            "No IPv4 default route uses the declared WAN interface; InfinityNet will not change routing."
        )
    route = json.loads(_run(["ip", "-j", "route", "get", "1.1.1.1"]))
    if not route or route[0].get("dev") != config["wan_interface"]:
        raise DataPlaneError(
            "The existing route to 1.1.1.1 does not use the declared WAN interface; "
            "InfinityNet will not replace your default route."
        )
    return {"default_route": route[0], "lan_address_assigned": True}


def render_nft(config: dict) -> str:
    lan = config["lan_interface"]
    wan = config["wan_interface"]
    subnet = config["lan_cidr"]
    return "\n".join([
        f"add table inet {TABLE}",
        f"add chain inet {TABLE} forward {{ type filter hook forward priority filter; policy drop; }}",
        f'add rule inet {TABLE} forward iifname "{lan}" oifname "{wan}" ip saddr {subnet} ct state new,established,related counter accept',
        f'add rule inet {TABLE} forward iifname "{wan}" oifname "{lan}" ip daddr {subnet} ct state established,related counter accept',
        f"add chain inet {TABLE} postrouting {{ type nat hook postrouting priority srcnat; policy accept; }}",
        f'add rule inet {TABLE} postrouting oifname "{wan}" ip saddr {subnet} counter masquerade',
        f"add chain inet {TABLE} input {{ type filter hook input priority -10; policy accept; }}",
        f'add rule inet {TABLE} input iifname "{lan}" ip daddr {lan_ip(config)} udp dport 53 counter accept',
        f'add rule inet {TABLE} input iifname "{lan}" ip daddr {lan_ip(config)} tcp dport 53 counter accept',
        "",
    ])


def lan_ip(config: dict) -> str:
    return config["lan_address"].split("/")[0]


def _write_private(path: Path, content: str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        raise DataPlaneError(f"Refusing to overwrite existing file: {path}")
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(content)
    os.chmod(path, mode)


def configure(args) -> int:
    _require_linux_root()
    lan = _interface(args.lan_interface)
    wan = _interface(args.wan_interface)
    if lan == wan:
        raise DataPlaneError("LAN and WAN interfaces must be different.")
    if not args.confirm_dedicated_gateway:
        raise DataPlaneError(
            "This creates a forwarding firewall with default-drop policy. "
            "Repeat with --confirm-dedicated-gateway only on a dedicated lab gateway."
        )
    try:
        network = ipaddress.ip_network(args.lan_cidr, strict=True)
        address = ipaddress.ip_interface(args.lan_address)
        dns = [str(ipaddress.IPv4Address(item)) for item in
               (args.upstream_dns if args.upstream_dns else ["1.1.1.1", "9.9.9.9"])]
    except ValueError as exc:
        raise DataPlaneError(f"Invalid IPv4 network/address/DNS value: {exc}") from None
    config = _load_config_from_values(lan, wan, address, network, dns)
    if any(path.exists() for path in (CONFIG_PATH, DNS_CONFIG, SERVICE_FILE, STATE_PATH)):
        raise DataPlaneError("Existing InfinityNet gateway config detected; refusing to overwrite it.")
    if not Path("/etc/dnsmasq.conf").is_file() or shutil.which("dnsmasq") is None:
        raise DataPlaneError("Install dnsmasq and its /etc/dnsmasq.conf before configuring DNS.")
    main_dns = Path("/etc/dnsmasq.conf").read_text(encoding="utf-8", errors="replace")
    if not re.search(r"(?m)^\s*conf-dir\s*=\s*/etc/dnsmasq\.d(?:,|$)", main_dns):
        raise DataPlaneError(
            "/etc/dnsmasq.conf must include conf-dir=/etc/dnsmasq.d; "
            "configure that include explicitly before continuing."
        )
    if not Path("/etc/systemd/system").is_dir() or shutil.which("systemctl") is None:
        raise DataPlaneError("A systemd-based Linux gateway is required for managed DNS service startup.")
    # Refuse to take over an existing default-route or network-manager setup.
    _preflight(config)
    original_forwarding = Path("/proc/sys/net/ipv4/ip_forward").read_text().strip()
    STATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    STATE_DIR.chmod(0o700)
    _write_private(STATE_PATH, json.dumps({"original_ip_forward": original_forwarding}, indent=2) + "\n")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    CONFIG_DIR.chmod(0o700)
    _write_private(CONFIG_PATH, json.dumps(config, indent=2) + "\n")
    dns_lines = [
        "# Managed by INFINITY NET. Do not edit while the data plane is active.",
        "port=53",
        f"interface={lan}",
        "bind-dynamic",
        "no-resolv",
        "domain-needed",
        "bogus-priv",
        "cache-size=1000",
        f"listen-address={lan_ip(config)}",
    ] + [f"server={server}" for server in dns]
    try:
        _write_private(DNS_CONFIG, "\n".join(dns_lines) + "\n", 0o644)
        service_content = "\n".join([
            "[Unit]",
            "Description=INFINITY NET Linux gateway data plane",
            "Wants=network-online.target",
            "After=network-online.target dnsmasq.service",
            "Requires=dnsmasq.service",
            "",
            "[Service]",
            "Type=oneshot",
            "RemainAfterExit=yes",
            f"WorkingDirectory={Path(__file__).resolve().parent.parent}",
            f"Environment=PYTHONPATH={Path(__file__).resolve().parent.parent}",
            f"ExecStart={sys.executable} -m infinitynet dataplane apply --config-file {CONFIG_PATH}",
            f"ExecStop={sys.executable} -m infinitynet dataplane cleanup --config-file {CONFIG_PATH}",
            "",
            "[Install]",
            "WantedBy=multi-user.target",
            "",
        ])
        _write_private(SERVICE_FILE, service_content, 0o644)
        _run(["systemctl", "restart", "dnsmasq"])
        _run(["systemctl", "daemon-reload"])
        _run(["systemctl", "enable", "--now", "infinitynet-dataplane.service"])
    except Exception:
        try:
            _run(["systemctl", "disable", "--now", "infinitynet-dataplane.service"])
        except Exception:
            pass
        try:
            _run(["nft", "delete", "table", "inet", TABLE])
        except Exception:
            pass
        try:
            _run(["sysctl", "-w", f"net.ipv4.ip_forward={original_forwarding}"])
        except Exception:
            pass
        for path in (DNS_CONFIG, SERVICE_FILE, CONFIG_PATH, STATE_PATH):
            try:
                path.unlink()
            except FileNotFoundError:
                pass
        try:
            _run(["systemctl", "daemon-reload"])
            _run(["systemctl", "restart", "dnsmasq"])
        except Exception:
            pass
        raise
    print(json.dumps({
        "configured": True,
        "data_plane": "active",
        "lan": {"interface": lan, "address": config["lan_address"], "subnet": config["lan_cidr"]},
        "wan": {"interface": wan, "default_route_verified": True},
        "dns": {"listen_address": lan_ip(config), "upstream_resolvers": dns},
        "forwarding": "enabled",
        "nat": "IPv4 masquerade",
        "firewall": "InfinityNet-owned forward chain; default drop; LAN-to-WAN only",
        "warning": "Clients must use the LAN gateway address and have valid LAN addressing. Existing firewall input rules must permit LAN DNS."
    }, indent=2))
    return 0


def _load_config_from_values(lan, wan, address, network, dns):
    if lan == wan:
        raise DataPlaneError("LAN and WAN interfaces must be different.")
    if network.version != 4 or address.version != 4 or address.ip not in network:
        raise DataPlaneError("LAN address must be inside an IPv4 LAN subnet.")
    if not 8 <= network.prefixlen <= 30 or address.network.prefixlen != network.prefixlen:
        raise DataPlaneError("Use a matching IPv4 LAN prefix between /8 and /30.")
    if not dns:
        raise DataPlaneError("At least one upstream DNS resolver is required.")
    return {
        "schema": "infinitynet-gateway-dataplane-v1",
        "lan_interface": lan,
        "wan_interface": wan,
        "lan_address": str(address),
        "lan_cidr": str(network),
        "upstream_dns": dns,
    }


def _apply_nft(config: dict) -> None:
    exists = subprocess.run(["nft", "list", "table", "inet", TABLE],
                            text=True, capture_output=True).returncode == 0
    script = render_nft(config)
    if exists:
        script = f"delete table inet {TABLE}\n" + script
    _run(["nft", "-f", "-"], input_text=script)


def apply(args) -> int:
    _require_linux_root()
    config = _load_config(args.config_file)
    preflight = _preflight(config)
    if not DNS_CONFIG.is_file():
        raise DataPlaneError("InfinityNet DNS configuration is missing; run dataplane configure first.")
    _run(["systemctl", "is-active", "--quiet", "dnsmasq"])
    STATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not STATE_PATH.exists():
        original = Path("/proc/sys/net/ipv4/ip_forward").read_text().strip()
        _write_private(STATE_PATH, json.dumps({"original_ip_forward": original}, indent=2) + "\n")
    _apply_nft(config)
    _run(["sysctl", "-w", "net.ipv4.ip_forward=1"])
    print(json.dumps({"active": True, "forwarding": True, "nat": True,
                      "dnsmasq": "active", "route": preflight["default_route"]}, indent=2))
    return 0


def status(args) -> int:
    config = _load_config(args.config_file)
    result = {
        "configured": True,
        "platform": platform.system(),
        "config": config,
        "forwarding": "unknown",
        "dnsmasq": "unknown",
        "nft_table": "unknown",
        "default_route": "unknown",
    }
    try:
        result["forwarding"] = Path("/proc/sys/net/ipv4/ip_forward").read_text().strip() == "1"
    except OSError:
        pass
    if shutil.which("systemctl"):
        check = subprocess.run(["systemctl", "is-active", "--quiet", "dnsmasq"])
        result["dnsmasq"] = check.returncode == 0
        dp_check = subprocess.run(["systemctl", "is-active", "--quiet", "infinitynet-dataplane.service"])
        result["service"] = dp_check.returncode == 0
    if shutil.which("nft"):
        check = subprocess.run(["nft", "list", "table", "inet", TABLE],
                               text=True, capture_output=True)
        result["nft_table"] = check.returncode == 0
    if shutil.which("ip"):
        try:
            routes = json.loads(_run(["ip", "-j", "route", "get", "1.1.1.1"]))
            result["default_route"] = routes[0] if routes else None
        except Exception as exc:
            result["default_route"] = str(exc)
    route_ok = isinstance(result["default_route"], dict) and result["default_route"].get("dev") == config["wan_interface"]
    result["wan_route_matches_config"] = route_ok
    print(json.dumps(result, indent=2))
    return 0 if result["forwarding"] is True and result["dnsmasq"] is True and result["nft_table"] is True and result.get("service") is True and route_ok else 1


def cleanup(args) -> int:
    _require_linux_root()
    result = subprocess.run(["nft", "delete", "table", "inet", TABLE],
                            text=True, capture_output=True)
    if result.returncode and "No such file" not in result.stderr:
        raise DataPlaneError(result.stderr.strip() or "nft table removal failed")
    original = None
    if STATE_PATH.exists():
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        original = state.get("original_ip_forward")
    if original is not None:
        if original not in ("0", "1"):
            raise DataPlaneError("Saved original IP forwarding state is invalid; leaving it unchanged.")
        _run(["sysctl", "-w", f"net.ipv4.ip_forward={original}"])
        try:
            STATE_PATH.unlink()
        except FileNotFoundError:
            pass
    return 0


def stop(args) -> int:
    _require_linux_root()
    _load_config(args.config_file)
    _run(["systemctl", "disable", "--now", "infinitynet-dataplane.service"])
    cleanup(args)
    for path in (DNS_CONFIG, SERVICE_FILE, CONFIG_PATH):
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    _run(["systemctl", "daemon-reload"])
    _run(["systemctl", "restart", "dnsmasq"])
    print("InfinityNet data plane removed. Existing firewall tables and the WAN default route were not changed.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="infinitynet dataplane",
                                     description="Linux gateway forwarding, NAT and DNS")
    sub = parser.add_subparsers(dest="action", required=True)
    setup = sub.add_parser("configure", help="configure a dedicated Linux gateway")
    setup.add_argument("--lan-interface", required=True)
    setup.add_argument("--wan-interface", required=True)
    setup.add_argument("--lan-address", required=True, help="Gateway LAN address, e.g. 192.168.50.1/24")
    setup.add_argument("--lan-cidr", required=True, help="Client LAN subnet, e.g. 192.168.50.0/24")
    setup.add_argument("--upstream-dns", action="append", default=None,
                       help="upstream IPv4 DNS resolver; repeat as needed (default: 1.1.1.1 and 9.9.9.9)")
    setup.add_argument("--confirm-dedicated-gateway", action="store_true")
    apply_cmd = sub.add_parser("apply", help="apply the saved forwarding/NAT rules")
    apply_cmd.add_argument("--config-file", default=str(CONFIG_PATH))
    status_cmd = sub.add_parser("status", help="inspect active forwarding, DNS and firewall state")
    status_cmd.add_argument("--config-file", default=str(CONFIG_PATH))
    stop_cmd = sub.add_parser("stop", help="disable the InfinityNet data plane and remove its managed config")
    stop_cmd.add_argument("--config-file", default=str(CONFIG_PATH))
    cleanup_cmd = sub.add_parser("cleanup", help=argparse.SUPPRESS)
    cleanup_cmd.add_argument("--config-file", default=str(CONFIG_PATH))
    args = parser.parse_args(argv)
    try:
        if args.action == "configure":
            return configure(args)
        if args.action == "apply":
            return apply(args)
        if args.action == "status":
            return status(args)
        if args.action == "stop":
            return stop(args)
        if args.action == "cleanup":
            return cleanup(args)
    except (OSError, ValueError, DataPlaneError) as exc:
        print("INFINITY NET data plane:", exc, file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
