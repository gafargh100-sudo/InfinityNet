# INFINITY NET

**A lawful, modular connectivity and network-management project.**

INFINITY NET is being developed in stages: first as an Android/Termux network diagnostics tool, then as a managed local network, and eventually as a multi-user access network built on a legitimate upstream internet service.

## Important
INFINITY NET does not generate internet access, provide free data, bypass carrier billing, or defeat network authentication. Every deployment requires an authorized upstream connection (for example, fibre, fixed wireless, satellite, or Wi-Fi access you are permitted to use).

## Current stage
The project includes:
- Read-only Android/Linux network diagnostics.
- A native Python command engine.
- A minimal Android first-node agent with explicit, limited telemetry.
- A Flask/SQLite management API with authenticated enrollment and check-ins.
- Device credential rotation/revocation and server-received heartbeat monitoring.
- A production WSGI entry point and non-root Docker image.
- A GitHub Actions workflow for tests and container builds.

## Run on Android with Termux

```sh
pkg update
pkg install python git
git clone https://github.com/gafargh100-sudo/InfinityNet.git
cd InfinityNet
python -m unittest discover -s tests -v
python -m infinitynet agent init
python -m infinitynet agent status
```

See [Android first-node agent guide](docs/ANDROID-DEVICE-AGENT.md).

## Backend deployment

See [backend setup](backend/README.md) and the [production deployment guide](docs/DEPLOYMENT.md). GitHub Actions tests and builds the image; it does not deploy a public service. Production requires a hosting target, persistent storage, HTTPS termination, and protected environment secrets.

## Planned architecture

1. **Client device:** phone or computer connects over Wi-Fi.
2. **Upstream:** an authorized ISP or other internet connection.
3. **Gateway:** router/OpenWrt device routes and protects traffic.
4. **Network services:** authentication, monitoring, rate limits and usage records.
5. **Admin interface:** dashboard for managing users and network health.

See [Architecture](docs/ARCHITECTURE.md), [Roadmap](docs/ROADMAP.md), [Safety and Legal](docs/SAFETY-AND-LEGAL.md), [router integration](docs/ROUTER-INTEGRATION.md), and the [multi-device pilot checklist](docs/MULTI-DEVICE-PILOT.md).

## Project principles
- Build and test in small, verifiable stages.
- Do not collect passwords or private traffic.
- Default to read-only diagnostics.
- Keep user data minimal.
- Never represent an unverified connection as working internet.
- Never claim gateway enforcement unless it is implemented and independently verified.
