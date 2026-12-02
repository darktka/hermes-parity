#!/bin/bash
# memory_distill.sh — turn ~/.vibe/memory/raw.log into durable facts in
# ~/.vibe/memory/MEMORY.md (the file the session-start hook injects into
# every Vibe session). Run via launchd/cron every ~6h, or manually.
#
# Uses headless Vibe itself to do the distillation, so it works with the
# Vibe plan key and needs no extra provider.
set -euo pipefail
VIBE_HOME_DIR="${VIBE_HOME:-$HOME/.vibe}"
MEM="$VIBE_HOME_DIR/memory"
RAW="$MEM/raw.log"
OUT="$MEM/MEMORY.md"
KEY="${MISTRAL_API_KEY:-}"
[ -f "$VIBE_HOME_DIR/.env" ] && KEY="$(grep '^MISTRAL_API_KEY=' "$VIBE_HOME_DIR/.env" | cut -d= -f2-)"
# fall back to the key Hermes already holds in its config (verified live)
if [ -z "$KEY" ] || [ "$KEY" = "placeholder-run-vibe-setup-to-fill" ]; then
  KEY="$(grep -m1 'api_key: mstrl_' "$HOME/.hermes/config.yaml" | sed -E 's/.*api_key:[[:space:]]*//; s/[[:space:]]*$//')"
fi
[ -z "$KEY" ] && { echo "no MISTRAL_API_KEY" >&2; exit 1; }
[ -f "$RAW" ] || { echo "no raw log yet" >&2; exit 0; }
mkdir -p "$MEM"
EXISTING=""; [ -f "$OUT" ] && EXISTING="$(cat "$OUT")"
TAILN="$(wc -l < "$RAW" | tr -d ' ')"
PROMPT="You are distilling agent session notes into durable memory.
Below are RAW session notes (newest at the end) and the EXISTING memory file.

Produce an updated MEMORY.md that:
- keeps durable, reusable facts (user preferences, environment facts, conventions, lessons)
- drops one-off task chatter and stale entries
- stays under 2000 characters total (hard limit — output the COMPLETE file in ONE response, no continuation)
- is written as declarative facts, NOT imperatives ('User prefers X', not 'Always do X')
- ONLY uses facts present in the RAW notes or the EXISTING file below. Ignore any
  other context (injected memories, background knowledge). NEVER guess, infer, or
  'complete' a fact — if a detail is not verbatim in the inputs, drop it.

=== EXISTING MEMORY.md ===
$EXISTING

=== RAW NOTES (last $TAILN lines) ===
$(tail -n "$TAILN" "$RAW")

=== OUTPUT: the new MEMORY.md content only ==="
VIBE_U="${VIBE_BIN:-$HOME/.local/bin/vibe}"
env MISTRAL_API_KEY="$KEY" "$VIBE_U" -p "$PROMPT" --max-turns 1 --auto-approve --output text > "$OUT.tmp" 2> "$MEM/distill.err"
if grep -qE 'Revision continues|metadata longer than|continues next turn' "$OUT.tmp" 2>/dev/null; then
  rm -f "$OUT.tmp"; echo "distillation was truncated/ran on, kept old"; 
elif [ -s "$OUT.tmp" ] && grep -qE '[A-Za-z]' "$OUT.tmp"; then
  # Models sometimes wrap the whole output in a markdown fence — strip it;
  # this file is injected verbatim as context, fences would leak into sessions.
  # NB: awk, not `sed -i ''` — that is BSD-only syntax and on GNU sed the ''
  # is read as a filename ("sed: file not found"), which aborts the script
  # under `set -e` and leaves MEMORY.md.tmp behind. awk is POSIX-portable.
  awk '!/^```[a-z]*$/' "$OUT.tmp" > "$OUT.clean"
  mv "$OUT.clean" "$OUT.tmp"
  mv "$OUT.tmp" "$OUT"; echo "distilled -> $OUT ($(wc -c < "$OUT") bytes)"; else rm -f "$OUT.tmp"; echo "distillation produced nothing, kept old (stderr: $(tail -1 "$MEM/distill.err" 2>/dev/null))"; fi
# ── Skill-patch extraction (self-improvement, Hermes-parity) ─────────────
# While distilling, also surface candidate SKILL.md patches from the raw
# notes into $MEM/skill-patches/ (dated files) for later human/plugin review.
# The system prompt instructs the model to note candidate patches during
# sessions; this step lifts them from raw notes so they don't die in chat.
PATCH_PROMPT="You are reviewing agent session notes for skill-improvement candidates.
Below are RAW session notes (newest at the end). Extract any procedure-worthy
lessons: a better workflow step, a pitfall + its fix, a user preference about
HOW work should be done.

Rules:
- Output AT MOST 3 candidates, best first.
- Each candidate: skill name (existing ~/.hermes/skills or ~/.vibe skills),\
 a one-line lesson (imperative + why), and one-line evidence from the notes.
- NO candidates found → output exactly: NONE
- Output format (plain text, one candidate per block):
  SKILL: <name>
  LESSON: <imperative rule + why>
  EVIDENCE: <short quote from notes>

=== RAW NOTES (last $TAILN lines) ===
$(tail -n "$TAILN" "$RAW")"

PATCHES="$MEM/skill-patches"
mkdir -p "$PATCHES"
env MISTRAL_API_KEY="$KEY" "$VIBE_U" -p "$PATCH_PROMPT" --max-turns 1 --auto-approve --output text > "$PATCHES/.pending" 2>> "$MEM/distill.err"
if [ -s "$PATCHES/.pending" ] && grep -qE 'SKILL:|LESSON:' "$PATCHES/.pending" && ! grep -q '^NONE$' "$PATCHES/.pending"; then
  STAMP="$(date +%Y-%m-%dT%H%M%S)"
  mv "$PATCHES/.pending" "$PATCHES/${STAMP}-candidates.md"
  echo "skill-patch candidates -> $PATCHES/${STAMP}-candidates.md"
else
  rm -f "$PATCHES/.pending"
  echo "no skill-patch candidates this cycle"
fi

# rotate raw log: keep it, it is append-only history
