# INFINITY NET

**A lawful, modular connectivity and network-management project.**

INFINITY NET is being developed in stages: first as an Android/Termux network diagnostics tool, then as a managed local network, and eventually as a multi-user access network built on a legitimate upstream internet service.

## Important
INFINITY NET does not generate internet access, provide free data, bypass carrier billing, or defeat network authentication. Every deployment requires an authorized upstream connection (for example, fibre, fixed wireless, satellite, or Wi-Fi access you are permitted to use).

## Current stage
The project includes:
- Read-only Android/Linux network diagnostics.
- A native Python command engine and Android first-node agent.
- A separate physical gateway enrollment and heartbeat client.
- A Flask/SQLite management API with authenticated enrollment and check-ins.
- Device and gateway credential protection, revocation and heartbeat monitoring.
- A production WSGI entry point and non-root Docker image.
- GitHub Actions for Python tests and container builds.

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

## Physical gateway agent

The gateway agent exchanges a one-time enrollment token for a separate gateway credential, stores it locally with owner-only permissions and sends authenticated, allowlisted heartbeats:

```sh
python -m infinitynet gateway-agent status
python -m infinitynet gateway-agent run --interval-seconds 60
```

See the [physical gateway agent guide](docs/GATEWAY-AGENT.md) for secure enrollment, HTTPS requirements and operations. The agent is read-only and does not configure router networking or enforce traffic policies.

## Linux gateway data plane

The first Linux data-plane implementation configures IPv4 forwarding, a default-drop LAN/WAN nftables policy, source NAT, DNS forwarding through dnsmasq and a systemd service. It targets a dedicated Debian/Ubuntu-style Linux gateway; it is not a Termux/Android feature and does not configure Wi-Fi, DHCP or the WAN uplink.

See [Linux gateway data plane](docs/LINUX-GATEWAY-DATAPLANE.md) for requirements, deployment and rollback.

## Real connectivity proof

The repository includes a two-sided Linux gateway/client experiment for real data-plane verification: packet forwarding counters, route selection, direct DNS, TLS-verified HTTPS, and expected public upstream ASN. It is intentionally separate from heartbeat monitoring. Run it against the configured data plane; unit tests do not count as live proof.

See [Real connectivity proof experiment](docs/CONNECTIVITY-PROOF.md) for the physical lab procedure and strict pass criteria. The harness does not configure forwarding or NAT, and CI/unit tests do not count as proof of live internet connectivity. **InfinityNet is not yet verified as an independent internet provider.**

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
