# INFINITY NET — Independent Connectivity Strategy

## Mission

Build INFINITY NET into an independently operated connectivity platform, beginning with the existing Samsung Android node and progressing toward physical gateways, wireless access infrastructure, backhaul, and eventually a regulated public communications service.

The objective is real network capability. A dashboard, policy record, or successful agent check-in is not proof that traffic is being routed or controlled.

## Operating principles

- Build and verify one layer at a time.
- Keep the control plane (identity, management, telemetry) separate from the data plane (packet forwarding and enforcement).
- Use only networks, devices, spectrum, and infrastructure we own or are explicitly authorized to operate.
- Do not describe a phone hotspot, local prototype, or simulated policy as an independent ISP or live gateway.
- Minimize collection of personal data; collect only what is required for network operation and security.
- Prefer open standards, auditable implementations, reproducible tests, and affordable hardware.
- Preserve safe recovery and rollback paths before changing gateway configuration.

## Expansion stages

### Stage 1 — Samsung as the first development node

Build and verify:
- Secure node identity, enrollment, credential rotation, revocation, and authenticated heartbeat.
- Reliable agent lifecycle on Android/Termux, with clear health and failure reporting.
- Network-interface and default-route observations that are supported by Android.
- Connectivity checks to explicitly configured, authorized endpoints.
- Per-interface byte counters where Android exposes reliable counters, with clear distinction between device totals and per-client usage.
- Tests for unavailable permissions, missing interfaces, offline operation, retries, and credential failures.

Limits:
- Android is not a cellular base station or general-purpose router.
- A hotspot can share an existing upstream connection; it does not create an independent internet backhaul.
- Android restrictions may prevent reliable packet forwarding, interface control, or persistent background operation.

Exit gate: repeatable, authenticated node operation with measured and documented connectivity, without overstating Android capabilities.

### Stage 2 — Phone-based private network experiments

- Use Android hotspot only where supported by the device and carrier settings.
- Connect an authorized second device and verify local reachability and upstream connectivity separately.
- Determine what can be observed from the phone without root or invasive permissions.
- Document limitations before considering rooted or custom-firmware experiments.

Exit gate: a repeatable, authorized small-network test with measured results and a recovery plan.

### Stage 3 — First managed physical gateway

- Select compatible, affordable router hardware only after identifying the exact model and firmware.
- Back up configuration and establish physical recovery before any changes.
- Start with read-only discovery and status collection.
- Add controlled configuration and enforcement only after tests, explicit authorization, and rollback are available.
- Verify DHCP, routing, firewalling, Wi-Fi isolation, DNS behavior, and traffic shaping on real hardware.

Exit gate: independently reproduced gateway deployment with demonstrated forwarding and enforcement—not just API responses.

### Stage 4 — Multi-site access network

- Connect multiple managed gateways and access points over authorized links.
- Design addressing, routing, secure management, monitoring, fault recovery, capacity planning, and customer isolation.
- Evaluate fibre, licensed wireless, satellite, and wholesale upstream options for backhaul.
- Measure availability, latency, throughput, packet loss, and operating costs.

Exit gate: a limited pilot with real users, measured service quality, support processes, and rollback.

### Stage 5 — Public connectivity provider

- Determine the applicable Nigerian Communications Commission licensing, spectrum, interconnection, consumer-protection, and other regulatory requirements before offering public service.
- Evaluate whether to begin through wholesale connectivity or an MVNO/other partnership, versus building additional access infrastructure.
- Expand only when financing, permissions, security, support, and capacity are sustainable.

Exit gate: all required authorizations and operational controls are in place for the specific service being offered.

## Current implementation boundary

The existing InfinityNet backend, SQLite database, authenticated Samsung agent, and read-only OpenWrt adapter are a development foundation. They do not yet provide independent backhaul, cellular service, public internet access, or verified live gateway enforcement.

## Immediate engineering priority

Continue from the Samsung node: implement and test truthful network observations and connectivity measurement, then use those results to plan a small private-network experiment. Do not add claims of routing, bandwidth enforcement, or independent internet access until demonstrated on real hardware.
