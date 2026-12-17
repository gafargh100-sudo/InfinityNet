#!/usr/bin/env python3
"""Create a private Termux boot configuration for the local INFINITY NET backend."""
import getpass
import os
import shlex
import tempfile
from pathlib import Path
from werkzeug.security import generate_password_hash

HOME = Path.home()
CONFIG = HOME / ".config" / "infinitynet"


def atomic_private_write(path: Path, content: str):
    fd, temp = tempfile.mkstemp(prefix="." + path.name + "-", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
        os.replace(temp, path)
    except Exception:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def main():
    CONFIG.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG, 0o700)
    print("This saves backend startup settings locally; no password is sent anywhere.")
    password = getpass.getpass("Choose/confirm the INFINITY NET admin password: ")
    if len(password) < 12:
        raise SystemExit("Use an admin password with at least 12 characters.")
    confirm = getpass.getpass("Enter it again: ")
    if password != confirm:
        raise SystemExit("Passwords did not match.")
    password_hash = generate_password_hash(password)
    db_path = HOME / "infinitynet-data" / "infinitynet.sqlite3"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(db_path.parent, 0o700)
    values = {
        "INFINITYNET_ADMIN_USER": "admin",
        "INFINITYNET_ADMIN_PASSWORD_HASH": password_hash,
        "INFINITYNET_DB": str(db_path),
    }
    content = "".join(f"export {key}={shlex.quote(value)}\n" for key, value in values.items())
    atomic_private_write(CONFIG / "server.env", content)
    print("Private backend startup configuration saved:", CONFIG / "server.env")
    print("Database path:", db_path)
    print("File permissions: 0600; config directory: 0700")
    print("Use the same admin password for future dashboard/API login.")


if __name__ == "__main__":
    main()
