# INFINITYNET — Physical Network Infrastructure Design

**Status:** Design baseline (not deployed)  
**Version:** 1.0  
**Initial site:** Founder’s home, Mararaba, Nasarawa State  
**Budget constraint:** Zero-budget design and simulation phase; no purchases or subscriptions authorized.

## 1. Purpose

Define a hardware-independent physical and logical network architecture for INFINITYNET. The objective is to build and control INFINITYNET's own local, access, management, security, and operations infrastructure, beginning with a home laboratory and leaving a clear path to a fixed-wireless access network and later fibre expansion.

This document is a design, not evidence that any physical network, upstream connection, public service, or ISP operation is active.

## 2. Non-negotiable design principles

- INFINITYNET owns and controls its network configuration, gateway policy, addressing plan, access network, customer identity, monitoring, and operational records.
- Use open standards and auditable, modular software where practical.
- Separate the management/control plane from the packet-forwarding/data plane.
- Separate management, infrastructure, residential, business, and guest traffic.
- Default-deny unsolicited inbound traffic; do not expose router or management interfaces publicly.
- No configuration write is deployed to a physical gateway without a verified device/firmware adapter, backup, explicit authorization, health checks, and rollback.
- Never claim internet access, independent upstream, traffic shaping, customer suspension, or coverage without physical test evidence.
- Use only equipment, spectrum, sites, and connectivity that INFINITYNET owns or is authorized to operate.
- No purchase, subscription, paid hosting, or financial commitment is part of this design phase.

## 3. Target topology

```text
             GLOBAL INTERNET / EXTERNAL ROUTES
                           |
             [Authorized upstream handoff]
                 (interface boundary)
                           |
                 [INFINITYNET EDGE]
             Border routing / firewall / NAT
                           |
                 [INFINITYNET CORE]
           Switching / VLANs / internal routing
                           |
          +----------------+------------------+
          |                |                  |
   [Management zone] [Infrastructure zone] [Access network]
          |                |                  |
   Admin/API/metrics   APs / backhaul      Customer access
          |                |              /             \
   Ops workstation     Radio nodes   Residential       Business
                                      subscribers       subscribers
```

The upstream handoff is an external connectivity boundary, not a commitment to a particular company or service. INFINITYNET's ownership objective applies to the network on our side of that boundary. Global reachability still requires lawful interconnection to networks that carry routes to the wider internet; INFINITYNET cannot generate global internet transit locally.

## 4. Site 0 — Home network laboratory

The first physical design is a small, controlled home lab. It is not yet a public ISP point of presence.

Logical components:

1. **Edge gateway:** WAN interface, routing, firewall, NAT, and later BGP capability if justified.
2. **Core switch:** separates logical networks using VLANs where supported.
3. **Management host:** runs the INFINITYNET control plane, inventory, configuration records, and monitoring.
4. **Access point:** provides local Wi-Fi for authorized test clients.
5. **Test clients:** at least one client separate from the gateway to prove forwarding through the gateway.
6. **Power and recovery:** documented safe shutdown, configuration backup, and physical recovery procedure.

The existing Airtel Smartbox is a temporary personal connectivity/Wi-Fi test device only. It is not the permanent INFINITYNET edge, and an Airtel-dependent WAN must not be counted as proof of an independent upstream.

## 5. Network security zones

Use the following as logical VLAN identifiers in the design. Actual VLAN support and interface mapping must be confirmed against selected hardware before deployment.

| VLAN | Zone | Purpose | Default policy |
|---:|---|---|---|
| 10 | Management | Gateway, switch, AP and admin access | Admin-only |
| 20 | Services | API, monitoring, DNS and internal services | Explicit allowlist |
| 30 | Infrastructure | APs, radio links and backhaul management | Restricted management |
| 40 | Residential | Future residential customer traffic | Client isolation |
| 50 | Business | Future business customer traffic | Separate tenant policies |
| 60 | Guest/Lab | Temporary test devices | Internet-only, isolated |

No customer zone may initiate connections to management or service administration interfaces. Inter-zone traffic is denied by default and opened only for documented requirements.

## 6. Addressing strategy

Reserve private IPv4 space under 10.64.0.0/16 for the initial design. Do not advertise these addresses publicly.

| Purpose | Proposed subnet |
|---|---|
| Management | 10.64.10.0/24 |
| Services | 10.64.20.0/24 |
| Infrastructure management | 10.64.30.0/24 |
| Home lab clients | 10.64.40.0/24 |
| Residential pilot pool | 10.64.64.0/20 |
| Business pilot pool | 10.64.80.0/20 |
| Guest/test clients | 10.64.90.0/24 |

These are provisional planning ranges. Before connecting to another private network, check for overlap and renumber if necessary. Public IPv4/IPv6 resources, ASN registration, and BGP policy are separate future design items; do not invent or use public address assignments.

