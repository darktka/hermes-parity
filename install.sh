#!/bin/sh
# install.sh — install the hermes-parity plugin into any Vibe home.
# Usage:  sh install.sh [--memory auto|mnemosyne|local|ask] [target-vibe-home]
#                                                          (default: ~/.vibe)
#
# Memory backend (written to <vibe-home>/memory/backend.conf, overridable at
# runtime with the HERMES_PARITY_MEMORY env var):
#   auto        Mnemosyne when it works; local files (USER.md + MEMORY.md)
#               as fallback when it is missing, erroring or empty  [default]
#   mnemosyne   Mnemosyne only (hooks silently no-op when absent)
#   local       local files only; disables the plugin's Mnemosyne MCP server
# "ask" (or no --memory flag on a terminal) prompts interactively.
#
# Idempotent and NON-DESTRUCTIVE:
#   - running it from the already-installed directory is a no-op (it will
#     NOT delete its own source — that bug destroyed a user's install once:
#     SRC == DEST made `rm -rf "$DEST"` delete the script's own directory
#     before the copy could run).
#   - otherwise it stages a full copy first and only then swaps it in.
set -eu

MODE_FLAG=""
TARGET=""
while [ $# -gt 0 ]; do
  case "$1" in
    --memory)
      [ $# -ge 2 ] || { echo "--memory needs a value (auto|mnemosyne|local|ask)" >&2; exit 1; }
      MODE_FLAG="$2"; shift 2
      ;;
    --memory=*) MODE_FLAG="${1#--memory=}"; shift ;;
    -h|--help)
      sed -n '2,20p' "$0"; exit 0
      ;;
    *) TARGET="$1"; shift ;;
  esac
done
case "$MODE_FLAG" in
  ""|auto|mnemosyne|local|ask) ;;
  *) echo "unknown --memory value '$MODE_FLAG' (use auto, mnemosyne, local or ask)" >&2; exit 1 ;;
esac

ask_mode() {
  _tries=3
  while [ "$_tries" -gt 0 ]; do
    printf 'Memory backend for this plugin:\n' >&2
    printf '  1) auto        Mnemosyne if available, local files (USER.md + MEMORY.md) as fallback  [default]\n' >&2
    printf '  2) mnemosyne   Mnemosyne only (silent no-op when absent)\n' >&2
    printf '  3) local       Local files only, no Mnemosyne (plugin MCP server disabled)\n' >&2
    printf 'Choice [1-3, Enter = auto]: ' >&2
    if ! read -r _ans; then printf '\n' >&2; echo auto; return; fi
    case "$_ans" in
      ""|1|auto) echo auto; return ;;
      2|mnemosyne) echo mnemosyne; return ;;
      3|local) echo local; return ;;
    esac
    _tries=$((_tries - 1))
  done
  echo auto
}

MODE="$MODE_FLAG"
if [ "$MODE" = "ask" ] || { [ -z "$MODE" ] && [ -t 0 ]; }; then
  MODE="$(ask_mode)"
elif [ -z "$MODE" ]; then
  MODE=auto
  echo "non-interactive install: defaulting memory backend to 'auto'"
  echo "(choose later with: sh install.sh --memory local|mnemosyne|auto [vibe-home])"
fi

SRC="$(cd "$(dirname "$0")" && pwd -P)"
VIBE_HOME_DIR="${TARGET:-${VIBE_HOME:-$HOME/.vibe}}"
mkdir -p "$VIBE_HOME_DIR/plugins"
PLUGINS_DIR="$(cd "$VIBE_HOME_DIR/plugins" && pwd -P)"
DEST="$PLUGINS_DIR/hermes-parity"

