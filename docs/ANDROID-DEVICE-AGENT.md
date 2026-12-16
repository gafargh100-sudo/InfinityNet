# Android first-node agent

## Scope (v0.1.0)

The Termux agent is a small, read-only Python process. It reports only:
- a random local node ID (not an IMEI, phone number, MAC address or advertising ID)
- operating-system family/release and Python version
- network interface names and coarse up/down state
- whether a default route appears in the local route table

The agent does not read or transmit browsing history, DNS queries, IP addresses, Wi-Fi passwords, contacts, location, packet contents or per-app traffic. The existing backend separately records the source IP of each check-in as `last_ip`; for a remote server this is the public source address visible to that server. It does not change routes, firewall rules, hotspot settings or VPN configuration. It is not a background daemon and sends nothing until the operator runs `checkin`.

## Install and inspect in Termux

```sh
cd ~/InfinityNet
git pull origin main
python -m infinitynet agent init
python -m infinitynet agent status
```

The identity is stored in `$HOME/.config/infinitynet/node.json` with restrictive permissions where supported. Back it up privately if you want to preserve this node identity. Do not publish that file.

## Enrolment

An administrator must first create a device using the existing authenticated API:
- `POST /api/devices`
- `device_id`: copy the exact ID printed by `agent init`
- `label`: e.g. `First Android node`

The API returns a one-time `device_token`. Store it securely. The agent deliberately does not persist this secret.

## Send a check-in

Use a trusted HTTPS deployment of the backend. In Termux, set the token only in the current shell session:

```sh
export INFINITYNET_DEVICE_TOKEN='PASTE_THE_ONE_TIME_TOKEN_HERE'
python -m infinitynet agent checkin --server https://YOUR-INFINITY-NET-HOST
unset INFINITYNET_DEVICE_TOKEN
```

Do not send the token in chat, screenshots, GitHub issues, shell history, or source files. The agent verifies TLS certificates using Python's default trust store. Remote plain HTTP is rejected; HTTP is permitted only for loopback development.

## Server visibility

Authenticated administrators can inspect the latest report at:
`GET /api/devices/<device_id>/report`.

Reports are device-reported telemetry, not independently verified network measurements. The backend's existing check-in rate limit applies.

## Limitations

This first version does not run continuously, survive reboot, enforce network policies, route traffic, provide internet service, or turn the phone into an ISP. Android's app sandbox does not grant ordinary Termux processes control over system-wide routing or firewall policy. A later always-on service would need explicit Android lifecycle design and user-visible consent.
