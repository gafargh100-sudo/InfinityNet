#!/usr/bin/env python3
"""INFINITY NET Stage 1: read-only network diagnostics.

Compatible with Python 3 on Termux/Linux. Makes no configuration changes.
"""
from __future__ import annotations

import platform
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request


def run_command(args: list[str], timeout: int = 4) -> str:
    if not shutil.which(args[0]):
        return "not available"
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, check=False
        )
        output = (result.stdout or result.stderr).strip()
        return output if output else f"(no output; exit {result.returncode})"
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"unavailable: {exc}"


def check_dns(host: str = "example.com") -> tuple[bool, str]:
    try:
        addresses = sorted({item[4][0] for item in socket.getaddrinfo(host, 443)})
        return True, ", ".join(addresses[:4])
    except socket.gaierror as exc:
        return False, str(exc)


def check_tcp(host: str = "1.1.1.1", port: int = 443) -> tuple[bool, str]:
    started = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=4):
            elapsed = (time.monotonic() - started) * 1000
        return True, f"connected in {elapsed:.0f} ms"
    except OSError as exc:
        return False, str(exc)


def check_https(url: str = "https://example.com/") -> tuple[bool, str]:
    request = urllib.request.Request(
        url, headers={"User-Agent": "INFINITY-NET-Diagnostics/0.1"}
    )
    try:
        with urllib.request.urlopen(request, timeout=6) as response:
            return True, f"HTTP {response.status}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, str(exc)


def report(label: str, result: tuple[bool, str]) -> None:
    ok, detail = result
    print(f"[{'PASS' if ok else 'FAIL'}] {label}: {detail}")


def main() -> None:
    print("INFINITY NET — Network Diagnostics 0.1")
    print("=" * 43)
    print(f"Platform: {platform.platform()}")
    print(f"Python:   {platform.python_version()}")

    print("\n[LOCAL NETWORK]")
    print("IP addresses / interfaces:")
    print(run_command(["ip", "-brief", "address"]))
    print("\nRoutes:")
    print(run_command(["ip", "route"]))

    print("\n[CONNECTIVITY TESTS]")
    report("DNS lookup (example.com)", check_dns())
    report("Outbound TCP (1.1.1.1:443)", check_tcp())
    report("HTTPS request (example.com)", check_https())

    print("\n[INTERPRETATION]")
    print("- Wi-Fi connected does not necessarily mean internet is available.")
    print("- DNS failure may indicate DNS or upstream connectivity problems.")
    print("- TCP/HTTPS failure may indicate no upstream, filtering, or a weak link.")
    print("- This tool is diagnostic only; it does not create or share internet.")
    print("\nINFINITY NET Stage 1 complete.")


if __name__ == "__main__":
    main()