case "$SRC" in
  "$DEST")
    echo "already installed at $DEST — skipping copy (idempotent)"
    ;;
  "$DEST"/*)
    echo "refusing to install: source '$SRC' is inside the destination '$DEST'" >&2
    exit 1
    ;;
  *)
    STAGE="$PLUGINS_DIR/.hermes-parity.stage.$$"
    trap 'rm -rf "$STAGE"' EXIT INT TERM
    rm -rf "$STAGE"
    cp -R "$SRC" "$STAGE"
    # a repo clone must not carry its VCS internals into an installed plugin
    rm -rf "$STAGE/.git" "$STAGE/.github"
    # Only remove the live copy once the staged copy is complete, so an
    # interrupted or failed copy can never leave the user with nothing.
    if [ -d "$DEST" ]; then
      rm -rf "$DEST"
    fi
    mv "$STAGE" "$DEST"
    trap - EXIT INT TERM
    echo "installed -> $DEST"
    ;;
esac
chmod +x "$DEST/scripts/"*.sh "$DEST/scripts/"*.py 2>/dev/null || true

# ---- memory backend config (all plugin memory lives under $VIBE_HOME/memory) ----
MEMDIR="$VIBE_HOME_DIR/memory"
mkdir -p "$MEMDIR"
printf '%s\n' "$MODE" > "$MEMDIR/backend.conf"
echo "memory backend: $MODE  ($MEMDIR/backend.conf)"

if [ "$MODE" = "local" ]; then
  if [ -f "$DEST/mcp.json" ]; then
    mv "$DEST/mcp.json" "$DEST/mcp.json.disabled"
    echo "local mode: disabled the Mnemosyne MCP server ($DEST/mcp.json.disabled)"
  fi
  if [ ! -f "$MEMDIR/USER.md" ]; then
    cat > "$MEMDIR/USER.md" <<'USEREOF'
# USER.md — hand-edited user profile (local memory backend)

Stable facts about you, injected at the start of every Vibe session: who you
are, how you like to work, your environment, standing preferences. Keep it
short. MEMORY.md (distilled from session notes by memory_distill.sh) is
injected alongside this file.
USEREOF
    echo "scaffolded $MEMDIR/USER.md — edit it to describe yourself"
  fi
elif [ -f "$DEST/mcp.json.disabled" ]; then
  mv "$DEST/mcp.json.disabled" "$DEST/mcp.json"
  echo "memory backend '$MODE': re-enabled the Mnemosyne MCP server"
fi

echo
echo "Next steps:"
if [ "$MODE" != "local" ]; then
  echo "  1. memory backend:  pipx install 'mnemosyne-memory[all]'   (or set MNEMOSYNE_BIN)"
  echo "     the DB lives inside $MEMDIR/ (mnemosyne.db) — self-contained."
  echo "     To keep sharing an existing Hermes DB instead, set MNEMOSYNE_DB_PATH=<dir>/mnemosyne.db"
  echo "     (ABSOLUTE path, file must be named mnemosyne.db) in ~/.vibe/.env —"
  echo "     dotenv values are NOT shell-expanded (\$HOME stays literal and silently kills the hooks)."
  if [ -f "$HOME/.hermes/mnemosyne/data/mnemosyne.db" ] && [ ! -f "$MEMDIR/mnemosyne.db" ]; then
    echo "     found ~/.hermes/mnemosyne/data/mnemosyne.db: to adopt those memories in the"
    echo "     self-contained DB, stop sessions and copy it (plus any -wal/-shm files) to $MEMDIR/,"
    echo "     or set MNEMOSYNE_DB_PATH to keep using the Hermes DB."
  fi
else
  echo "  1. local memory:    edit $MEMDIR/USER.md (your profile);"
  echo "     MEMORY.md is produced by the distiller from raw session notes (captured in every mode)."
fi
echo "  2. system prompt:    mkdir -p ~/.vibe/prompts"
echo "       cp $DEST/references/hermes-system-prompt.md ~/.vibe/prompts/hermes.md"
echo "       then set system_prompt_id = \"hermes\" in ~/.vibe/config.toml"
echo "     (without the prompts file, config with system_prompt_id = \"hermes\" errors at startup;"
echo "      alternatively leave the default prompt and use --system-prompt-file for headless runs)"
echo "  3. auth:            run 'vibe' once and sign in (keyring), or put MISTRAL_API_KEY in ~/.vibe/.env"
echo "  4. optional: schedule distillation every 6h (keeps MEMORY.md fresh):"
echo "       sh $DEST/scripts/install_scheduler.sh"
if [ "$(uname -s)" = "Darwin" ]; then
  echo "       (installs a launchd user agent; verify with: launchctl print gui/\$(id -u)/com.vibe.memory-distill | grep 'last exit')"
else
  echo "       (installs a systemd user timer, or prints a cron line if systemd is absent;"
  echo "        verify with: systemctl --user list-timers vibe-memory-distill.timer)"
  echo "        keep it running after logout: loginctl enable-linger \${USER:-\$(id -un)})"
fi
echo "       The installer bakes an absolute VIBE_BIN into the job — launchd,"
echo "       systemd and cron all start with a minimal PATH."
echo "  5. verify (hooks fail SILENTLY by design — empty output is indistinguishable from no-op):"
echo "       echo '{\"prompt\":\"test\"}' | python3 $DEST/scripts/mnemosyne_pre_agent.py   # expect JSON with memories or empty-but-clean"
echo "       run one real session, then check ~/.vibe/session-log.md and ~/.vibe/memory/raw.log gained entries"
