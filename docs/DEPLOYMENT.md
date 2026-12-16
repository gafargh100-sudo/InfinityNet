# INFINITY NET backend deployment foundation

This repository includes a production WSGI entry point, a non-root Docker image, persistent Docker Compose storage, device credential lifecycle controls, and server-derived heartbeat monitoring. This is a deployment foundation, not a claim that a public service has already been deployed.

## Required configuration

Copy the example environment file on the deployment host:

```sh
cp .env.example .env
```

Set these values in `.env` or the hosting provider's protected secret/environment settings:

- `INFINITYNET_ADMIN_PASSWORD_HASH`: Werkzeug password hash for a long, unique administrator password.
- `INFINITYNET_ADMIN_USER`: administrator username (defaults to `admin`).
- `INFINITYNET_DB`: persistent database path; Compose sets `/data/infinitynet.sqlite3`.
- `INFINITYNET_HEARTBEAT_TIMEOUT_SECONDS`: online threshold in seconds (default 180; bounded 30–86400).

Generate a password hash on a trusted machine, then place the resulting hash in the server's `.env` file:

```sh
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('USE-A-LONG-UNIQUE-PASSWORD'))"
```

Never commit the populated `.env`, administrator passwords or hashes, device tokens, or SSH keys. Never put runtime credentials in GitHub Actions logs.

## Recommended Docker Compose deployment

```sh
cp .env.example .env
# Edit .env and replace the password-hash placeholder before starting.
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 infinitynet-api
```

Compose binds the API to `127.0.0.1:8080` on the host, uses a persistent named volume for SQLite, runs as a non-root user, drops Linux capabilities, and enables a read-only container filesystem. Put a trusted HTTPS reverse proxy in front of this loopback-only service. Do not expose Gunicorn directly to the public internet.

The named volume is essential: without persistent storage, SQLite records and device credentials can be lost when a container is replaced. Back up the volume regularly and test restoration. The deployment starts with one Gunicorn worker for SQLite; scale only after moving state to a shared production database and reviewing concurrency.

## Device enrollment, revocation and heartbeat

- `POST /api/devices` enrolls a node; the random device token is returned once.
- `POST /api/devices/<device_id>/rotate-token` replaces its credential and immediately invalidates the previous token.
- `POST /api/devices/<device_id>/revoke` permanently revokes the current credential. Re-enrollment requires a new device ID; the old record remains for audit.
- `GET /api/devices/heartbeat` returns admin-only heartbeat states.

Heartbeat is refreshed only after a successful authenticated `POST /api/device/checkin`. A failed schema check or rejected credential does not count. State is derived from server receipt time:

- `online`: within the configured threshold.
- `stale`: older than the threshold but within three times that threshold.
- `offline`: no valid check-in or older than three times the threshold.
- `revoked` / `disabled`: credential is not active.

The source IP is observed by the backend from the incoming connection; it is not collected by the Android agent. Online means the node reached this API recently. It does not prove that the node has general internet service, that a gateway is healthy, or that traffic policies are enforced.

## Verification and deployment status

GitHub Actions runs the Python, API, and lifecycle test suites and builds the production container image. It does not publish or deploy the service. A hosting target, persistent volume, domain/TLS configuration, and protected environment secrets must be configured before production traffic is enabled.
