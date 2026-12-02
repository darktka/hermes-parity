#!/usr/bin/env python3
"""post_agent hook: after each turn, store a compact gist of the turn into
Mnemosyne working memory. In local mode (or while auto mode considers
Mnemosyne down) this is a no-op; raw session notes are still captured for
the distiller by scripts/memory_distill_hook.py in every mode.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_backend import mnemosyne_store

def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    response = (payload.get("response_text") or "").strip()
    if not response:
        return 0
    gist = " ".join(response.split())[:280]
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    content = f"[vibe {ts}] {gist}"
    mnemosyne_store(content, "vibe-session", "0.5", 15)
    return 0


if __name__ == "__main__":
    sys.exit(main())
