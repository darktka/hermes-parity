#!/usr/bin/env python3
"""Extract user/assistant turns from a Vibe session dir.

CRITICAL pitfall (verified 2026-11-24): the hook payload's `transcript_path`
is the SESSION DIRECTORY (containing journal/*.jsonl), NOT a file — the old
code open()ed it as a file and silently dropped every turn.

Journal schema (unified harness, verified on real sessions):
- action_intent records carry the conversation history:
  shape A: payload.request.model_input.messages.messages[]  {role, content}
  shape B: payload.request.input.user_content[]  {text}     (current turn)
- action_result records carry the assistant output:
  payload.result.result.parts[]  -> {text} or {content:[{text}]}

Older/other harnesses may emit flat {"role","content"} lines; also parsed.
"""
from __future__ import annotations

import json
from pathlib import Path

MAX_TURNS = 14
MAX_TURN_CHARS = 400


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            b.get("text", "") for b in content if isinstance(b, dict)
        )
    return ""


def _chat_items(items):
    for m in items:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        if role in ("user", "assistant"):
            text = _text_of(m.get("content"))
            if text.strip():
                yield role, text


def _history_from_intent(rec):
    """Conversation history snapshot from one action_intent record."""
    req = (rec.get("payload") or {}).get("request") or {}
    turns = []
    mi = req.get("model_input") or {}
    msgs = mi.get("messages")
    inner = msgs.get("messages") if isinstance(msgs, dict) else msgs
    if isinstance(inner, list):
        turns.extend(_chat_items(inner))
    inp = req.get("input") or {}
    uc = inp.get("user_content")
    if isinstance(uc, list):
        text = " ".join(
            b.get("text", "") for b in uc if isinstance(b, dict)
        )
        if text.strip():
            turns.append(("user", text))
    return turns


def _assistant_from_result(rec) -> str:
    """Assistant output text from one action_result record."""
    res = (rec.get("payload") or {}).get("result") or {}
    result = res.get("result") or {}
    parts = result.get("parts")
    if not isinstance(parts, list):
        return ""
    texts = []
    for p in parts:
        if not isinstance(p, dict):
            continue
        text = p.get("text") or _text_of(p.get("content"))
        if text and text.strip():
            texts.append(text)
    return " ".join(texts)


def _records(path: Path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if isinstance(rec, dict):
                    yield rec
    except OSError:
        return


def extract_turns(session_dir) -> list:
    """Return ordered, deduped (role, text) turns from a Vibe session dir.

    `session_dir` is the transcript_path from a hook payload (a directory);
    a plain file path is accepted too.
    """
    p = Path(session_dir)
    files = sorted(p.rglob("*.jsonl")) if p.is_dir() else [p]
    ordered = []   # (role, text) in first-seen order across all journals
    seen = set()
    last_history = []  # newest action_intent history snapshot
    results = []      # assistant outputs in received order

    for jf in files:
        for rec in _records(jf):
            rtype = rec.get("type")
            if rtype == "action_intent":
                snap = _history_from_intent(rec)
                if snap:
                    # only let non-empty snapshots replace the previous one —
                    # a later record without history must not wipe a good snap
                    last_history = snap
            elif rtype == "action_result":
                a = _assistant_from_result(rec)
                if a:
                    results.append(a)
            else:
                # flat chat fallback {"role": "user", "content": ...}
                role = rec.get("role")
                if role in ("user", "assistant"):
                    text = _text_of(rec.get("content"))
                    if text.strip():
                        ordered.append((role, text))

    # Prefer the newest history snapshot (complete, in order), then append
    # any assistant outputs it cannot contain (later results).
    merged = list(last_history) if last_history else ordered
    hist_texts = {t for _, t in merged}
    cutoff = len(merged)
    for a in results:
        if a not in hist_texts:
            merged.append(("assistant", a))

    deduped = []
    seen = set()
    for role, text in merged:
        key = (role, text[:150])
        if key in seen:
            continue
        seen.add(key)
        deduped.append((role, text))
    return deduped[-MAX_TURNS:]


def format_turns(turns) -> str:
    lines = []
    for role, text in turns:
        clean = " ".join(text.split())[:MAX_TURN_CHARS]
        if clean:
            lines.append(f"{role}: {clean}")
    return "\n".join(lines)
