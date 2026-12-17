# Linux gateway data plane

This is the first real forwarding implementation in INFINITY NET. It targets a **dedicated Debian/Ubuntu-style Linux gateway** with systemd, nftables, iproute2 and dnsmasq. It is not a Termux/Android command and must not be installed on the Samsung phone.

## What it implements

- IPv4 kernel forwarding.
- A dedicated nftables forward chain with default-drop policy.
- LAN-to-WAN forwarding only for the configured client subnet.
- Stateful WAN-to-LAN return traffic.
- IPv4 source NAT (masquerade) on the declared WAN interface.
- dnsmasq DNS forwarding on the gateway's LAN address.
- A systemd unit that reapplies the data plane after boot.
- Status and stop operations; stop removes only the InfinityNet-owned nftables table and restores the IP-forwarding value captured before installation.

It does **not** configure the LAN interface address, WAN connection, default route, Wi-Fi access point, DHCP, IPv6 forwarding/NAT, captive portal, customer authentication, traffic quotas, or upstream service. Client addressing must be configured separately. IPv6 is not forwarded by this first implementation; do not advertise IPv6 service through this gateway.

## Safety boundaries

- Use a spare/dedicated gateway with console or physical recovery access. The InfinityNet forward chain has a default-drop policy and can interrupt other routed traffic on that host.
- It refuses to change the existing WAN default route. A route lookup to 1.1.1.1 must already use the declared WAN interface.
- The declared LAN address must already be assigned to the LAN interface.
- The tool owns only the `inet infinitynet_dp` nftables table. It does not flush other tables.
- Existing host firewalls may still block forwarded packets or DNS input. Review the host firewall and explicitly permit LAN DNS (UDP/TCP 53) and the intended LAN-to-WAN path. Do not blindly disable a firewall.
- The DNS config is added under `/etc/dnsmasq.d`; `/etc/dnsmasq.conf` must already include that directory. Existing dnsmasq conflicts must be resolved before proceeding.
- Configure is intentionally gated by `--confirm-dedicated-gateway`.
- The original value of `net.ipv4.ip_forward` is saved and restored on stop.

## Requirements

- Debian/Ubuntu-like Linux host, Python 3.10+, systemd.
- `iproute2`, `nftables`, `dnsmasq`, `systemd`.
- Two distinct network interfaces: LAN (for example `br-lan`) and WAN (for example `eth1`).
- Authorized working upstream internet on WAN.
- LAN interface address already configured (example `192.168.50.1/24`); reserve a non-overlapping client subnet.
- Separate client connected to the LAN, with its gateway set to the LAN address and DNS set to that same gateway address.

Install packages on the dedicated Linux gateway using its distribution package manager. Do not run these commands in Android Termux.

## Configure and start

Clone the repository to a stable path on the gateway, then run from the repository root. Replace interface names and addresses with the actual topology; examples are not detected hardware facts.

```sh
sudo python3 -m infinitynet dataplane configure \
  --lan-interface br-lan \
  --wan-interface eth1 \
  --lan-address 192.168.50.1/24 \
  --lan-cidr 192.168.50.0/24 \
  --upstream-dns 1.1.1.1 \
  --upstream-dns 9.9.9.9 \
  --confirm-dedicated-gateway
```

The command preflights interfaces, LAN address and WAN route before writing the config. It creates the DNS configuration and systemd unit, starts dnsmasq and activates the InfinityNet forwarding rules. The systemd unit reapplies the data plane after reboot.

Inspect live state:

```sh
sudo python3 -m infinitynet dataplane status
sudo nft list table inet infinitynet_dp
sudo sysctl net.ipv4.ip_forward
ip route get 1.1.1.1
```

A successful status command confirms configuration and local gateway state only. It does not prove client internet access; use the real connectivity proof experiment.

## Client addressing

The first version does not run DHCP. Configure a test client with:
- address in the declared LAN subnet, e.g. `192.168.50.20/24`;
- default gateway `192.168.50.1`;
- DNS server `192.168.50.1`.

Ensure that address is reserved and not duplicated. Connect the client to an access point/bridge attached to the LAN interface. Do not connect the client directly to the WAN.

## Stop and remove

```sh
sudo python3 -m infinitynet dataplane stop
```

This disables the InfinityNet systemd unit, removes the InfinityNet-owned nftables table and managed DNS config, and restores the saved IP-forwarding setting. It does not modify the pre-existing WAN route or unrelated nftables tables.

## Proof sequence

1. Start the gateway data plane and verify its declared WAN route.
2. Connect a separate client to the LAN and configure its gateway/DNS as above.
3. Follow [the real connectivity proof experiment](CONNECTIVITY-PROOF.md): install its separate packet-counter observers, capture gateway-before, run DNS and TLS-verified HTTPS from the client, capture gateway-after, and verify both directions.
4. Repeat with the forbidden upstream physically disconnected. The public egress ASN must match the separately verified expected upstream ASN.
5. Keep gateway/client JSON evidence, topology, source commit and upstream identity evidence together.

A CI pass or `dataplane status` is not proof of internet connectivity. This implementation still depends on an authorized WAN upstream. It does not itself create backhaul, radio spectrum, fibre, or an independent upstream network.
