# INFINITY NET backend

A small Flask + SQLite management API for a controlled pilot.

## Security defaults

- Binds to `127.0.0.1:8080` by default.
- Requires an administrator password hash before startup.
- Admin and device credentials are random bearer tokens; only SHA-256 token digests are stored.
- Device credentials are shown once at enrollment.
- Customer records store only a display name and optional contact reference; avoid unnecessary personal data.
- Customer suspension is a backend check-in gate only, not Wi-Fi or gateway enforcement.
- Device check-ins are rate-limited per device (60 requests/minute by default; configurable with `INFINITYNET_DEVICE_CHECKINS_PER_MINUTE`).
- Router inspection is read-only and uses a fixed OpenWrt ubus command. The adapter capability contract is explicit; unsupported features fail closed.
- Bandwidth policies are stored and previewed only. They are not applied to a router.

Do not expose this development server directly to the public internet. Put it behind a properly configured HTTPS reverse proxy and firewall before remote administration.

## Configure

Use a secret manager or protected environment variables. Never commit secrets.

Generate an administrator password hash on a trusted machine with Python and Werkzeug:

```sh
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('REPLACE_WITH_A_LONG_UNIQUE_PASSWORD'))"
```

Set the printed hash as `INFINITYNET_ADMIN_PASSWORD_HASH`, and optionally set:

- `INFINITYNET_ADMIN_USER` (default: `admin`)
- `INFINITYNET_DB` (default: `data/infinitynet.sqlite3`)
- `INFINITYNET_BIND` (default: `127.0.0.1`)
- `INFINITYNET_PORT` (default: `8080`)

Install and run:

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
python backend/app.py
```

## OpenWrt read-only status

On the backend host, configure `OPENWRT_HOST`, `OPENWRT_USER`, and `OPENWRT_SSH_KEY`. Install the router's SSH host key in the backend user's known_hosts file first. Use a dedicated restricted SSH account/key where your OpenWrt setup supports it.

The adapter runs only `ubus call network.interface dump`. It does not write UCI settings, restart services, change firewall rules or shape traffic.

## API

- `GET /api/health` — public health check.
- `POST /api/login` — JSON username/password; returns admin bearer token.
- `GET/POST /api/customers` — list/create minimal customer account records.
- `PATCH /api/customers/<id>` — update display name, optional contact reference, or service status (`active`/`suspended`).
- `POST /api/devices/<id>/customer` — link a device to a customer, or send `{"customer_id": null}` to unassign.
- Customer suspension blocks linked device check-ins at this backend only. It does not disconnect Wi-Fi clients, change router rules, or enforce service suspension at the gateway.
- `GET/POST /api/devices` — admin device inventory/enrollment.
- `POST /api/devices/<id>/disable` — disable a device credential.
- `POST /api/devices/<id>/rotate-token` — replace an active device credential; the previous token is revoked immediately and the new token is shown once.
- `POST /api/device/checkin` — device bearer-token check-in; the Android first-node agent may include a strictly validated, minimal `agent` report.
- `GET /api/devices/<id>/report` — administrator-only latest device-reported agent telemetry; values are not independently verified.
- `POST /api/device/checkin` — device bearer-token check-in; limited per device to 60 requests/minute by default. Requires a JSON object and optionally accepts cumulative integer `rx_bytes` and `tx_bytes` counters; returns the assigned policy (if any). Counter resets establish a fresh baseline and never create negative usage.
- `POST /api/devices/<id>/policy` — assign an enabled policy with `{"policy_id": 1}`, or remove assignment with `{"policy_id": null}`. Assignment is recorded only; it does not shape traffic.
- `GET /api/usage` — admin usage summary and latest device-reported counter samples. These values are not router-verified and depend on the reporting device.
- `GET/POST /api/policies` — admin bandwidth policy inventory/create.
- `GET /api/policies/preview` — preview only; no router changes.
- `GET /api/router/capabilities` — authenticated OpenWrt adapter contract; currently only gateway interface status is declared supported.
- `GET /api/router/status` — read-only OpenWrt interface status; requires a pre-trusted SSH host key. Model/firmware identity is not yet detected.
- `GET /api/audit` — recent administrative events.

Example device check-in:

```sh
curl -H "Authorization: Bearer DEVICE_TOKEN" -X POST http://127.0.0.1:8080/api/device/checkin
```
