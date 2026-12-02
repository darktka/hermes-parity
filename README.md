# hermes-parity — a portable Vibe plugin for Hermes-Agent-style memory

Vibe CLI has no persistent memory. This plugin adds it via the open
[Agent Plugins 1.0](https://agent-plugins.org) format, so it installs into
`~/.vibe/plugins/` (or any Agent Plugins–compatible client) as one directory.

All plugin state lives under `$VIBE_HOME/memory/` (default `~/.vibe/memory/`)
— the Mnemosyne SQLite DB included — so the plugin is self-contained.
macOS and Linux only (hooks run `python3`, the MCP launcher runs `sh`).

## Memory backends

Chosen at install (`sh install.sh --memory auto|mnemosyne|local`, or the
interactive prompt), stored in `~/.vibe/memory/backend.conf`, overridable at
runtime with the `HERMES_PARITY_MEMORY` env var:

| Mode | Behavior |
|---|---|
| `auto` (default) | Mnemosyne when it works; falls back to the local files (`USER.md` + `MEMORY.md`) when it is missing, erroring, or returns nothing |
| `mnemosyne` | Mnemosyne only; hooks silently no-op when it is absent (previous behavior) |
| `local` | Local files only; Mnemosyne is never called and the plugin's Mnemosyne MCP server is disabled at install |

Fallback details (`auto`): a failed Mnemosyne call (missing binary, error,
timeout) is remembered in `~/.vibe/memory/mnemosyne-health.json` for 10
minutes, so a broken backend cannot stall every turn; the session-start hook
injects `USER.md` (hand-edited profile) and `MEMORY.md` (distilled facts)
instead. Mnemosyne is retried after the TTL, so the fallback self-heals.

## What it does

- **Mnemosyne MCP server** (`mcp.json`): `mnemosyne_remember` /
  `mnemosyne_recall` / `mnemosyne_forget` tools — SQLite-backed hybrid
  vector+FTS memory, fully local, DB at `~/.vibe/memory/mnemosyne.db`.
- **Auto recall** (`pre_agent` + `session_start` hooks): relevant memories are
  injected as hidden context before each turn — like Hermes' `pre_llm_call`
  memory. In `local`/fallback mode the session-start hook injects
  `USER.md` + `MEMORY.md` once per session instead.
- **Auto capture** (`post_agent` hook): each turn's gist is stored back
  (Mnemosyne modes); raw session notes are captured in every mode.
- **Distillation** (`scripts/memory_distill.sh` + launchd/cron/systemd):
  compresses raw session notes into `~/.vibe/memory/MEMORY.md` (declarative
  facts, char-bounded) and surfaces candidate skill patches.
- **Session log** and a **Hermes-principles system prompt** (`references/`).
- **Skill**: `skills/hermes-parity/SKILL.md` so the agent knows it's installed.

## Layout

```
hermes-parity/
├── plugin.json                          # Agent Plugins 1.0 manifest
├── mcp.json                             # mnemosyne stdio MCP server
├── install.sh                           # installer with backend choice
├── skills/hermes-parity/SKILL.md        # agent-facing docs
├── references/hermes-system-prompt.md   # drop-in system prompt
├── scripts/
│   ├── memory_backend.py                # modes, fallback, health, DB location
│   ├── install_scheduler.sh             # launchd (macOS) / systemd timer (Linux)
│   ├── memory_distill.sh                # raw.log -> MEMORY.md + skill-patches
│   ├── mnemosyne_mcp.sh                 # MCP launcher + DB location resolution
│   ├── vibe_transcript_crawler.py       # shared journal parser (session-dir schema)
│   └── ... (7 hook scripts)
└── ai.mistral.vibe/hooks.toml           # THE hook list — all 8, using $PLUGIN_ROOT

~/.vibe/memory/                          # plugin state (self-contained)
├── backend.conf                         # auto | mnemosyne | local
├── USER.md                              # hand-edited profile (local backend)
├── MEMORY.md                            # distilled durable facts
├── raw.log                              # raw session notes
├── mnemosyne.db                         # Mnemosyne DB (default location)
└── shared/mnemosyne.db                  # Mnemosyne shared-surface DB
```

**Single source of truth.** Hooks are defined only in
`ai.mistral.vibe/hooks.toml` and reference `$PLUGIN_ROOT/scripts/...`
(vibe exports `PLUGIN_ROOT` to hook processes). There is deliberately NO
`~/.vibe/hooks/` tree — a second copy of these scripts drifts out of sync and
makes every hook fire twice. Updating this directory is enough.

## Install

```sh
git clone https://github.com/darktka/hermes-parity.git /tmp/hermes-parity && sh /tmp/hermes-parity/install.sh
# or: sh install.sh --memory local ~/.vibe     # pick the backend non-interactively
pipx install "mnemosyne-memory[all]"    # memory backend (auto/mnemosyne modes)
```

Running `sh install.sh` without `--memory` on a terminal prompts for the
backend; non-interactive installs default to `auto`. Switch later with
`sh install.sh --memory <mode>` (idempotent) or by editing
`~/.vibe/memory/backend.conf`, then restart or `/reload-plugins`.

Vibe auto-discovers `~/.vibe/plugins/*/plugin.json` — no config edit needed.

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `HERMES_PARITY_MEMORY` | `backend.conf` value, else `auto` | force backend mode |
| `HERMES_PARITY_SESSION_QUERIES` | generic queries | `;`-separated recall queries for the session-start hook |
| `MNEMOSYNE_BIN` | PATH, Hermes venv, `~/.local/bin` | path to the mnemosyne executable |
| `MNEMOSYNE_DB_PATH` | unset | point at an existing DB (e.g. share with Hermes at `~/.hermes/mnemosyne/data/mnemosyne.db`); must be an ABSOLUTE path naming a file called `mnemosyne.db`. The mnemosyne CLI ignores this variable itself, so the plugin translates it into `MNEMOSYNE_DATA_DIR` (the DB's directory). |
| `MNEMOSYNE_DATA_DIR` / `MNEMOSYNE_SHARED_DB_PATH` | `$VIBE_HOME/memory` (and `…/shared/mnemosyne.db`) | the raw knobs, if you prefer setting them yourself |

Put env vars in `~/.vibe/.env` (loaded at startup) or your shell —
dotenv values are NOT shell-expanded, so `$HOME` stays literal: use absolute
paths.

## Verified on Vibe 3.1.5 (2026-12-02)

- plugin loads with no manifest warnings; hooks fire once (plugin + user copies
  would double-fire — keep them only in the plugin)
- `pre_agent` injection confirmed in the session journal (memory text lands in
  the user message with `vibe.hookContext` meta)
- `mcp_mnemosyne.*` tools callable in-session
- Mnemosyne DB location: CLI (`store`/`recall`) and MCP server both honor
  `MNEMOSYNE_DATA_DIR`, and an MCP `remember` is visible to CLI `recall` on
  the same data dir (same-DB cross-check, mnemosyne-memory 4.0.0)
- fallback paths: missing binary in `auto`/`local` mode injects `USER.md` +
  `MEMORY.md` without touching Mnemosyne; `local` mode never calls it
