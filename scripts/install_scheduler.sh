#!/bin/sh
# install_scheduler.sh — install a 6-hourly memory-distillation job.
# Usage:  sh install_scheduler.sh [--uninstall]
#
#   macOS : launchd user agent  ~/Library/LaunchAgents/com.vibe.memory-distill.plist
#   Linux : systemd user timer  ~/.config/systemd/user/vibe-memory-distill.{service,timer}
#                               (falls back to printing a cron line if systemd is absent)
#
# Idempotent. Detects the vibe binary and bakes an absolute VIBE_BIN into the
# job, because launchd/systemd/cron all start with a minimal PATH.
set -eu

LABEL="com.vibe.memory-distill"
HERE="$(cd "$(dirname "$0")" && pwd)"
DISTILL="$HERE/memory_distill.sh"
[ -f "$DISTILL" ] || { echo "missing $DISTILL" >&2; exit 1; }
chmod +x "$DISTILL"

# Resolve vibe once, absolutely — never rely on the job's PATH.
VIBE_BIN="${VIBE_BIN:-}"
if [ -z "$VIBE_BIN" ]; then
  VIBE_BIN="$(command -v vibe 2>/dev/null || true)"
fi
[ -n "$VIBE_BIN" ] || { echo "cannot find 'vibe' on PATH; set VIBE_BIN=/path/to/vibe" >&2; exit 1; }

UNINSTALL=0
[ "${1:-}" = "--uninstall" ] && UNINSTALL=1

OS="$(uname -s)"

if [ "$OS" = "Darwin" ]; then
  PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
  if [ "$UNINSTALL" = 1 ]; then
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || launchctl unload "$PLIST" 2>/dev/null || true
    rm -f "$PLIST"
    echo "uninstalled $LABEL"
    exit 0
  fi
  mkdir -p "$HOME/Library/LaunchAgents" "$HOME/.vibe/memory"
  cat > "$PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$DISTILL</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>VIBE_BIN</key><string>$VIBE_BIN</string>
    <key>PATH</key><string>/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StartInterval</key><integer>21600</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$HOME/.vibe/memory/distill.log</string>
  <key>StandardErrorPath</key><string>$HOME/.vibe/memory/distill.log</string>
</dict>
</plist>
PLISTEOF
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>/dev/null || launchctl load "$PLIST"
  echo "installed $PLIST"
  echo "verify: launchctl print gui/$(id -u)/$LABEL | grep 'last exit'"
  exit 0
fi

# ---- Linux / other: prefer systemd user timer ----
UNIT_DIR="$HOME/.config/systemd/user"
if command -v systemctl >/dev/null 2>&1 && [ -d "$UNIT_DIR" -o "$UNINSTALL" = 0 ]; then
  if [ "$UNINSTALL" = 1 ]; then
    systemctl --user disable --now vibe-memory-distill.timer 2>/dev/null || true
    rm -f "$UNIT_DIR/vibe-memory-distill.service" "$UNIT_DIR/vibe-memory-distill.timer"
    systemctl --user daemon-reload 2>/dev/null || true
    echo "uninstalled vibe-memory-distill.timer"
    exit 0
  fi
  mkdir -p "$UNIT_DIR" "$HOME/.vibe/memory"
  cat > "$UNIT_DIR/vibe-memory-distill.service" <<SVCEOF
[Unit]
Description=Vibe memory distillation (Hermes parity)

[Service]
Type=oneshot
Environment=VIBE_BIN=$VIBE_BIN
ExecStart=$DISTILL
SVCEOF
  cat > "$UNIT_DIR/vibe-memory-distill.timer" <<TMREOF
[Unit]
Description=Run Vibe memory distillation every 6h

[Timer]
OnBootSec=10min
OnUnitActiveSec=6h
Persistent=true

[Install]
WantedBy=timers.target
TMREOF
  systemctl --user daemon-reload
  systemctl --user enable --now vibe-memory-distill.timer
  echo "installed $UNIT_DIR/vibe-memory-distill.{service,timer}"
  echo "verify: systemctl --user list-timers vibe-memory-distill.timer"
  echo "        journalctl --user -u vibe-memory-distill.service -n 30"
  echo "survive logout: loginctl enable-linger ${USER:-$(id -un)}"
  exit 0
fi

echo "systemd not available — add this cron line (crontab -e):"
echo "0 */6 * * * VIBE_BIN=$VIBE_BIN $DISTILL >> \$HOME/.vibe/memory/distill.log 2>&1"
