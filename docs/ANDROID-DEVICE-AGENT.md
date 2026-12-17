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


## Start automatically after Android restarts (Termux)

This uses the Termux:Boot add-on. Install Termux, Termux:API, and Termux:Boot from the same trusted distribution source; mixing F-Droid and GitHub builds can cause signature incompatibility. Open Termux:Boot once after installing it and allow its requested permissions. In Termux, install the API command package:

```sh
pkg install termux-api
```

The device token must persist across reboots. Rotate the current Samsung node's token and save it in a private file (the script does not print the token):

```sh
cd ~/InfinityNet
python scripts/android/configure-agent-token.py
```

The script defaults to the current local pilot server at `http://127.0.0.1:8080`. Keep that only while the backend runs on this same phone. A future remote server must use HTTPS. The script rotates the existing node credential; it does not create a new device identity. The token is saved as `~/.config/infinitynet/device-token` with mode 0600, and the config directory is mode 0700. Do not share or commit this file.

Install the boot launcher:

```sh
bash scripts/android/install-termux-boot.sh
```

In Android Settings, set battery usage for Termux, Termux:Boot, and Termux:API to Unrestricted / Don't optimize (wording varies by Android version). Permit background activity and auto-start if the device offers those controls. Do not use Android's Force stop on Termux; force-stopping an app can prevent its boot receiver from running until the app is opened manually. Reboot the phone. After it starts, open Termux and inspect:

```sh
cat ~/.config/infinitynet/agent.log
cat ~/.config/infinitynet/agent.pid
```

The boot launcher requests a Termux wake lock where available and writes logs locally. The wake lock reduces CPU sleep; it does not override Android force-stop, OEM task killers, loss of power, or all background restrictions. This is best-effort persistence, not a guaranteed Android system service. To stop the agent, terminate the PID shown in `agent.pid` and run `termux-wake-unlock`. To disable boot startup, remove `~/.termux/boot/10-infinitynet-agent`.

### Important: local backend after reboot

The current pilot server is bound to `127.0.0.1:8080`. The boot launcher starts only the agent, not Gunicorn. After a phone restart, check-ins will retry while that local backend is down; they will recover once the backend is started again. For unattended check-ins after reboot, deploy the backend to a separate HTTPS host or configure a separately secured backend boot service. Do not expose the development server directly to the internet.

### Controlled network interruption test

Perform this only after the backend is reachable. First record a fresh accepted check-in in the backend heartbeat view. Then turn Airplane mode on for about 30 seconds (or disconnect Wi-Fi/mobile data), and watch the agent log for a temporary connection failure and retry delay. Turn Airplane mode off and restore the same network. Within the retry window, the log should show another accepted check-in and the backend heartbeat should become online again. Do not revoke the device or rotate its credential during this test. A local loopback server is not affected by Airplane mode, so this interruption test requires the agent to target a reachable remote HTTPS backend; with the present localhost pilot, it cannot validate radio-network loss and only validates process retry when the local backend is stopped/restarted.
