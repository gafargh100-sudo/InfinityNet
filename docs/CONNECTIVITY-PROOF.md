# Real connectivity proof experiment

This experiment is deliberately separate from device/gateway heartbeats. It requires a **Linux gateway** and a **different client device** connected to that gateway's LAN. It sends real DNS and HTTPS traffic from the client, observes the gateway's Linux forwarding hook and interface counters, and checks the public egress ASN.

A green result is evidence for the tested topology and time window only. It is not proof that InfinityNet owns an ISP, has peering/transit contracts, or is authorized to sell service.

## Pass criteria

All of the following must pass in the same test window:

1. The client default route uses the expected InfinityNet gateway.
2. A direct DNS UDP query to a resolver configured on the client receives a valid answer.
3. A direct HTTPS request succeeds with normal TLS certificate validation; proxy environment variables are ignored.
4. HTTPS egress reports the explicitly expected upstream ASN, and does not match any supplied forbidden ASN (for example, every verified Airtel ASN relevant to the test).
5. On the gateway, client-scoped nftables forward-hook counters increase in both directions.
6. Gateway LAN and WAN interface packet/byte counters increase.
7. The gateway route to the public test destination uses the declared WAN interface, and its route to the client uses the LAN interface.

**Upstream independence is not inferred from a successful request.** The operator must supply the ASN of the separately contracted upstream and the forbidden ASN(s) for the provider(s) from which this test must remain independent. Verify those ASN assignments with the upstream provider/RIR records before accepting the result. Do not use the Airtel mobile connection as the declared independent upstream.

## Requirements and safety

- Linux gateway with Python 3, `iproute2`, and `nftables`; run gateway commands as root.
- Separate Linux client with Python 3 and `iproute2`, connected to the gateway LAN.
- IPv4 client address reserved for the test.
- The gateway must already have IP forwarding, routing, firewall policy, and (where required) source NAT correctly configured. This tool does **not** enable forwarding, change routes, add NAT, open firewall ports, or configure Wi-Fi/DHCP.
- Ensure the client has no alternate route that can bypass the gateway. The client probe ignores HTTP proxy environment variables.
- Run this only on a gateway and client you administer. The proof observer creates a dedicated `inet infinitynet_proof` nftables table with counter-only rules. It does not change the existing firewall rules or their verdicts. Do not run if that table already exists.
- Public HTTPS checks depend on Cloudflare's trace endpoint and ipinfo.io. The ipinfo response is a public ASN observation, not a contract or ownership attestation.

## Experiment

Set these example values to the actual lab topology; do not copy the sample addresses/interfaces blindly:

- `LAN_IF`: gateway LAN bridge/interface (for example `br-lan`)
- `WAN_IF`: gateway's independently sourced WAN interface (for example `eth1`)
- `CLIENT_IP`: reserved IPv4 address of the separate client (for example `192.168.50.20`)
- `GATEWAY_IP`: gateway's LAN IPv4 address (for example `192.168.50.1`)
- `EXPECTED_UPSTREAM_ASN`: ASN of the independent upstream, digits only or prefixed with `AS`
- `FORBIDDEN_UPSTREAM_ASN`: repeat once for each provider ASN that must not carry the traffic (include verified Airtel ASN(s) when testing independence from Airtel)

### 1. Install the forwarding observers on the gateway

From the repository root on the gateway:

```sh
sudo python3 scripts/connectivity_proof.py gateway-prepare \
  --lan-interface "$LAN_IF" --wan-interface "$WAN_IF" --client-ip "$CLIENT_IP"
```

This creates two non-verdict counter rules at the nftables forward hook, scoped to the test client's source/destination address and the declared LAN/WAN interfaces. The pre-existing firewall remains responsible for allowing or denying traffic.

### 2. Capture the baseline on the gateway

```sh
sudo python3 scripts/connectivity_proof.py gateway-snapshot \
  --lan-interface "$LAN_IF" --wan-interface "$WAN_IF" --client-ip "$CLIENT_IP" \
  --output gateway-before.json
```

### 3. Run the client probe from the separate client

Run this on the client itself, not on the gateway:

```sh
python3 scripts/connectivity_proof.py client \
  --expected-gateway "$GATEWAY_IP" --client-ip "$CLIENT_IP" \
  --expected-upstream-asn "$EXPECTED_UPSTREAM_ASN" \
  --forbidden-upstream-asn "$FORBIDDEN_UPSTREAM_ASN" \
  --output client-proof.json
```

Repeat `--forbidden-upstream-asn` for every forbidden ASN. Save the JSON output. Do not supply an ASN until its ownership has been checked independently.

### 4. Capture the final gateway counters and verify deltas

Back on the gateway:

```sh
sudo python3 scripts/connectivity_proof.py gateway-snapshot \
  --lan-interface "$LAN_IF" --wan-interface "$WAN_IF" --client-ip "$CLIENT_IP" \
  --output gateway-after.json

sudo python3 scripts/connectivity_proof.py gateway-verify \
  --before gateway-before.json --after gateway-after.json \
  --client-report client-proof.json --output gateway-verification.json
```

The gateway verification must report positive packet **and** byte deltas for both client-to-WAN and WAN-to-client forward-hook rules. Positive aggregate interface counters alone are not sufficient.

### 5. Test upstream independence, not failover theatre

Repeat the entire experiment with the declared independent upstream as the only available WAN path. Physically disconnect/disable the Airtel-dependent uplink and any other forbidden uplink before taking the baseline. Do not merely change a dashboard setting or route label. The client report must still observe the expected independent upstream ASN, and both gateway forwarding directions must pass.

If the gateway cannot keep the client online with the forbidden uplink physically unavailable, independence fails.

### 6. Remove the observer table

After collecting evidence:

```sh
sudo python3 scripts/connectivity_proof.py gateway-cleanup
```

This removes only `inet infinitynet_proof`; it does not remove or modify other nftables tables.

## Evidence bundle and decision

Retain the exact source commit, gateway model/OS, topology/interface mapping, upstream contract/reference (redact account secrets), verified ASN ownership, client and gateway timestamps, and all three JSON reports.

The experiment passes only if:
- `client-proof.json` has `"passed": true`;
- `gateway-verification.json` has `"passed": true`;
- both reports are from the same run window and matching client/gateway addresses;
- the independent-upstream-only repeat also passes.

A CI run, unit test, successful heartbeat, local-only test, or test that still uses Airtel as its upstream is **not** an independent-connectivity pass.
