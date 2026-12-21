# Token audit script (#52)

## Intent
Find where a `/scaffold` run spends tokens, so #53-#55 are decided on numbers.

## Goals
- `scripts/audit_tokens.py`: stdlib, Python 3.9+, offline, read-only.
- Input: a transcript path or `--latest` (current directory); `--compare a.jsonl b.jsonl`.
- Output: tokens (input, cache read, cache write, output) per turn, per tool, per Bash program, per
  subagent, and the top N most expensive turns. Sizes of large loaded blocks when the transcript has them.

## Non-goals / anti-goals
- No change to the interview, renderer or generated projects.
- Never print transcript content or command arguments. No new scaffold runs just to fill the baseline.

## Rules
- One API response spans several lines that repeat `usage`: deduplicate by `message.id`.
- Include `<session>/subagents/*.jsonl`.
- Per-tool numbers split a response's usage evenly across its tool calls; output labels them estimates.
- Unknown fields are ignored; missing usage is reported, not counted as zero.

## Approaches
- Parse the transcript (chosen): per-turn and per-tool detail; schema is unpublished and may change.
- `claude -p --output-format json` only: stable, but whole-run totals and needs a new paid run. Documented
  as the fallback.

## Deliverables
Script, `tests/test_audit_tokens.py`, a redacted fixture (structure and numbers only) in `tests/fixtures/`,
a baseline report in `docs/` (unmeasured cells marked as such), a note that transcripts are plaintext,
a CHANGELOG line.
