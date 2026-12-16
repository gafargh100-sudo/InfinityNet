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

## Stage 3 — Managed gateway
Move routing to supported gateway hardware, preferably OpenWrt-compatible equipment. Add services only after basic routing and security are stable:
- DHCP and DNS
- firewall and network segmentation
- authenticated access (for example, RADIUS where appropriate)
- bandwidth policies and usage accounting
- monitoring and backups

## Stage 4 — Multi-user service
A production service needs a documented upstream contract, support process, privacy controls, abuse handling, capacity planning, and all applicable Nigerian regulatory approvals.

## Design constraints
- A phone's Wi-Fi radio is not an internet source by itself.
- Wi-Fi client mode and hotspot/repeater behavior depend on device firmware.
- Do not expose router administration interfaces to the public internet.
- Do not store plaintext passwords.
- Separate management traffic from customer traffic.
