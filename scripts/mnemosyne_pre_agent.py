#!/usr/bin/env python3
"""pre_agent hook: on each user turn, recall Mnemosyne memories relevant to
the prompt and append them as additional_context for the model.

Keep it fast: single recall call, short output, hard timeout. In local mode
(or while auto mode considers Mnemosyne down) this is a no-op — the
session_start hook already injected the local memory files once per session.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_backend import mnemosyne_recall

MAX_CHARS = 1200
METADATA_PREFIXES = ("Results", "ID:", "Score:", "---", "===")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    prompt = (payload.get("prompt") or "").strip()
    if not prompt:
        return 0
    query = " ".join(prompt.split()[:40])  # first ~40 words as the recall query
    text = mnemosyne_recall(query, 3, 15)
    if not text:
        return 0
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Content:"):
            lines.append("- " + line[len("Content:"):].strip())
        elif line and not line.startswith(METADATA_PREFIXES) and not line.startswith(" ") and len(line) > 20:
            lines.append("- " + line)
    if not lines:
        return 0
    context = ("Relevant memories from Mnemosyne:\n" + "\n".join(lines[:8]))[:MAX_CHARS]
    print(json.dumps({
        "decision": "allow",
        "hook_specific_output": {"additional_context": context},
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
