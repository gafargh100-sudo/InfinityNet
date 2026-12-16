# Router integration: OpenWrt

## Adapter contract (implemented; lab-stage only)

The backend exposes an authenticated `GET /api/router/capabilities` contract for the OpenWrt SSH adapter. It identifies the adapter as `openwrt-ssh-readonly` version `1.0.0`, declares only `network.interface.status` as supported, and explicitly lists unsupported gateway capabilities. Model and firmware remain `not-detected` until a real device supplies verified identity data.

The status adapter validates its SSH destination fields, requires strict host-key checking, uses a fixed command, applies an eight-second timeout and a 64 KiB response limit, and does not return raw SSH error output. Unsupported capabilities remain unavailable; no API request can supply a shell command.

This is an adapter contract and mocked test coverage, not proof of a connection to physical OpenWrt hardware.

## Current implementation

The backend has an optional read-only adapter that connects over SSH and runs this fixed command:

```sh
ubus call network.interface dump
```

The adapter requires a pre-trusted SSH host key and a private key stored on the backend host. It does not accept shell commands from HTTP requests.

## Required environment

- `OPENWRT_HOST`: router management address reachable from the backend.
- `OPENWRT_USER`: SSH user (default `root`).
- `OPENWRT_SSH_KEY`: private key path on the backend host.

Never commit SSH private keys, router passwords, known_hosts contents or live network addresses to this repository.

## What is not implemented

The backend does not modify OpenWrt UCI settings, add firewall rules, create Wi-Fi networks, configure DHCP, identify individual clients, account for per-client usage, or apply traffic shaping. Do not treat the policy preview as an active limit.

## Bandwidth-control direction

For an OpenWrt pilot, evaluate SQM with CAKE for WAN queue management and fairness. Per-client rate enforcement requires a deliberate design based on the router's supported interfaces and traffic classification. A simple WAN-wide SQM setting is not the same as an individual device quota.

Before implementing writes:

1. Identify exact router model, OpenWrt version and supported packages.
2. Back up configuration and confirm physical/recovery access.
3. Design management/client network separation.
4. Test changes on a spare/staging router.
5. Add an explicit administrator approval step, validation and rollback.
6. Log configuration changes without recording secrets.

## Future integration milestone

After a real lab router is available, verify model/firmware identity and expand read-only telemetry with hardware-backed tests. Only then design a narrowly scoped configuration adapter with a dry-run diff, explicit approval, backup, apply, health verification and rollback. Keep read-only status as the default.
