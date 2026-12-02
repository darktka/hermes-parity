#!/bin/sh
# mnemosyne_mcp.sh — portable launcher for the Mnemosyne MCP server.
# Resolves the mnemosyne binary from MNEMOSYNE_BIN, PATH, or a venv fallback,
# then execs `mnemosyne mcp` (stdio). Used by the plugin's mcp.json.
#
# DB location (keep in sync with scripts/memory_backend.py):
#   MNEMOSYNE_DATA_DIR  >  dirname(MNEMOSYNE_DB_PATH)  >  $VIBE_HOME/memory
# The mnemosyne CLI ignores MNEMOSYNE_DB_PATH itself; an override is
# translated into MNEMOSYNE_DATA_DIR (the file must be named mnemosyne.db).
# MNEMOSYNE_SHARED_DB_PATH defaults to <data_dir>/shared/mnemosyne.db.
BIN="${MNEMOSYNE_BIN:-}"
if [ -z "$BIN" ]; then
  if command -v mnemosyne >/dev/null 2>&1; then
    BIN=mnemosyne
  elif [ -x "$HOME/.hermes/hermes-agent/venv/bin/mnemosyne" ]; then
    BIN="$HOME/.hermes/hermes-agent/venv/bin/mnemosyne"
  elif [ -x "$HOME/.local/bin/mnemosyne" ]; then
    BIN="$HOME/.local/bin/mnemosyne"
  else
    echo "mnemosyne not found; set MNEMOSYNE_BIN" >&2
    exit 1
  fi
fi

MEMDIR="${VIBE_HOME:-$HOME/.vibe}/memory"
if [ -z "${MNEMOSYNE_DATA_DIR:-}" ]; then
  if [ -n "${MNEMOSYNE_DB_PATH:-}" ]; then
    case "${MNEMOSYNE_DB_PATH##*/}" in
      mnemosyne.db) MNEMOSYNE_DATA_DIR="$(dirname "$MNEMOSYNE_DB_PATH")" ;;
      *)
        echo "hermes-parity: MNEMOSYNE_DB_PATH must name a file called mnemosyne.db (got ${MNEMOSYNE_DB_PATH##*/}); using $MEMDIR" >&2
        MNEMOSYNE_DATA_DIR="$MEMDIR"
        ;;
    esac
  else
    MNEMOSYNE_DATA_DIR="$MEMDIR"
  fi
fi
export MNEMOSYNE_DATA_DIR
if [ -z "${MNEMOSYNE_SHARED_DB_PATH:-}" ]; then
  export MNEMOSYNE_SHARED_DB_PATH="$MNEMOSYNE_DATA_DIR/shared/mnemosyne.db"
fi

exec "$BIN" mcp "$@"
