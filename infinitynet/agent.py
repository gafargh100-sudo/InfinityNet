"""INFINITY NET first-node agent: minimal, read-only Android/Linux telemetry."""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import re
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

AGENT_VERSION = "0.3.0"
MAX_RESPONSE_BYTES = 16384
DEFAULT_PROBE_URL = "https://connectivitycheck.gstatic.com/generate_204"
PROBE_TIMEOUT_SECONDS = 4


def config_dir() -> Path:
    override = os.environ.get("INFINITYNET_AGENT_HOME")
    return Path(override).expanduser() if override else Path.home() / ".config" / "infinitynet"


def load_or_create_node_id() -> str:
    directory = config_dir()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        directory.chmod(0o700)
    except OSError:
        pass
    path = directory / "node.json"
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            node_id = data.get("device_id", "")
            if isinstance(node_id, str) and re.fullmatch(r"android-[a-f0-9]{32}", node_id):
                return node_id
        except (OSError, ValueError, AttributeError):
            pass
        raise RuntimeError(f"Invalid agent identity file: {path}; move it aside and run init again.")
    node_id = "android-" + uuid.uuid4().hex
    temp = path.with_suffix(".tmp")
    fd = os.open(str(temp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump({"device_id": node_id}, stream)
        stream.write("\n")
    os.replace(temp, path)
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return node_id


def interface_snapshot() -> list[dict]:
    result = []
    root = Path("/sys/class/net")
    try:
        names = sorted(p.name for p in root.iterdir() if p.is_dir())
    except OSError:
        names = []
    for name in names[:32]:
        state_path = root / name / "operstate"
        try:
            state = state_path.read_text(encoding="ascii").strip().lower()
        except OSError:
            state = "unknown"
        result.append({"name": name[:15], "up": state in ("up", "unknown")})
    return result


def has_default_route() -> bool:
    path = Path("/proc/net/route")
    try:
        lines = path.read_text(encoding="ascii").splitlines()[1:]
    except OSError:
        return False
    for line in lines:
        fields = line.split()
        if len(fields) > 3 and fields[1] == "00000000":
            try:
                if int(fields[3], 16) & 1:
                    return True
            except ValueError:
                continue
    return False


def connectivity_probe(url: str | None = None, timeout: float = PROBE_TIMEOUT_SECONDS) -> dict:
    """Read-only HTTPS reachability probe; reports no IP addresses or response body."""
    target = url or os.environ.get("INFINITYNET_PROBE_URL", DEFAULT_PROBE_URL)
    parsed = urllib.parse.urlsplit(target)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
            parsed.password or parsed.query or parsed.fragment):
        raise ValueError("Connectivity probe URL must be HTTPS without credentials, query or fragment.")
    started = time.monotonic()
    result = {
        "status": "offline",
        "dns_resolved": False,
        "https_reachable": False,
        "http_status": None,
        "latency_ms": None,
        "probe_host": parsed.hostname[:253],
    }
    try:
        socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
        result["dns_resolved"] = True
        request = urllib.request.Request(
            target, method="GET",
            headers={"Accept": "*/*", "User-Agent": "INFINITY-NET-Probe/" + AGENT_VERSION},
        )
        with urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context()) as response:
            result["http_status"] = int(response.status)
            response.read(1)  # Never retain or transmit the response body.
        result["https_reachable"] = True
        result["status"] = "online" if result["http_status"] == 204 else "unexpected_response"
    except urllib.error.HTTPError as exc:
        # An HTTP response proves DNS/TLS/HTTP reachability, but not a clean 204 check.
        result["http_status"] = int(exc.code)
        result["https_reachable"] = True
        result["status"] = "unexpected_response"
        try:
            exc.close()
        except OSError:
            pass
    except (OSError, urllib.error.URLError, TimeoutError, ssl.SSLError):
        pass
    result["latency_ms"] = round((time.monotonic() - started) * 1000, 1)
    return result


def collect_snapshot() -> dict:
    return {
        "agent_version": AGENT_VERSION,
        "platform": platform.system()[:64],
        "os_release": platform.release()[:64],
        "python_version": platform.python_version()[:32],
        "interfaces": interface_snapshot(),
        "default_route": has_default_route(),
        "connectivity": connectivity_probe(),
    }


