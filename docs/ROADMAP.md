# INFINITY NET — Roadmap

## Stage 1: Android diagnostics
- [x] Define project scope and lawful connectivity model
- [x] Add read-only network diagnostic prototype
- [ ] Run prototype on the Samsung phone in Termux
- [ ] Review results and identify actual upstream connectivity

## Stage 2: First local network
- [ ] Identify an authorized upstream internet source
- [ ] Identify available router/access-point hardware
- [ ] Configure a private LAN with secure Wi-Fi
- [ ] Test multiple client devices

## Stage 3: Managed gateway
- [ ] Select compatible gateway hardware
- [ ] Build repeatable router configuration
- [ ] Add firewall and network segmentation
- [ ] Add monitoring and backup/restore
- [ ] Add user authentication and bandwidth controls

## Stage 4: Admin and customer services
- [x] Build a secure admin dashboard prototype
- [x] Add administrator and device authentication
- [x] Add per-device bandwidth policy assignment (stored only; not enforced)
- [x] Add device-reported usage counters and usage summary
- [x] Add customer/account records with minimal personal data (management-only)
- [x] Link devices to customer records
- [x] Add service active/suspended state with backend check-in gate only
- [ ] Add usage reporting and support workflows
- [ ] Security review and operational testing

## Stage 5: Community network readiness
- [ ] Confirm Nigerian regulatory and licensing obligations
- [ ] Obtain appropriate upstream and infrastructure agreements
- [ ] Complete capacity, privacy, security and support planning

**Rule:** do not advance a stage until its tests pass and the required hardware/upstream service is available.
