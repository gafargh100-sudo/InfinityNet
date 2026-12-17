# INFINITY NET backend

A Flask + SQLite management API for a controlled pilot, with a production WSGI/container foundation.

## Security defaults

- Local development binds to `127.0.0.1:8080`; do not expose Flask's development server publicly.
- Production uses Gunicorn through `backend.wsgi:app` and requires an administrator password hash plus an explicit persistent database path.
- The container runs as a non-root user and stores SQLite data under the mounted `/data` volume.
- Admin and device credentials are random bearer tokens; only SHA-256 token digests are stored.
- Device credentials are shown once at enrollment.
- Device check-ins are rate-limited per device (60 requests/minute by default; configurable with `INFINITYNET_DEVICE_CHECKINS_PER_MINUTE`).
- Successful authenticated check-ins update a separate heartbeat record; malformed or rejected requests do not count.
- Physical gateways have a separate one-time enrollment flow, dedicated bearer credentials, heartbeat rate limits, administrative monitoring and immediate credential revocation.
- Router inspection is read-only. Bandwidth policies are stored and previewed only; they are not applied to a router.

Do not expose Gunicorn directly to the public internet. Terminate HTTPS at a trusted reverse proxy or hosting platform, restrict the application port to that proxy, and use persistent storage with tested backups.

## Production configuration

Required:
- `INFINITYNET_ADMIN_PASSWORD_HASH`: Werkzeug password hash.
- `INFINITYNET_DB`: persistent database path, such as `/data/infinitynet.sqlite3`.

Optional:
- `INFINITYNET_ADMIN_USER` (default: `admin`)
- `INFINITYNET_TOKEN_TTL_HOURS` (default: `12`)
- `INFINITYNET_DEVICE_CHECKINS_PER_MINUTE` (default: `60`)
- `INFINITYNET_HEARTBEAT_TIMEOUT_SECONDS` (default: `180`; online threshold)
- `INFINITYNET_BIND` / `INFINITYNET_PORT` (development server only)

Generate a password hash on a trusted machine:

```sh
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('REPLACE_WITH_A_LONG_UNIQUE_PASSWORD'))"
```

Never commit passwords, hashes, device tokens, SSH keys, or `.env` files.

## Local development

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
export INFINITYNET_ADMIN_PASSWORD_HASH='YOUR_GENERATED_HASH'
export INFINITYNET_DB="$PWD/data/infinitynet.sqlite3"
gunicorn --bind 127.0.0.1:8080 backend.wsgi:app
```

The WSGI entry point initializes the database and lifecycle routes. The development-only Flask runner does not load the lifecycle blueprint.

## Container

See [production deployment guide](../docs/DEPLOYMENT.md).

```sh
docker build -f backend/Dockerfile -t infinitynet-backend .
docker run --rm -p 8080:8080 \
  -e INFINITYNET_ADMIN_PASSWORD_HASH="$INFINITYNET_ADMIN_PASSWORD_HASH" \
  -e INFINITYNET_DB=/data/infinitynet.sqlite3 \
  -v infinitynet-data:/data infinitynet-backend
```

## API

- `GET /api/health` — public health check.
- `POST /api/login`, `POST /api/logout` — administrator session tokens.
- `GET/POST /api/customers`, `PATCH /api/customers/<id>` — minimal customer records.
- `GET/POST /api/devices` — device inventory and one-time enrollment.
- `POST /api/devices/<id>/rotate-token` — replace a device credential; old token immediately stops working.
- `POST /api/devices/<id>/disable` — disable a device.
- `POST /api/devices/<id>/revoke` — revoke a device credential; re-enrollment requires a new device ID.
- `GET /api/devices/heartbeat` — administrator-only online/stale/offline/revoked view based only on successful authenticated check-ins.
- `POST /api/device/checkin` — device-authenticated check-in with optional validated minimal agent report and cumulative byte counters.
- `GET /api/devices/<id>/report` — administrator-only latest device-reported telemetry; not independently verified.
- `GET/POST /api/policies`, `GET /api/policies/preview` — bandwidth policy records and preview only.
- `GET /api/router/capabilities`, `GET /api/router/status` — read-only OpenWrt adapter contract/status.
- `GET /api/audit` — recent administrative events.

Heartbeat `online` means the device reached this API within the configured threshold. It does not prove general internet access, router health, Wi-Fi provisioning, or traffic enforcement. The backend observes the source IP from the incoming connection; the Android agent does not read or transmit it.

## Physical gateway lifecycle

Gateway lifecycle is separate from the Samsung Android device agent:

1. An administrator creates an enrollment with `POST /api/gateways` and `{"label":"Lab gateway"}`. The gateway ID and one-time enrollment token are returned once.
2. The gateway activates with `POST /api/gateways/enroll`, sending its ID and enrollment token. The server consumes the enrollment token and returns a new gateway bearer credential once; only its SHA-256 digest is retained.
3. The gateway sends validated telemetry to `POST /api/gateway/heartbeat` with `Authorization: Bearer <gateway-token>`.
4. Administrators inspect `GET /api/gateways` and revoke with `POST /api/gateways/<gateway_id>/revoke`.

Optional gateway settings:
- `INFINITYNET_GATEWAY_ENROLLMENT_TTL_MINUTES` (default: `30`, bounded to 5–1440)
- `INFINITYNET_GATEWAY_CHECKINS_PER_MINUTE` (default: `60`)
- `INFINITYNET_GATEWAY_HEARTBEAT_TIMEOUT_SECONDS` (default: `180`, bounded to 30–86400)

Enrollment and permanent credentials must be provisioned over a trusted local channel and never committed or logged. Require HTTPS for remote gateway connections. An `online` heartbeat proves only that the gateway authenticated to the control plane recently; it does not prove WAN health, packet forwarding, client access, firewall state or traffic enforcement. See [router integration](../docs/ROUTER-INTEGRATION.md).

Gateway lifecycle tests run with `python -m unittest discover -s tests -v` and the GitHub Actions workflow.
