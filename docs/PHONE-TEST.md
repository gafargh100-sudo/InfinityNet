# Phone-side test

The repository can be inspected and developed entirely on GitHub. Nothing in this guide is required for normal development.

If you later choose to test the diagnostic on Android, use Termux with Python 3 and run:

```sh
python scripts/netcheck.py
```

The diagnostic is read-only. It checks local interface/route information and attempts DNS, TCP and HTTPS connectivity tests. It does not enable a hotspot, alter routes, change DNS, bypass carrier restrictions or create internet access.

## What the results mean

- **DNS passes:** the phone can resolve a public hostname.
- **TCP passes:** an outbound TCP connection to the tested endpoint succeeded.
- **HTTPS passes:** an external HTTPS request succeeded.
- **Local interface/route output:** helps identify the active network and default route where Android permits access.

A failed test is evidence to investigate, not proof of a single cause. VPNs, firewalls, captive portals and provider restrictions can affect results.
