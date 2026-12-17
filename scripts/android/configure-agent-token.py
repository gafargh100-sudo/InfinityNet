#!/usr/bin/env python3
"""Rotate and securely save the Samsung node's device token for Termux:Boot."""
import getpass
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEVICE_ID = "android-9f6d4b3903fd4f5eaa8e546555da7d02"
CONFIG_DIR = Path.home() / ".config" / "infinitynet"


def post(base, path, payload, token=None):
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(base.rstrip("/") + path, data=json.dumps(payload).encode(), headers=headers)
    with urlopen(request, timeout=10) as response:
        raw = response.read(16385)
    if len(raw) > 16384:
        raise RuntimeError("Server response exceeded safety limit.")
    return json.loads(raw.decode("utf-8"))


def main():
    base = input("INFINITY NET server URL [http://127.0.0.1:8080]: ").strip()
    if not base:
        base = "http://127.0.0.1:8080"
    parsed = urlsplit(base)
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Enter a clean absolute server URL without credentials, query or fragment.")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "::1", "localhost")):
        raise ValueError("Remote servers must use HTTPS; HTTP is allowed only for localhost.")
    password = getpass.getpass("INFINITY NET admin password: ")
    login = post(base, "/api/login", {"username": "admin", "password": password})
    rotated = post(base, f"/api/devices/{DEVICE_ID}/rotate-token", {}, login["token"])
    token = rotated.get("device_token")
    if not isinstance(token, str) or not token:
        raise RuntimeError("Token rotation response did not contain device_token.")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)
    token_path = CONFIG_DIR / "device-token"
    fd, temp_name = tempfile.mkstemp(prefix=".device-token-", dir=str(CONFIG_DIR))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(token + "\n")
        os.replace(temp_name, token_path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    server_path = CONFIG_DIR / "server-url"
    fd, temp_name = tempfile.mkstemp(prefix=".server-url-", dir=str(CONFIG_DIR))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(base.rstrip("/") + "\n")
        os.replace(temp_name, server_path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    print("Device credential rotated and saved with file permissions 0600.")
    print("Token value was not displayed.")
    print("Configured server:", base.rstrip("/"))
    print("Node identity retained:", DEVICE_ID)


if __name__ == "__main__":
    try:
        main()
    except (HTTPError, URLError, OSError, KeyError, ValueError, RuntimeError) as exc:
        print("Configuration failed:", exc, file=sys.stderr)
        sys.exit(1)
