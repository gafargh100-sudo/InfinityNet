# INFINITY NET native command engine

The `infinitynet` package is the project-owned command-line entry point. It uses Python standard-library `argparse` and dispatches to INFINITY NET code. It has no dependency on Mozilla Mach, Firefox, or third-party command frameworks.

Run from the repository root:

```sh
python -m infinitynet --help
python -m infinitynet status
python -m infinitynet netcheck
```

`netcheck` delegates to the existing read-only `scripts/netcheck.py` implementation. It performs real DNS, TCP, and HTTPS checks, so it may contact public services and use mobile data. `status` is local-only. This CLI does not configure interfaces, route packets, create internet access, or enforce bandwidth policies.

Future commands should be registered here only when their implementation, permissions, failure behavior, and tests are defined. Keep parsing, command logic, gateway adapters, and privileged network operations in separate modules.
