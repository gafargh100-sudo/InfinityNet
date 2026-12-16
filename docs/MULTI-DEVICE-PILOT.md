# INFINITY NET — Multi-device pilot plan

## Pilot objective

Validate a small private network serving a few consenting devices on an authorized upstream internet connection. This is not yet a public ISP launch.

## Prerequisites

- Written permission or subscription rights for the upstream connection and any onward sharing.
- A supported router/access point with current firmware and administrator access.
- A separate backend host or supported gateway computer; the GitHub repository is source code, not a running server.
- Stable power and a way to recover router configuration.
- A named pilot administrator and a documented support contact.

## Recommended first test size

Start with 3–5 devices owned by the pilot team. Increase only after stability, isolation and performance tests pass.

## Network layout

- WAN: upstream ISP connection.
- LAN: private client subnet.
- Management: administrator-only access, separated from client devices where hardware permits.
- Backend: reachable only from the management network during the initial pilot.

## Device identity

The backend issues a unique random device token at enrollment. Store it securely on the enrolled device; do not put it in Git, screenshots, public issue reports or chat logs. Disable a device credential immediately if a device is lost or compromised.

This application-level identity is not a substitute for Wi-Fi security. Use WPA2-AES or WPA3 with a strong network passphrase. For larger deployments, evaluate WPA-Enterprise/RADIUS and per-user credentials.

## Bandwidth management

The API currently stores policy intent only. Before enforcing limits, map policies to a tested OpenWrt SQM/CAKE configuration or another supported router mechanism. Test shaping on a staging router first, with rollback access. Never assume a per-device limit is active just because a policy appears in the dashboard.

## Acceptance checklist

- [ ] Router firmware current; admin password changed.
- [ ] WAN and LAN status verified.
- [ ] Client network isolated from router management.
- [ ] 3–5 test devices connect with permission.
- [ ] Internet works on each client.
- [ ] Disabled application device token is rejected.
- [ ] Bandwidth policy mapping is tested on staging equipment.
- [ ] Throughput and latency are measured with one and multiple clients.
- [ ] Router configuration backup and restore tested.
- [ ] Logs contain no passwords, bearer tokens or browsing contents.
- [ ] Outage and support process documented.
- [ ] Regulatory and contractual permission confirmed before offering service to the public.

## Stop conditions

Stop the pilot if the upstream provider does not permit the intended sharing, client devices can access management interfaces, credentials are exposed, router changes cannot be rolled back, or connectivity is unstable enough to affect users.
