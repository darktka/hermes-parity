#!/usr/bin/env python3
"""session_start hook: inject ~/.vibe/memory/MEMORY.md (distilled durable
memory) + the tail of raw notes into the session via a notification-style
message the model sees. Vibe hooks can't inject prompt text directly, so we
write it to a file the system prompt already points at — see
~/.vibe/prompts/hermes.md — and log it here for visibility.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_backend import memory_dir

_VIBE_HOME = Path(os.environ.get("VIBE_HOME") or os.path.expanduser("~/.vibe"))
MEM = str(memory_dir() / "MEMORY.md")
RAW = str(memory_dir() / "raw.log")
LOG = str(_VIBE_HOME / "session-log.md")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    mem = ""
    if os.path.exists(MEM):
        with open(MEM, encoding="utf-8", errors="replace") as fh:
            mem = fh.read().strip()
    raw_tail = ""
    if os.path.exists(RAW):
        with open(RAW, encoding="utf-8", errors="replace") as fh:
            raw_tail = "".join(fh.readlines()[-15:]).strip()
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(f"- [{ts}] **start** session={str(payload.get('session_id',''))[:12]} "
                 f"cwd={payload.get('cwd','')} memory_loaded={'yes' if mem else 'no'}\n")
    # The memory content itself reaches the model because prompts/hermes.md
    # (system_prompt_id=hermes) instructs reading MEMORY.md at session start;
    # here we just verify it exists and log the first line.
    if mem:
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(f"    memory[0]: {mem.splitlines()[0][:120]}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