def checkin(server: str, token: str, device_id: str, snapshot: dict) -> dict:
    parsed = urllib.parse.urlsplit(server)
    if parsed.scheme not in ("https", "http") or not parsed.hostname:
        raise ValueError("Server must be an absolute HTTPS URL.")
    if parsed.scheme != "https" and parsed.hostname not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("HTTP is allowed only for localhost; use HTTPS for remote servers.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Server URL must not contain credentials, query parameters or fragments.")
    base = server.rstrip("/")
    if not base.endswith("/api"):
        base += "/api"
    url = base + "/device/checkin"
    payload = json.dumps({"agent": snapshot}, separators=(",", ":")).encode("utf-8")
    request = urllib.request.Request(
        url, data=payload, method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                 "Accept": "application/json", "User-Agent": "INFINITY-NET-Agent/" + AGENT_VERSION},
    )
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=8, context=context) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise RuntimeError("Server response exceeded safety limit.")
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", "replace")
        retryable = exc.code in (408, 425, 429) or 500 <= exc.code <= 599
        raise CheckinError(f"Check-in rejected (HTTP {exc.code}): {detail}", retryable) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise CheckinError(f"Cannot reach INFINITY NET server: {reason}", True) from None


class CheckinError(RuntimeError):
    def __init__(self, message, retryable):
        super().__init__(message)
        self.retryable = retryable


def run_periodic(server, token, device_id, interval=60, retry_base=5,
                 max_backoff=300, stop_event=None, wait_fn=None,
                 random_fn=None, report=print):
    if not 15 <= interval <= 86400 or retry_base < 1 or max_backoff < retry_base:
        raise ValueError("Invalid interval or retry backoff bounds.")
    stop_event = stop_event or threading.Event()
    wait_fn = wait_fn or stop_event.wait
    random_fn = random_fn or random.random
    failures = 0
    while not stop_event.is_set():
        try:
            # Refresh telemetry on every cycle; never reuse stale connectivity status.
            snapshot = collect_snapshot()
            result = checkin(server, token, device_id, snapshot)
            failures = 0
            report("Check-in accepted: " + str(result.get("checked_in_at", "timestamp unavailable")))
            delay = interval
        except CheckinError as exc:
            if not exc.retryable:
                report("Non-retryable failure; stopping: " + str(exc))
                return 2
            failures += 1
            ceiling = min(max_backoff, retry_base * (2 ** min(failures - 1, 20)))
            delay = max(1, int(ceiling * (0.8 + 0.4 * random_fn())))
            report(f"Temporary failure ({exc}); retrying in {delay}s.")
        if wait_fn(delay):
            break
    report("Agent stopped.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="infinitynet agent", description="Read-only first-node agent")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("init", help="create this phone's local node identity")
    sub.add_parser("status", help="show safe local device and connectivity telemetry")
    send = sub.add_parser("checkin", help="send telemetry to an enrolled INFINITY NET server")
    send.add_argument("--server", required=True, help="server base URL; HTTPS required remotely")
    loop = sub.add_parser("run", help="periodic check-ins with retry and recovery")
    loop.add_argument("--server", required=True)
    loop.add_argument("--interval-seconds", type=int, default=60)
    loop.add_argument("--retry-base-seconds", type=int, default=5)
    loop.add_argument("--max-backoff-seconds", type=int, default=300)
    args = parser.parse_args(argv)
    try:
        node_id = load_or_create_node_id()
        if args.action == "init":
            print("Node identity created/loaded:", node_id)
            print("Register this exact device ID in the INFINITY NET admin API.")
            print("No device credential is stored by this agent.")
            return 0
        snapshot = collect_snapshot()
        if args.action == "status":
            print(json.dumps({"device_id": node_id, **snapshot}, indent=2))
            return 0
        token = os.environ.get("INFINITYNET_DEVICE_TOKEN", "")
        if not token:
            raise RuntimeError("Set INFINITYNET_DEVICE_TOKEN in this Termux session; never paste it into chat or commit it.")
        if args.action == "checkin":
            result = checkin(args.server, token, node_id, snapshot)
            print(json.dumps(result, indent=2))
            return 0
        return run_periodic(args.server, token, node_id, args.interval_seconds,
                            args.retry_base_seconds, args.max_backoff_seconds)
    except (OSError, ValueError, RuntimeError) as exc:
        print("INFINITY NET agent:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
