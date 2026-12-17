# INFINITY NET — Architecture

## Target network

```text
Internet service provider / authorized upstream
                    |
              WAN connection
                    |
             Gateway router
       (routing, firewall, DHCP)
                    |
          Managed access point(s)
                    |
       Phones / laptops / tablets
                    |
       Optional captive portal and
       account / usage management
```

## Stage 1 — Phone diagnostics
The Android phone runs a read-only Python tool in Termux. It observes available interfaces and routes, tests DNS, attempts a TCP connection to a public endpoint, and checks HTTPS. It does not act as a router or create an upstream connection.

## Stage 2 — Local network prototype
Use an existing router and an authorized internet connection. Validate:
- WAN connectivity
- LAN addressing and DHCP
- client isolation and firewall defaults
- secure router administration
- coverage and throughput

## Stage 3 — Managed gateway data plane
The first Linux gateway data plane now implements IPv4 forwarding, a dedicated nftables LAN/WAN forwarding policy, source NAT and dnsmasq DNS forwarding on a dedicated Debian/Ubuntu-style Linux gateway. It validates the existing WAN route and LAN interface address and has a systemd unit for reapplication at boot. It does not yet configure the LAN address, WAN uplink, Wi-Fi, DHCP, IPv6, customer authentication or usage accounting.

See [Linux gateway data plane](LINUX-GATEWAY-DATAPLANE.md). Prove the data plane using a separate client and the [real connectivity experiment](CONNECTIVITY-PROOF.md) before extending the feature set.

## Stage 4 — Multi-user service
A production service needs a documented upstream contract, support process, privacy controls, abuse handling, capacity planning, and all applicable Nigerian regulatory approvals.

## Global target architecture (future state)

The initial Flask/SQLite service is a controlled prototype, not the final carrier-scale architecture. The system should evolve through explicit boundaries:

```text
                    INFINITY NET OPERATIONS
          Identity / API / Admin / Customer support
                           |
              Regional control-plane services
          Inventory / Provisioning / Policy / Audit
                           |
             Secure, authenticated management APIs
                           |
       +-------------------+--------------------+
       |                   |                    |
   Region A             Region B             Region C
   gateways             gateways             gateways
       |                   |                    |
   access nodes         access nodes         access nodes
       |                   |                    |
   customer devices     customer devices     customer devices

     Independent upstream providers / peering / transit
                 connect at network edge sites
```

### Architecture principles

- **Separate control plane from data plane.** Customer records and policy intent belong in the control plane; packet forwarding and enforcement happen on gateways and network devices.
- **Regional fault boundaries.** A regional outage should not automatically disable unrelated regions. Design for local operation during control-plane interruptions.
- **Desired state versus observed state.** Store intended configuration separately from device-reported state. Show drift and last successful reconciliation time.
- **Verified adapters.** Each gateway adapter declares supported vendor/model/firmware, capabilities, read/write scope, version, and test evidence. Unsupported capabilities must fail closed.
- **Safe configuration rollout.** Validate, back up, stage, apply, verify, and automatically roll back on failed health checks. Require explicit authorization for production changes.
- **Telemetry with provenance.** Label each metric as device-reported, gateway-observed, or independently measured. Track timestamps, freshness, and confidence.
- **Resilience by design.** Plan redundant power, links, upstreams, gateways, DNS, monitoring, backups, and tested disaster recovery as deployments grow.
- **Scale only when justified.** Keep the first pilot simple. Introduce distributed databases, message queues, regional control planes, and orchestration only when load, availability, and operational evidence require them.

### Production evidence required

Before describing a service as production-ready, collect real measurements for availability, latency, packet loss, throughput, coverage, failover time, recovery time, security controls, and support response. Define service-level objectives from measured pilot data; do not invent guarantees.

## Design constraints
- A phone's Wi-Fi radio is not an internet source by itself.
- Wi-Fi client mode and hotspot/repeater behavior depend on device firmware.
- Do not expose router administration interfaces to the public internet.
- Do not store plaintext passwords.
- Separate management traffic from customer traffic.
