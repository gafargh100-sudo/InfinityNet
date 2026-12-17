#!/data/data/com.termux/files/usr/bin/bash
# Termux:Boot entrypoint for the INFINITY NET Android agent.
set -u

CONFIG_DIR="$HOME/.config/infinitynet"
TOKEN_FILE="$CONFIG_DIR/device-token"
SERVER_FILE="$CONFIG_DIR/server-url"
LOG_FILE="$CONFIG_DIR/agent.log"
PID_FILE="$CONFIG_DIR/agent.pid"

mkdir -p "$CONFIG_DIR"
chmod 700 "$CONFIG_DIR"

if [ ! -s "$TOKEN_FILE" ] || [ ! -s "$SERVER_FILE" ]; then
  printf '%s\n' "INFINITY NET boot agent: missing token or server configuration." >> "$LOG_FILE"
  exit 1
fi

IFS= read -r INFINITYNET_DEVICE_TOKEN < "$TOKEN_FILE"
IFS= read -r SERVER < "$SERVER_FILE"
if [ -z "$INFINITYNET_DEVICE_TOKEN" ] || [ -z "$SERVER" ]; then
  printf '%s\n' "INFINITY NET boot agent: empty token or server configuration." >> "$LOG_FILE"
  exit 1
fi

# Avoid starting a second copy when the boot script is invoked more than once.
if [ -s "$PID_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    exit 0
  fi
fi

cd "$HOME/InfinityNet" || {
  printf '%s\n' "INFINITY NET boot agent: ~/InfinityNet not found." >> "$LOG_FILE"
  exit 1
}

# Requires both the Termux:API app and the termux-api package.
if command -v termux-wake-lock >/dev/null 2>&1; then
  termux-wake-lock >/dev/null 2>&1 || true
fi

export INFINITYNET_DEVICE_TOKEN
nohup python -m infinitynet agent run --server "$SERVER" --interval-seconds 60 \
  >> "$LOG_FILE" 2>&1 </dev/null &
AGENT_PID=$!
printf '%s\n' "$AGENT_PID" > "$PID_FILE"
chmod 600 "$PID_FILE"
