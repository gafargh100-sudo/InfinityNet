# INFINITY NET backend deployment foundation

This repository now includes a production WSGI entry point and a non-root Docker image. This is a deployment foundation, not a claim that a public service has already been deployed.

## Required configuration

Set these values in the hosting provider's secret/environment settings:

- `INFINITYNET_ADMIN_PASSWORD_HASH`: Werkzeug password hash for a long, unique administrator password.
- `INFINITYNET_ADMIN_USER`: administrator username (defaults to `admin`).
- `INFINITYNET_DB`: database path on a persistent writable volume (container default: `/data/infinitynet.sqlite3`).
- `INFINITYNET_HEARTBEAT_TIMEOUT_SECONDS`: online threshold in seconds (default 180; bounded 30–86400).

Generate a password hash on a trusted machine:

```sh
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('USE-A-LONG-UNIQUE-PASSWORD'))"
```

Do not commit the password, password hash, device tokens, SSH keys, or `.env` files. Never put runtime credentials in GitHub Actions logs.

## Container deployment

Build and test locally:

```sh
docker build -f backend/Dockerfile -t infinitynet-backend .
docker run --rm -p 8080:8080 \
  -e INFINITYNET_ADMIN_USER=admin \
  -e INFINITYNET_ADMIN_PASSWORD_HASH="$INFINITYNET_ADMIN_PASSWORD_HASH" \
  -e INFINITYNET_DB=/data/infinitynet.sqlite3 \
  -v infinitynet-data:/data \
  infinitynet-backend
```

The named volume is essential: without persistent storage, SQLite records and device credentials can be lost when a container is replaced. Back up the volume regularly and test restoration. Start with one application worker for SQLite; scale only after moving state to a shared production database and reviewing concurrency.

Terminate public HTTPS at a trusted reverse proxy or hosting platform, restrict direct access to the container port, and forward requests only from that proxy. Do not expose Gunicorn directly to the public internet. Configure trusted proxy handling only when the exact proxy topology is known.

## Device enrollment, revocation and heartbeat

- `POST /api/devices` enrolls a node; the random device token is returned once.
- `POST /api/devices/<device_id>/rotate-token` replaces its credential.
- `POST /api/devices/<device_id>/revoke` permanently revokes the current credential. Re-enrollment requires a new device ID; the old record remains for audit.
- `GET /api/devices/heartbeat` returns admin-only heartbeat states.

Heartbeat is refreshed only after a successful authenticated `POST /api/device/checkin`. A failed schema check or rejected credential does not count. State is derived from server receipt time:

- `online`: within the configured threshold.
- `stale`: older than the threshold but within three times that threshold.
- `offline`: no valid check-in or older than three times the threshold.
- `revoked` / `disabled`: credential is not active.

The source IP is observed by the backend from the incoming connection; it is not collected by the Android agent. Online means the node reached this API recently. It does not prove that the node has general internet service, that a gateway is healthy, or that traffic policies are enforced.

## Deployment status

GitHub Actions verifies Python tests and builds the container image. It does not publish or deploy the service. A hosting target, persistent volume, domain/TLS configuration, and protected environment secrets must be configured before production traffic is enabled.
