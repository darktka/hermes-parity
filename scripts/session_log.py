#!/usr/bin/env python3
"""session_start / session_end hook: append to ~/.vibe/session-log.md."""
import json
import os
import sys
from datetime import datetime, timezone

LOG = os.path.join(os.environ.get("VIBE_HOME") or os.path.expanduser("~/.vibe"), "session-log.md")


def main() -> int:
    event = sys.argv[1] if len(sys.argv) > 1 else "event"
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cwd = payload.get("cwd", "")
    sid = payload.get("session_id", "")[:12]
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    if not os.path.exists(LOG):
        with open(LOG, "w", encoding="utf-8") as fh:
            fh.write("# Vibe session log\n\n")
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(f"- [{ts}] **{event}** session={sid} cwd={cwd}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
