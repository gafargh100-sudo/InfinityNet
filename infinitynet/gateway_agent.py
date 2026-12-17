"""Physical gateway enrollment and heartbeat client.

This agent reports a small allowlist of host telemetry. It never changes router
configuration, firewall rules, routes, Wi-Fi settings, or traffic policies.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

AGENT_VERSION = "0.1.0"
MAX_RESPONSE_BYTES = 16384
DEFAULT_INTERVAL = 60


def config_dir() -> Path:
    override = os.environ.get("INFINITYNET_GATEWAY_HOME")
    return Path(override).expanduser() if override else Path.home() / ".config" / "infinitynet"


def credential_path() -> Path:
    return config_dir() / "gateway.json"


def _server_url(server: str, endpoint: str) -> str:
    parsed = urllib.parse.urlsplit(server)
    if (parsed.scheme not in ("https", "http") or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise ValueError("Server must be an absolute HTTPS URL without credentials or query parameters.")
    if parsed.scheme != "https" and parsed.hostname not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("HTTP is allowed only for localhost; use HTTPS for remote gateways.")
    base = server.rstrip("/")
    if not base.endswith("/api"):
        base += "/api"
    return base + endpoint


def _post_json(url: str, payload: dict, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json", "Accept": "application/json",
               "User-Agent": "INFINITY-NET-Gateway/" + AGENT_VERSION}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=8, context=ssl.create_default_context()) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise GatewayAgentError("Server response exceeded safety limit.", retryable=False)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise GatewayAgentError("Server returned an invalid response.", retryable=False)
            return data
    except urllib.error.HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", "replace")
        retryable = exc.code in (408, 425, 429) or 500 <= exc.code <= 599
        raise GatewayAgentError(f"Gateway API rejected request (HTTP {exc.code}): {detail}",
                                retryable=retryable) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise GatewayAgentError(f"Cannot reach INFINITY NET: {reason}", retryable=True) from None


class GatewayAgentError(RuntimeError):
    def __init__(self, message: str, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


def save_credentials(server: str, gateway_id: str, gateway_token: str) -> Path:
    if not gateway_id or len(gateway_id) > 64 or not gateway_token or len(gateway_token) > 256:
        raise ValueError("Gateway credentials are invalid.")
    directory = config_dir()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        directory.chmod(0o700)
    except OSError:
        pass
    target = credential_path()
    if target.exists():
        raise FileExistsError(f"Gateway credentials already exist at {target}; refusing to overwrite them.")
    temp = target.with_suffix(".tmp")
    fd = os.open(str(temp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"server": server.rstrip("/"), "gateway_id": gateway_id,
                       "gateway_token": gateway_token}, stream)
            stream.write("\\n")
        os.replace(temp, target)
        try:
            target.chmod(0o600)
        except OSError:
            pass
    except Exception:
        try:
            temp.unlink()
        except OSError:
            pass
        raise
    return target


def load_credentials() -> dict:
    path = credential_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Cannot read gateway credentials at {path}: {exc}") from None
    if (not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key]
            for key in ("server", "gateway_id", "gateway_token"))):
        raise RuntimeError(f"Gateway credentials are invalid: {path}")
    return data


def enroll(server: str, gateway_id: str, enrollment_token: str) -> dict:
    if not isinstance(enrollment_token, str) or len(enrollment_token) < 32:
        raise ValueError("Enrollment token must be supplied securely and contain at least 32 characters.")
    url = _server_url(server, "/gateways/enroll")
    result = _post_json(url, {"gateway_id": gateway_id, "enrollment_token": enrollment_token,
                              "agent_version": AGENT_VERSION, "platform": platform.system()[:80],
                              "firmware": platform.release()[:80]})
    gateway_token = result.get("gateway_token")
    returned_id = result.get("gateway_id")
    if result.get("status") != "active" or returned_id != gateway_id or not isinstance(gateway_token, str):
        raise GatewayAgentError("Enrollment response did not contain valid gateway credentials.",
                                retryable=False)
    path = save_credentials(server, gateway_id, gateway_token)
    return {"gateway_id": gateway_id, "credential_file": str(path),
            "status": "enrolled", "credential_storage": "local file mode 0600"}


def interface_names() -> list[str]:
    root = Path("/sys/class/net")
    try:
        names = sorted(p.name for p in root.iterdir() if p.is_dir())
    except OSError:
        names = []
    return [name[:32] for name in names[:16]]


def collect_heartbeat() -> dict:
    uptime = None
    try:
        uptime = int(float(Path("/proc/uptime").read_text(encoding="ascii").split()[0]))
    except (OSError, ValueError, IndexError):
        pass
    report = {"agent_version": AGENT_VERSION, "platform": platform.system()[:80],
              "firmware": platform.release()[:80], "interfaces": interface_names()}
    if uptime is not None and uptime >= 0:
        report["uptime_seconds"] = uptime
    return report


def heartbeat(credentials: dict, report: dict | None = None) -> dict:
    url = _server_url(credentials["server"], "/gateway/heartbeat")
    return _post_json(url, report if report is not None else collect_heartbeat(),
                      token=credentials["gateway_token"])


def run_periodic(interval: int = DEFAULT_INTERVAL, wait_fn=None, random_fn=None,
                 report=print, stop_fn=None) -> int:
    if not 15 <= interval <= 86400:
        raise ValueError("Heartbeat interval must be between 15 and 86400 seconds.")
    wait_fn = wait_fn or time.sleep
    random_fn = random_fn or random.random
    stop_fn = stop_fn or (lambda: False)
    credentials = load_credentials()
    failures = 0
    while not stop_fn():
        try:
            result = heartbeat(credentials)
            failures = 0
            report("Gateway heartbeat accepted: " + str(result.get("checked_in_at", "timestamp unavailable")))
            delay = interval
        except GatewayAgentError as exc:
            if not exc.retryable:
                report("Non-retryable gateway failure; stopping: " + str(exc))
                return 2
            failures += 1
            ceiling = min(300, 5 * (2 ** min(failures - 1, 6)))
            delay = max(1, int(ceiling * (0.8 + 0.4 * random_fn())))
            report(f"Temporary gateway failure ({exc}); retrying in {delay}s.")
        if stop_fn():
            break
        wait_fn(delay)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="infinitynet gateway-agent",
                                     description="Secure physical gateway enrollment and heartbeat client")
    sub = parser.add_subparsers(dest="action", required=True)
    setup = sub.add_parser("enroll", help="exchange a one-time enrollment token")
    setup.add_argument("--server", required=True)
    setup.add_argument("--gateway-id", default=os.environ.get("INFINITYNET_GATEWAY_ID"))
    status = sub.add_parser("status", help="show local gateway identity without revealing its credential")
    run = sub.add_parser("run", help="send periodic authenticated gateway heartbeats")
    run.add_argument("--interval-seconds", type=int, default=DEFAULT_INTERVAL)
    args = parser.parse_args(argv)
    try:
        if args.action == "enroll":
            token = os.environ.get("INFINITYNET_GATEWAY_ENROLLMENT_TOKEN", "")
            if not args.gateway_id:
                raise ValueError("Set INFINITYNET_GATEWAY_ID; do not pass enrollment tokens on the command line.")
            result = enroll(args.server, args.gateway_id, token)
            print(json.dumps(result, indent=2))
            return 0
        if args.action == "status":
            credentials = load_credentials()
            print(json.dumps({"gateway_id": credentials["gateway_id"],
                              "server": credentials["server"],
                              "credential_file": str(credential_path()),
                              "credential_permissions": oct(credential_path().stat().st_mode & 0o777)},
                             indent=2))
            return 0
        return run_periodic(args.interval_seconds)
    except (OSError, ValueError, RuntimeError) as exc:
        print("INFINITY NET gateway agent:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
