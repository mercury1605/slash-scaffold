---
name: metrics
description: Show delivery metrics from git (commit rhythm and size, test coverage of changes, Claude co-authoring, fixes and reverts) and from the local hook log (successful tool calls, blocks, red verify runs). Use when asked how the project is going or before a retro.
allowed-tools:
  - Bash(python3 .claude/scripts/git_metrics.py*)
  - Bash(python .claude/scripts/git_metrics.py*)
---

# Metrics

Run `python3 .claude/scripts/git_metrics.py` from the project root (use `python` if `python3` is not found; add `--days N` to change the 30-day window). It only reads git history and `.claude/logs/hooks.jsonl`.

Then report the numbers as printed and add at most three plain observations, for example "most commits change code without touching tests" or "one commit is far larger than the rest". Say which numbers are too small to mean much when there are fewer than 10 commits. Do not invent causes and do not change any files.
