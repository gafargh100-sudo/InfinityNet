# Router integration: OpenWrt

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

The backend does not yet modify OpenWrt UCI settings, add firewall rules, create Wi-Fi networks, configure DHCP, or apply traffic shaping. Do not treat the policy preview as an active limit.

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

Implement a narrowly scoped configuration adapter for a known router model/version, with a dry-run diff and explicit apply/rollback. Keep read-only status as the default.
