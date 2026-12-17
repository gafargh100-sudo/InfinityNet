# INFINITY NET — Global Infrastructure Roadmap

**North star:** build a secure, dependable network technology and connectivity provider capable of operating at international scale. Scale is earned through measured reliability, verified enforcement, lawful infrastructure, strong operations, and customer trust—not feature count.

## Long-term company capability tracks

These tracks describe the destination. They are not claims that the capabilities already exist.

- [ ] **Network operations:** multi-site inventory, configuration control, monitoring, alerting, incident response, and audited change management.
- [ ] **Carrier-grade reliability:** redundancy, failover, capacity planning, service-level objectives, disaster recovery, and measured availability.
- [ ] **Gateway and access platform:** tested adapters for supported hardware, identity/access integration, real traffic accounting, and verified policy enforcement.
- [ ] **Security and trust:** secure development lifecycle, vulnerability management, independent penetration testing, privacy-by-design, and abuse response.
- [ ] **Customer and commercial systems:** provisioning, billing integration, support, service status, transparent usage records, and service-level reporting.
- [ ] **Infrastructure expansion:** multiple upstream providers, fibre/fixed wireless/satellite partnerships where appropriate, points of presence, and regional network design.
- [ ] **International readiness:** country-by-country legal review, licensing/authorizations, data protection, lawful operations, local partnerships, and support capability.
- [ ] **Engineering scale:** documented APIs, versioned configuration, observability, automated deployment, load testing, and resilient data architecture.

## Stage gates

1. **Lab:** reproducible tests and safe prototypes.
2. **Pilot:** real authorized hardware, limited users, documented rollback, measured performance.
3. **Production:** security review, support ownership, monitoring, backups, incident process, and service objectives.
4. **Multi-site:** redundant upstreams and gateways, centralized operations, regional support.
5. **International:** local authorization and operating partners in every target market.

Never mark a capability complete because a dashboard displays a setting. Completion requires implementation evidence and tests appropriate to that stage.

## Stage 1: Android diagnostics
- [x] Define project scope and lawful connectivity model
- [x] Add read-only network diagnostic prototype
- [ ] Run prototype on the Samsung phone in Termux
- [ ] Review results and identify actual upstream connectivity

## Stage 2: Android-managed traffic tunnel (unrooted phone)
- [ ] Build a native Android client using the official WireGuard Android tunnel library (userspace backend; no root required)
- [ ] Obtain user consent through Android VpnService and establish a tunnel only to an authenticated InfinityNet gateway
- [ ] Verify DNS, TLS HTTPS, route selection, byte counters, reconnect behavior and safe shutdown on the Samsung Android 12 device
- [ ] Confirm tunnel traffic exits through the gateway's declared, authorized upstream; label carrier-backed tests as carrier-dependent
- [ ] Do not claim independent connectivity until the separate upstream-only gateway proof passes

## Stage 3: First local network
- [ ] Identify an authorized upstream internet source
- [ ] Identify available router/access-point hardware
- [ ] Configure a private LAN with secure Wi-Fi
- [ ] Test multiple client devices

## Stage 4: Managed gateway
- [ ] Select compatible gateway hardware
- [ ] Build repeatable router configuration
- [ ] Add firewall and network segmentation
- [ ] Add monitoring and backup/restore
- [ ] Add user authentication and bandwidth controls

## Stage 5: Admin and customer services
- [x] Build a secure admin dashboard prototype
- [x] Add administrator and device authentication
- [x] Add per-device bandwidth policy assignment (stored only; not enforced)
- [x] Add device-reported usage counters and usage summary
- [x] Add customer/account records with minimal personal data (management-only)
- [x] Link devices to customer records
- [x] Add service active/suspended state with backend check-in gate only
- [x] Define a versioned, read-only OpenWrt adapter capability contract (lab prototype; hardware unverified)
- [ ] Verify adapter against an identified physical router and firmware
- [ ] Add usage reporting and support workflows
- [ ] Security review and operational testing

## Stage 6: Community network readiness
- [ ] Confirm Nigerian regulatory and licensing obligations
- [ ] Obtain appropriate upstream and infrastructure agreements
- [ ] Complete capacity, privacy, security and support planning

**Rule:** do not advance a stage until its tests pass and the required hardware/upstream service is available.
