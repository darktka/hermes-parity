#!/usr/bin/env python3
"""session_start hook: inject memory as hidden additional_context.

Backends (see scripts/memory_backend.py):
  auto/mnemosyne — recall Mnemosyne memories (the same DB the plugin's MCP
                   server uses, under $VIBE_HOME/memory unless overridden).
  local          — inject the local memory files (USER.md + MEMORY.md).
  auto fallback  — if Mnemosyne is missing, erroring, or returned nothing,
                   the local files are injected instead.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_backend import local_context, mnemosyne_recall, resolve_mode

MAX_CHARS = 1800
DEFAULT_QUERIES = [
    "user preferences workflow conventions environment",
    "current projects active work",
    "standing rules lessons learned pitfalls",
]
METADATA_PREFIXES = ("Results", "ID:", "Score:", "---", "===")


def queries() -> list:
    override = os.environ.get("HERMES_PARITY_SESSION_QUERIES", "")
    if override.strip():
        return [q.strip() for q in override.split(";") if q.strip()]
    return DEFAULT_QUERIES


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    mode = resolve_mode()
    context = ""
    if mode == "local":
        context = local_context()
    else:
        blocks = []
        seen = set()
        for q in queries():
            text = mnemosyne_recall(q, 5, 20)
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                if line.startswith("Content:") or not line.startswith(METADATA_PREFIXES):
                    key = line[:80]
                    if key not in seen:
                        seen.add(key)
                        blocks.append(line)
        if blocks:
            context = (
                "Relevant memories from Mnemosyne (shared with Hermes):\n"
                + "\n".join(blocks[:25])
            )[:MAX_CHARS]
        elif mode == "auto":
            context = local_context()
    if context:
        print(json.dumps({
            "decision": "allow",
            "hook_specific_output": {"additional_context": context},
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
