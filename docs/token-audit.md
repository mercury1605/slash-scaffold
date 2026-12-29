# Token audit

`scripts/audit_tokens.py` reports where a Claude Code session spent tokens. It is offline, read-only and
needs only Python 3.9+.

```bash
python3 scripts/audit_tokens.py --latest                  # newest transcript of the current directory
python3 scripts/audit_tokens.py path/to/session.jsonl     # ~/.claude/projects/<project>/<session>.jsonl
python3 scripts/audit_tokens.py --compare a.jsonl b.jsonl # A/B runs
```

It prints numbers and names (tools, programs, agent types) only. Transcripts themselves are plaintext and
can contain secrets: do not share or commit them.

Usage is counted once per response. Per-tool and per-program numbers split a response evenly over its calls,
so they are estimates. The transcript format is not documented and can change. The stable alternative for a
whole-run total is `claude -p "/scaffold ..." --output-format json`, which returns `usage` (a new, paid run).

## Baseline (measured 2026-12-22)

Existing local sessions, not controlled runs: different plugin versions, and completion was not checked.
None used subagents.

| Scaffold run | Responses | Input | Cache read | Cache write | Output | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| FastAPI monorepo, `harness=full`, `--yes` | 26 | 52 | 2,713,084 | 148,443 | 36,981 | 2,898,560 |
| React SPA, joining a hub | 19 | 38 | 1,890,099 | 111,897 | 22,872 | 2,024,906 |
| FastAPI, joining a hub | 15 | 30 | 1,280,301 | 85,768 | 9,585 | 1,375,684 |
| Interview run, stack not recorded | 20 | 40 | 1,993,647 | 131,496 | 14,002 | 2,139,185 |
| Interview run, NestJS | 13 | 26 | 1,023,755 | 75,523 | 6,945 | 1,106,249 |
| Interview run, stack not recorded | 12 | 26 | 967,439 | 78,956 | 8,383 | 1,054,804 |

| First small feature after a scaffold | |
| --- | --- |
| `minimal` | not measured |
| `standard` | not measured |
| `full` | not measured |

## What this suggests

- Cache reads are about 90% or more of the tokens in every run: the cost is context size times the number of
  responses. Fewer tool turns help, and so does writing less into context: tool output and generated files are
  both re-read on every later response.
- In the `harness=full` run, responses that called Bash account for about half of the tokens spent on tool
  calls (estimate).
- The skill and command text loaded into context is about 20-25k characters in most runs.
- Not measured: what plugin descriptions cost per session (#53), and how these numbers map to a plan's usage
  allowance.
