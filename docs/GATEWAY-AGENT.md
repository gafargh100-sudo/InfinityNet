# Physical gateway agent

The gateway agent runs on a Linux-capable gateway host with Python 3. It exchanges a one-time enrollment token for a dedicated gateway credential, stores that credential locally with owner-only permissions, and sends authenticated heartbeat telemetry.

It is deliberately read-only. It does not configure Wi-Fi, routes, firewall rules, NAT, DHCP, SQM/CAKE or traffic limits. A heartbeat confirms control-plane reachability only.

## Requirements

- Python 3.10 or newer.
- A deployed INFINITY NET backend reachable from the gateway.
- HTTPS with a trusted certificate for every remote connection. HTTP is permitted only for localhost development.
- An administrator-created, unexpired gateway enrollment.

The standard-library client has no third-party Python dependencies. Some OpenWrt images do not include Python; do not install a large runtime on a production router without checking flash/RAM capacity. A separate small Linux gateway host is a suitable first integration target.

## 1. Prepare the gateway enrollment

An administrator obtains an admin bearer token from `POST /api/login`, then creates a gateway enrollment:

```sh
curl --fail --silent --show-error \
  -H "Authorization: Bearer $INFINITYNET_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"label":"Lab gateway"}' \
  "$INFINITYNET_SERVER/api/gateways"
```

Save the returned `gateway_id` and one-time `enrollment_token` securely. The enrollment token expires (30 minutes by default) and can be used only once. Never paste either credential into source control, logs or chat.

## 2. Install the agent

On the gateway host:

```sh
git clone https://github.com/gafargh100-sudo/InfinityNet.git
cd InfinityNet
```

No pip packages are required. Keep the checkout updated from the trusted project repository.

## 3. Enroll the gateway

Set the enrollment values in the gateway's protected shell session. The token is read silently and is not passed as a command-line argument:

```sh
export INFINITYNET_GATEWAY_ID='gw_REPLACE_WITH_ID'
read -r -s -p 'One-time enrollment token: ' INFINITYNET_GATEWAY_ENROLLMENT_TOKEN
echo
export INFINITYNET_GATEWAY_ENROLLMENT_TOKEN
python -m infinitynet gateway-agent enroll --server 'https://YOUR_CONTROL_PLANE' 
unset INFINITYNET_GATEWAY_ENROLLMENT_TOKEN
```

The permanent gateway credential is stored at `~/.config/infinitynet/gateway.json`; the directory is set to mode `0700` and the file to `0600`. The agent refuses to overwrite an existing credential file. Back up this file only through an approved secrets process. If lost, revoke the gateway and create a new enrollment rather than attempting to recover the token.

Optional: set `INFINITYNET_GATEWAY_HOME` to a protected persistent directory before enrollment.

## 4. Verify and run heartbeats

```sh
python -m infinitynet gateway-agent status
python -m infinitynet gateway-agent run --interval-seconds 60
```

The status command displays the gateway ID and credential-file permissions, never the bearer token. The run command sends a heartbeat every 60 seconds, retries temporary network errors with capped backoff, and stops on non-retryable authentication or validation errors. The server enforces its own heartbeat rate limit.

The report is restricted to agent version, platform, kernel/firmware release, uptime seconds and up to 16 interface names. It does not send packet contents, passwords, Wi-Fi keys, MAC/IP addresses, client identities or shell output.

## 5. Verify in the control plane

An administrator calls `GET /api/gateways` using the admin bearer token. A gateway becomes online after an accepted authenticated heartbeat, then stale/offline after the configured timeout. Default online threshold: 180 seconds.

To disable a gateway credential immediately, call:

```sh
curl --fail --silent --show-error -X POST \
  -H "Authorization: Bearer $INFINITYNET_ADMIN_TOKEN" \
  "$INFINITYNET_SERVER/api/gateways/GATEWAY_ID/revoke"
```

Revocation blocks future API heartbeats. It does not change router configuration or disconnect clients.

## Operational limits

- Heartbeat status does not prove WAN connectivity, packet forwarding, client access, firewall correctness or bandwidth enforcement.
- The first agent target is a Linux gateway host; physical OpenWrt support must be validated on the exact model and firmware before installation.
- Keep the backend behind HTTPS and a trusted reverse proxy. Do not expose the phone's Termux loopback development server publicly.
- The agent has no remote shell, arbitrary command execution, configuration-write or policy-apply endpoint.
