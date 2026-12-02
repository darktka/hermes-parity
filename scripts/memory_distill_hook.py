#!/usr/bin/env python3
"""post_agent hook (memory-capture): append this session's turns to the raw
memory log for the scheduled distiller.

Vibe's payload `transcript_path` is the SESSION DIRECTORY, not a file — the
old version open()ed it and silently appended nothing (raw.log starvation,
verified 2026-11-24). Uses vibe_transcript_crawler to extract real
user/assistant turns from the journal records.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_backend import memory_dir
from vibe_transcript_crawler import extract_turns, format_turns

RAW_LOG = str(memory_dir() / "raw.log")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0  # never block the agent on hook failure
    os.makedirs(os.path.dirname(RAW_LOG), exist_ok=True)
    transcript = payload.get("transcript_path") or ""
    turns = extract_turns(transcript)
    if not turns:
        return 0
    body = format_turns(turns[-6:])
    if not body:
        return 0
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(RAW_LOG, "a", encoding="utf-8") as fh:
        fh.write(f"\n=== {ts} (cwd={payload.get('cwd','')}) ===\n")
        fh.write(body + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
