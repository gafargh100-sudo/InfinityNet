# Android-managed traffic tunnel (unrooted Android)

## Decision

Build the first phone-side data path as a native Android VPN client using the official WireGuard for Android tunnel library and its userspace backend. Do not implement a new cryptographic tunnel protocol.

The Samsung Galaxy S10e runs Android 12 and is not rooted. The WireGuard userspace backend is designed to work without root and uses Android's `VpnService` API to create a virtual IP interface. The Android app must obtain the system VPN consent before it can establish the interface.

## What this milestone actually delivers

When connected to a configured InfinityNet gateway, the phone's selected IP traffic is routed through an authenticated encrypted tunnel to that gateway. The gateway then forwards traffic through its own authorized WAN upstream. The phone app will report tunnel state, last handshake, and byte counters from the tunnel backend.

This is a managed path over an existing upstream. If the gateway's WAN is Airtel, traffic remains Airtel-dependent. The VPN client cannot create an upstream connection, generate mobile data, or turn the phone into an independent ISP.

## Components

1. **Android client:** native Kotlin application; user-initiated connect/disconnect; imported or provisioned WireGuard profile; clear tunnel state and byte counters.
2. **Tunnel engine:** `com.wireguard.android:tunnel` from Maven Central, using the Go userspace backend. No root/kernel module requirement.
3. **Gateway endpoint:** WireGuard server on a Linux gateway that is separately configured with an authorized WAN uplink. The existing nftables/NAT/DNS data plane remains responsible for forwarding traffic from the tunnel interface to WAN.
4. **Control plane:** later provisioning flow issues per-device tunnel profiles/keys, supports revocation and records gateway assignment. Private keys must never be sent to logs or the management API in plaintext.
5. **Proof:** run DNS and TLS-verified HTTPS from the phone while connected; compare tunnel counters and gateway ingress/egress counters; confirm route and observed egress ASN.

## Security and operational requirements

- Use the official WireGuard protocol/library; do not invent cryptography.
- Generate the phone's private key on-device. Only the public key is registered with the gateway/control plane.
- Treat configuration profiles and private keys as secrets. Store them in Android Keystore-backed encrypted storage where supported; redact them from logs and crash reports.
- The app must explicitly call Android's VPN consent flow. Never silently replace another VPN.
- The tunnel's transport socket must be protected from routing back into the VPN; use the library's backend rather than hand-rolling packet loops.
- Start only on explicit user action until reconnect and failure behavior are tested.
- On revoke, disconnect, service stop, or tunnel failure, close resources and restore ordinary Android networking.
- Display the underlying network honestly. A tunnel carried over the phone's mobile data is not an independent upstream.
- Android's standard VPN API captures traffic from this phone. It does not automatically forward Wi-Fi hotspot clients; hotspot sharing is a separate engineering milestone and must not be implied.

## Build and verification sequence

1. Add a native Android app module and pin the WireGuard tunnel library version.
2. Implement profile parsing/validation and safe secret storage.
3. Implement consent, foreground service lifecycle, connect/disconnect and state reporting through the library's backend.
4. Add automated tests for profile validation, invalid endpoints, missing keys, lifecycle state transitions and redaction.
5. Add GitHub Actions Android build/test workflow; publish a debug APK as a workflow artifact for device testing.
6. Install on the Samsung Android 12 phone and verify consent, connect/disconnect, DNS, HTTPS, route, handshake and counters.
7. Only after a separate Linux gateway is available, configure its WireGuard endpoint and test actual client traffic through the existing gateway data plane.
8. Repeat the gateway proof with the declared independent upstream as the only WAN path before making any independence claim.

## Current blockers

- No separate Linux gateway/router is currently available.
- No independently contracted upstream or verified upstream ASN has been supplied.
- The Android app does not yet exist in this repository.
- Therefore no live tunnel, forwarding, DNS, HTTPS, or independent-connectivity result is claimed.

## References

- Android `VpnService` API: https://developer.android.com/reference/android/net/VpnService
- WireGuard Android embedding/build instructions: https://git.zx2c4.com/wireguard-android/about/
- WireGuard tunnel library on Maven Central: https://central.sonatype.com/artifact/com.wireguard.android/tunnel
