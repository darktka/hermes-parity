#!/usr/bin/env python3
"""post_agent hook (hermes-memory-nudge): append a one-line note per turn to
~/.vibe/hermes-memory.log — a lightweight cross-session trail.

The hook payload's `transcript_path` is the SESSION DIRECTORY (not a file).
Earlier versions open()ed it as a file and silently wrote nothing; this uses
vibe_transcript_crawler, which understands the journal record schema
(verified 2026-11-24).
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vibe_transcript_crawler import extract_turns

LOG = os.path.join(os.environ.get("VIBE_HOME") or os.path.expanduser("~/.vibe"), "hermes-memory.log")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0  # never block the agent on hook failure
    transcript = payload.get("transcript_path") or ""
    last = ""
    for role, text in reversed(extract_turns(transcript)):
        if role == "assistant":
            last = text
            break
    last = " ".join(last.split())[:300]
    if not last:
        return 0
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cwd = payload.get("cwd", "")
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(f"[{ts}] ({cwd}) {last}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