## 7. Expansion architecture

### Site 0 — Home laboratory
Prove local routing, firewall segmentation, DNS, DHCP, management isolation, monitoring, and repeatable backup/restore.

### Site 1 — First access node
Design an outdoor fixed-wireless node with:
- a secured mounting location and documented line-of-sight survey;
- a point-to-point backhaul where required;
- sector/access radios selected only after spectrum, interference, capacity, and regulatory review;
- managed power, grounding, surge/lightning protection, and weatherproofing;
- separate radio-management and subscriber traffic;
- a documented failure and recovery plan.

No frequency, antenna gain, transmit power, mast height, or coverage radius is selected in this version. Those depend on the site survey, equipment certification, spectrum rules, and link budget.

### Site 2 — Customer premises
Each customer connection is isolated from other subscribers. The design supports an outdoor customer-premises radio where required and an indoor Wi-Fi access point/router. Business customers receive separate policy and support boundaries.

### Future fibre
Fibre can replace or complement wireless backhaul and access links as the network grows. Plan ducts, poles, rights-of-way, splice points, distribution cabinets, and optical budget only after route surveys and permissions. Do not assume existing fibre routes or access rights.

## 8. Core network services

The future control plane should manage:
- inventory and device identity;
- desired configuration versus observed state;
- authenticated gateway enrollment and revocation;
- monitoring, alerting, and audit logs;
- subscriber identity and access policy;
- usage records with clear measurement provenance;
- service status and support workflows.

The data plane must independently enforce forwarding, firewall, subscriber isolation, and traffic policy. A backend record or dashboard state is not enforcement evidence.

## 9. Upstream and routing boundary

The design reserves a WAN handoff at the INFINITYNET edge. The specific delivery method remains undecided: fibre Ethernet handoff, fixed-wireless handoff, or another lawful physical medium.

Future independent-routing work may include:
- public ASN eligibility and registration;
- public address resources or provider-independent space where available;
- BGP peering/transit policy and route filtering;
- RPKI origin validation and route security;
- IPv6-first planning and IPv4 transition/NAT strategy;
- upstream redundancy and measured failover.

These are future technical and regulatory work items. A private home LAN, local gateway, Android node, or Wi-Fi hotspot is not a substitute for upstream internet connectivity.

## 10. Verification gates

A stage is complete only with retained evidence.

### Home-lab gate
- Separate client uses the intended INFINITYNET gateway as its default route.
- DNS and TLS-verified HTTPS work through that gateway.
- Gateway forwarding counters and LAN/WAN interface counters increase for the test client.
- Management and customer/test zones are isolated as designed.
- Reboot, configuration restore, and firewall-default tests pass.

### Independent-upstream gate
- Test WAN is the declared independently sourced connection.
- Any disallowed/temporary carrier path is physically unavailable during the test.
- Public egress ASN is checked against independently verified ASN records.
- Client and gateway evidence are captured in the same test window.
- A successful heartbeat, dashboard status, CI run, or local-only test does not satisfy this gate.

### Wireless pilot gate
- Site and line-of-sight survey completed.
- Spectrum and regulatory compliance confirmed.
- Link budget and capacity model documented.
- Customer isolation and service enforcement verified on actual equipment.
- Availability, latency, packet loss, throughput, and recovery measurements retained.

## 11. Current repository implementation versus target

Existing repository components include the Android/Termux node agent, gateway enrollment/heartbeat API, Linux gateway data-plane prototype, read-only OpenWrt adapter contract, and a separate connectivity-proof harness.

Known limits from the existing project documentation:
- The Android phone is not a cellular base station or independent backhaul.
- The Linux data plane does not yet configure Wi-Fi, DHCP, IPv6, customer authentication, or usage accounting.
- The OpenWrt adapter is read-only and lab-stage; no physical router model/firmware has been verified.
- Gateway heartbeat does not prove WAN health, packet forwarding, or traffic enforcement.
- The real connectivity experiment requires a Linux gateway and a separate client and has not been satisfied merely by unit tests.

Do not duplicate or weaken the existing safety and legal requirements. Update the implementation documents when actual hardware capabilities are established.

## 12. Immediate zero-budget engineering work

1. Review and align the existing Linux gateway data plane with this VLAN/security-zone model.
2. Add machine-readable topology and address-plan validation.
3. Add tests for inter-zone deny-by-default policy and explicit allowed flows.
4. Create a reproducible virtual lab plan using software already available, without assuming cloud spend.
5. Define the exact evidence bundle for the home-lab gate.
6. Keep physical radio design at the requirements/link-budget stage until location survey and regulatory facts are known.

**Status statement:** INFINITYNET is a software and infrastructure design project. No independent upstream connection, physical wireless base station, fibre network, public subscriber service, or ISP authorization is asserted by this document.
