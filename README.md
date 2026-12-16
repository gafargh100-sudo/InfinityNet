# INFINITY NET

**A lawful, modular connectivity and network-management project.**

INFINITY NET is being developed in stages: first as an Android/Termux network diagnostics tool, then as a managed local network, and eventually as a multi-user access network built on a legitimate upstream internet service.

## Important
INFINITY NET does not generate internet access, provide free data, bypass carrier billing, or defeat network authentication. Every deployment requires an authorized upstream connection (for example, fibre, fixed wireless, satellite, or Wi-Fi access you are permitted to use).

## Current stage: Stage 1
The first prototype is a read-only Python diagnostic utility. It checks:
- Android/Linux network interfaces and routes where available
- DNS name resolution
- Outbound internet reachability
- HTTPS connectivity

It does not change device settings, routes, firewall rules, or carrier configuration.

## Run on Android with Termux

Install Python if needed:

```sh
pkg update
pkg install python
```

Clone the repository:

```sh
git clone https://github.com/gafargh100-sudo/InfinityNet.git
cd InfinityNet
python scripts/netcheck.py
```

## Planned architecture

1. **Client device:** phone or computer connects over Wi-Fi.
2. **Upstream:** an authorized ISP or other internet connection.
3. **Gateway:** router/OpenWrt device routes and protects traffic.
4. **Network services:** authentication, monitoring, rate limits and usage records.
5. **Admin interface:** dashboard for managing users and network health.

See [Architecture](docs/ARCHITECTURE.md), [Roadmap](docs/ROADMAP.md), and [Safety and Legal](docs/SAFETY-AND-LEGAL.md). The [Android first-node agent guide](docs/ANDROID-DEVICE-AGENT.md) explains local setup and secure enrollment.

## Project principles
- Build and test in small, verifiable stages.
- Do not collect passwords or private traffic.
- Default to read-only diagnostics.
- Keep user data minimal.
- Never represent an unverified connection as working internet.


## Management backend and dashboard

The repository includes a Flask/SQLite management API in `backend/` and a browser dashboard in `dashboard/index.html`. See [backend setup](backend/README.md).

The prototype supports administrator authentication, device enrollment and check-ins, device disabling, bandwidth policy drafts, audit events, and optional read-only OpenWrt interface inspection.

**Safety status:** bandwidth policies are preview-only. The router adapter is read-only. No router configuration or live traffic shaping is applied. Deploy the backend only on a protected host and keep credentials outside GitHub.

## Pilot planning

See [router integration](docs/ROUTER-INTEGRATION.md) and the [multi-device pilot checklist](docs/MULTI-DEVICE-PILOT.md).
