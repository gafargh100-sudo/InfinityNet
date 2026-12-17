#!/data/data/com.termux/files/usr/bin/bash
# Install the combined backend + agent launcher for Termux:Boot.
set -eu
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BOOT_DIR="$HOME/.termux/boot"
BOOT_FILE="$BOOT_DIR/10-infinitynet-stack"
mkdir -p "$BOOT_DIR"
cat > "$BOOT_FILE" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
exec bash "$REPO_DIR/scripts/android/termux-boot-stack.sh"
EOF
chmod 700 "$BOOT_FILE"
mkdir -p "$HOME/.config/infinitynet"
chmod 700 "$HOME/.config/infinitynet"
printf 'Installed: %s\n' "$BOOT_FILE"
printf 'Repository: %s\n' "$REPO_DIR"
printf '%s\n' "The boot hook starts Gunicorn first, waits for /api/health, then starts the device agent."
