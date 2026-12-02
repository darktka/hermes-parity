---
name: hermes-parity
description: "Hermes-Agent-style memory and habits for Mistral Vibe: Mnemosyne persistent memory (MCP tools + auto recall/store hooks) with a local-file fallback (USER.md + MEMORY.md), Hermes-principles system prompt, session logging. LOAD when the user asks about memory, persistence, or making Vibe behave like Hermes."
---

# Hermes Parity for Vibe

Makes Mistral's Vibe CLI behave more like Hermes Agent: persistent memory
(Mnemosyne), automatic memory recall/injection, session logging, and a
Hermes-principles system prompt.

## Memory backends

Stored in `~/.vibe/memory/backend.conf`, forced with `HERMES_PARITY_MEMORY`:

| Mode | Behavior |
|---|---|
| `auto` (default) | Mnemosyne when it works; local files (`USER.md` + `MEMORY.md`) when it is missing, erroring, or empty |
| `mnemosyne` | Mnemosyne only; silent no-op when absent |
| `local` | Local files only; Mnemosyne never called, MCP server disabled |

All plugin state lives under `$VIBE_HOME/memory/` (Mnemosyne DB at
`~/.vibe/memory/mnemosyne.db`) — self-contained. To share an existing Hermes
DB, set `MNEMOSYNE_DB_PATH` to it (absolute, file named `mnemosyne.db`).

## What you get

| Feature | Mechanism |
|---|---|
| Persistent memory (vector + keyword search, SQLite, local) | [Mnemosyne](https://github.com/mnemosyne-oss/mnemosyne) MCP server (`mnemosyne_remember` / `mnemosyne_recall` / `mnemosyne_forget` tools) |
| Auto-recall before each user turn | `pre_agent` hook `scripts/mnemosyne_pre_agent.py` injects relevant memories as hidden context |
| Auto-recall at session start | `session_start` hook `scripts/mnemosyne_inject.py`; local fallback injects `USER.md` + `MEMORY.md` |
| Auto-capture after each turn | `post_agent` hook `scripts/mnemosyne_capture.py` stores a turn gist (Mnemosyne modes) |
| Raw session log + distilled MEMORY.md | `scripts/memory_distill_hook.py` (post_agent, every mode) + `scripts/memory_distill.sh` (scheduled) |
| Session start/end log | `scripts/session_log.py` |
| Hermes operating principles as system prompt | `references/hermes-system-prompt.md` — use with `--system-prompt-file` or `system_prompt_id` |

## Install

1. `sh install.sh` (prompts for the backend; `--memory auto|mnemosyne|local` non-interactively).
2. Memory backend for `auto`/`mnemosyne`: `pipx install "mnemosyne-memory[all]"`. The MCP server fails gracefully if absent; hooks skip silently or fall back to local files.
3. Optional: schedule distillation — `sh scripts/install_scheduler.sh` (launchd/systemd/cron).
4. Optional: use the Hermes-principles prompt headless:
   `vibe -p "..." --system-prompt-file ~/.vibe/plugins/hermes-parity/references/hermes-system-prompt.md`

## Configuration (env vars read by the scripts)

- `HERMES_PARITY_MEMORY` — force backend mode (`auto` / `mnemosyne` / `local`)
- `HERMES_PARITY_SESSION_QUERIES` — `;`-separated session-start recall queries
- `MNEMOSYNE_BIN` — path to the `mnemosyne` executable (default: PATH, then the Hermes venv, then `~/.local/bin`)
- `MNEMOSYNE_DB_PATH` — share an existing DB (absolute path, file must be named `mnemosyne.db`; translated to `MNEMOSYNE_DATA_DIR`, which is what the CLI honors)

## Files

```
hermes-parity/
├── plugin.json                  # agent-plugins.org 1.0.0 manifest
├── mcp.json                     # mnemosyne MCP server
├── install.sh                   # installer with backend choice
├── skills/hermes-parity/SKILL.md
├── references/hermes-system-prompt.md
├── scripts/                     # hook scripts + memory_backend.py + distiller
└── ai.mistral.vibe/
    └── hooks.toml               # Vibe-native hooks (loaded with PLUGIN_ROOT set)
```
