# Android first-node agent

## Scope (v0.2.0)

The Termux agent is read-only. It reports a random local node ID, OS/Python versions, interface names and coarse up/down state, and whether a default route appears in the local route table. It does not read or transmit browsing history, DNS queries, IP addresses, Wi-Fi passwords, contacts, location, packet contents or per-app traffic. It does not change routes, firewall rules, hotspot settings or VPN configuration.

## One-time check-in

Use trusted HTTPS remotely; HTTP is permitted only for loopback development. Set the one-time device credential in the current Termux session as `INFINITYNET_DEVICE_TOKEN`. Never commit it or paste it into chat. The agent does not persist the credential.

## Automatic periodic check-ins

Start the backend, then in a separate Termux session:

```sh
cd ~/InfinityNet
export INFINITYNET_DEVICE_TOKEN='YOUR_DEVICE_TOKEN'
python -m infinitynet agent run --server http://127.0.0.1:8080 --interval-seconds 60
```

The process checks in immediately and then every 60 seconds after a successful check-in. Temporary network errors and HTTP 408/425/429/5xx responses trigger exponential retry (5, 10, 20, 40... seconds), capped at 300 seconds by default, with 20% jitter. Success resets the retry delay. Authentication and other non-retryable HTTP errors stop the loop. Ctrl+C stops it.

Options: `--interval-seconds` (15-86400, default 60), `--retry-base-seconds` (default 5), and `--max-backoff-seconds` (default 300).

## Android lifecycle and limitations

The process runs only while Termux remains alive. Android may suspend or terminate it; this version does not start at boot or guarantee background execution. A successful heartbeat proves an authenticated check-in reached the backend, not internet quality or gateway enforcement. Remote operation requires a deployed HTTPS backend. This agent does not enforce network policies, route traffic, provide internet service, or turn the phone into an ISP.
