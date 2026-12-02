#!/usr/bin/env python3
"""Shared memory-backend logic for the hermes-parity hooks.

Everything the plugin touches lives under $VIBE_HOME/memory (default
~/.vibe/memory), so the plugin is self-contained:

  MEMORY.md            distilled durable facts (distiller output)
  USER.md              hand-edited user profile (local backend)
  raw.log              raw session notes (capture hook output)
  backend.conf         chosen backend: auto | mnemosyne | local
  mnemosyne.db         Mnemosyne SQLite DB (default location)
  shared/mnemosyne.db  Mnemosyne shared-surface DB (mcp_*_shared_* tools)
  mnemosyne-health.json  transient 'backend broken' marker (auto mode)

Backend selection (first match wins):
  1. HERMES_PARITY_MEMORY env var: auto | mnemosyne | local
  2. $VIBE_HOME/memory/backend.conf
  3. auto

Modes:
  auto       Mnemosyne when it works; local files (USER.md + MEMORY.md) when
             it is missing, erroring, or returned nothing.
  mnemosyne  Mnemosyne only; silent no-op when absent (previous behaviour).
  local      Local files only; Mnemosyne is never called.

Mnemosyne location resolution (kept in sync with scripts/mnemosyne_mcp.sh):
  MNEMOSYNE_DATA_DIR  >  dirname(MNEMOSYNE_DB_PATH)  >  $VIBE_HOME/memory
The mnemosyne CLI ignores MNEMOSYNE_DB_PATH itself, so an override is
translated into MNEMOSYNE_DATA_DIR; the DB file must be named mnemosyne.db.
MNEMOSYNE_SHARED_DB_PATH defaults to <data_dir>/shared/mnemosyne.db.

In auto mode a failed Mnemosyne call is remembered in mnemosyne-health.json
for HEALTH_TTL seconds, so a broken backend cannot stall every turn while
local memory covers for it. Failures are recorded in every mode; only auto
consults the marker.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HEALTH_TTL = 600  # seconds a failed backend is skipped in auto mode

MODES = ("auto", "mnemosyne", "local")


def vibe_home() -> Path:
    return Path(os.environ.get("VIBE_HOME") or os.path.expanduser("~/.vibe"))


def memory_dir() -> Path:
    return vibe_home() / "memory"


def resolve_mode() -> str:
    """auto | mnemosyne | local, from env var or backend.conf."""
    mode = os.environ.get("HERMES_PARITY_MEMORY", "").strip().lower()
    if not mode:
        try:
            mode = (memory_dir() / "backend.conf").read_text(encoding="utf-8").strip().lower()
        except OSError:
            mode = ""
    return mode if mode in MODES else "auto"


# ---------------------------------------------------------------- local files

def _read_capped(path: Path, cap: int) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    if len(text) > cap:
        text = text[:cap].rstrip() + "\n… (truncated)"
    return text


def local_context(user_cap: int = 1200, memory_cap: int = 1800) -> str:
    """USER.md + MEMORY.md formatted for hidden additional_context."""
    user = _read_capped(memory_dir() / "USER.md", user_cap)
    mem = _read_capped(memory_dir() / "MEMORY.md", memory_cap)
    if not user and not mem:
        return ""
    parts = []
    if user:
        parts.append("USER.md (hand-edited profile):\n" + user)
    if mem:
        parts.append("MEMORY.md (distilled durable facts):\n" + mem)
    return (
        "Local memory files from " + str(memory_dir()) + ":\n\n"
        + "\n\n".join(parts)
    )


# ------------------------------------------------------------- mnemosyne side

def mnemosyne_bin() -> str:
    """Resolve the mnemosyne executable (same chain as mnemosyne_mcp.sh)."""
    override = os.environ.get("MNEMOSYNE_BIN", "").strip()
    if override:
        return override
    found = shutil.which("mnemosyne")
    if found:
        return found
    for cand in (
        Path.home() / ".hermes/hermes-agent/venv/bin/mnemosyne",
        Path.home() / ".local/bin/mnemosyne",
    ):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return "mnemosyne"  # last resort: let the spawn fail loudly into fallback


def mnemosyne_locations() -> tuple[Path, Path]:
    """(data_dir, shared_db_path) per the resolution order above."""
    data_dir = os.environ.get("MNEMOSYNE_DATA_DIR", "").strip()
    db_path = os.environ.get("MNEMOSYNE_DB_PATH", "").strip()
    if not data_dir and db_path:
        p = Path(db_path).expanduser()
        if p.name != "mnemosyne.db":
            print(
                "hermes-parity: MNEMOSYNE_DB_PATH must name a file called "
                f"mnemosyne.db (got {p.name}); ignoring the override",
                file=sys.stderr,
            )
        else:
            data_dir = str(p.parent)
    if not data_dir:
        data_dir = str(memory_dir())
    shared = os.environ.get("MNEMOSYNE_SHARED_DB_PATH", "").strip()
    if not shared:
        shared = str(Path(data_dir) / "shared" / "mnemosyne.db")
    return Path(data_dir), Path(shared)


def mnemosyne_env() -> dict:
    """Environment for mnemosyne subprocesses, pinned to the resolved DB."""
    env = dict(os.environ)
    data_dir, shared = mnemosyne_locations()
    env["MNEMOSYNE_DATA_DIR"] = str(data_dir)
    env.setdefault("MNEMOSYNE_SHARED_DB_PATH", str(shared))
    return env


def _health_file() -> Path:
    return memory_dir() / "mnemosyne-health.json"


def mnemosyne_is_down() -> bool:
    try:
        state = json.loads(_health_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (
        state.get("status") == "down"
        and time.time() - float(state.get("ts", 0)) < HEALTH_TTL
    )


def mnemosyne_remember_down() -> None:
    try:
        _health_file().parent.mkdir(parents=True, exist_ok=True)
        _health_file().write_text(
            json.dumps({"status": "down", "ts": time.time()}), encoding="utf-8"
        )
    except OSError:
        pass


def mnemosyne_remember_up() -> None:
    try:
        _health_file().unlink(missing_ok=True)
    except OSError:
        pass


def mnemosyne_skip() -> bool:
    """True when mnemosyne must not be called in the current mode."""
    mode = resolve_mode()
    return mode == "local" or (mode == "auto" and mnemosyne_is_down())


def mnemosyne_recall(query: str, top_k: int = 5, timeout: int = 20) -> str:
    """Recall output text, or '' on any failure (health recorded)."""
    if mnemosyne_skip():
        return ""
    try:
        out = subprocess.run(
            [mnemosyne_bin(), "recall", query, str(top_k)],
            capture_output=True, text=True, timeout=timeout,
            env=mnemosyne_env(),
        )
    except Exception:
        mnemosyne_remember_down()
        return ""
    if out.returncode != 0:
        mnemosyne_remember_down()
        return ""
    mnemosyne_remember_up()
    return out.stdout.strip()


def mnemosyne_store(content: str, source: str, importance: str, timeout: int = 15) -> bool:
    if mnemosyne_skip():
        return False
    try:
        out = subprocess.run(
            [mnemosyne_bin(), "store", content, source, importance],
            capture_output=True, text=True, timeout=timeout,
            env=mnemosyne_env(),
        )
    except Exception:
        mnemosyne_remember_down()
        return False
    if out.returncode != 0:
        mnemosyne_remember_down()
        return False
    mnemosyne_remember_up()
    return True
