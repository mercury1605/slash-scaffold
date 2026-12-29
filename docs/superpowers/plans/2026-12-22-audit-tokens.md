# Token Audit Script Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `scripts/audit_tokens.py` reports where a Claude Code session spent tokens (#52).

**Architecture:** One script. `load()` turns a transcript and its subagent files into a plain dict; `render()` and `render_compare()` turn dicts into text. Only numbers and identifiers (tool, program, agent type, block type) leave `load()`.

**Tech Stack:** Python 3.9+ standard library, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-22-audit-tokens-design.md`

## Global Constraints

- Standard library only, Python 3.9+, offline, read-only.
- Never print transcript content or command arguments.
- Deduplicate usage by `message.id`; include `<session>/subagents/*.jsonl`.
- Per-tool and per-program numbers are labelled `estimate`.
- Missing usage is reported, never counted as zero.
- No change to the interview, renderer or generated projects.
- Tests: `python -m unittest discover -s tests -v` (this Windows machine has no `python3`).

## Review Focus

- Truncated or non-JSON line (session still running): skipped and counted.
- Bash command starting with `cd x &&`, `FOO=secret` or a quoted path: program name only, no secret.
- No usage anywhere, or wrong path: clear message, exit code 1.
- Windows console or CRLF file: output stays ASCII, parsing unaffected.
- `--latest` in a directory with no transcripts: message naming the directory searched.

---

### Task 1: Parse and aggregate

**Files:**
- Create: `scripts/audit_tokens.py`
- Create: `tests/fixtures/transcript/session.jsonl`, `tests/fixtures/transcript/session/subagents/agent-a1.jsonl`, `.../agent-a1.meta.json`
- Test: `tests/test_audit_tokens.py`

**Interfaces:**
- Produces: `KEYS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")`
- Produces: `program_name(command: str) -> str`
- Produces: `load(path: Path) -> dict` with `turns: list[dict[str,int]]`, `total: dict`, `tools: dict[str, dict]`, `programs: dict[str, dict]`, `subagents: dict[str, dict]` (keyed `"<agentType> <agent id>"`), `blocks: dict[str,int]` (characters), `responses: int`, `missing_usage: int`, `bad_lines: int`.

A turn starts at each `type=user` record that has no `tool_result` block, no `isMeta` and no `isSidechain`. `tool_use` blocks of one response are spread over several lines: collect them by block `id` under the same `message.id`, then split that response's usage evenly. Tool shares are floats. Subagent usage goes into `total` and `subagents`, not into `turns`. `blocks`: `isMeta` user text is `skill or command text`; attachments of type `instructions`, `skill_listing`, `prompt_snapshot`, `mcp_instructions_delta`, `deferred_tools_delta`, `agent_listing_delta` are keyed by type, sized by `len(json.dumps(attachment))`. Records of other types (`api-request-blob` and so on) are ignored.

- [ ] **Step 1: Cut the fixture from a real session.** Source: the `e2e-mono-todo` transcript (`0ed7b4c0-...jsonl`) under `~/.claude/projects/`. Keep about 3 responses (one split over several lines with 2 tool calls), their tool results, one `isMeta` record, one `instructions` attachment, one subagent response. Rebuild each record from a whitelist (`type`, `isMeta`, `isSidechain`, `message.role/id/usage/content`, `attachment.type`); replace every string value with `x`, ids with `msg_1`/`toolu_1`, Bash commands with `cd /x && TOKEN=SECRET npm test`. Add one truncated last line. Read the finished files before going on: no path, name or prose may remain.

- [ ] **Step 2: Write the failing tests.** Expected numbers are the hand-summed fixture values, one per `message.id`.

```python
def test_usage_counted_once_per_message_id(self)   # total == hand sum, including subagent
def test_tools_split_evenly_and_sum_back(self)     # sum(tools[*][k]) == main usage of responses with tool calls
def test_subagent_keyed_by_agent_type(self)
def test_bad_line_counted_not_fatal(self)          # bad_lines == 1
def test_program_name_hides_arguments_and_env(self)
    # program_name('cd /x && TOKEN=SECRET npm test') == 'npm'
    # program_name('"C:/Program Files/nodejs/npm.cmd" ci') == 'npm'
    # program_name('') == '?'
def test_missing_usage_is_counted(self)            # temp file, assistant line without usage
```

- [ ] **Step 3:** Run `python -m unittest tests.test_audit_tokens -v`. Expected: FAIL (no module).
- [ ] **Step 4: Implement `program_name` and `load`.** `program_name`: split on `&&`, `;`, `|`; skip `cd` segments and leading `NAME=value` words; `shlex.split` (on `ValueError` return `?`); basename without `.exe`/`.cmd`.
- [ ] **Step 5:** Run the tests. Expected: PASS.
- [ ] **Step 6: Commit** `feat: parse Claude Code transcripts for token usage (#52)`

### Task 2: Command line and report

**Files:**
- Modify: `scripts/audit_tokens.py`
- Test: `tests/test_audit_tokens.py`

**Interfaces:**
- Consumes: `load`, `KEYS`.
- Produces: `render(data: dict, top: int = 5) -> str`, `render_compare(a: dict, b: dict) -> str`, `latest_transcript(cwd: Path, root: Path) -> Path | None`, `main(argv: list[str] | None = None) -> int`.

CLI: `audit_tokens.py [PATH] [--latest] [--compare A B] [--top N]`, exactly one of the three inputs. `latest_transcript` looks in `root / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))` for the newest `*.jsonl`; `root` defaults to `~/.claude/projects` in `main`. `render` sections: total, top N turns (by number), tools (estimate), programs (estimate), subagents, loaded blocks (characters), warnings. `render_compare`: total and per-subagent for A, B and B-A.

- [ ] **Step 1: Write the failing tests.**

```python
def test_render_never_prints_content(self)     # 'SECRET' and '/x' not in output; output.isascii()
def test_compare_shows_delta(self)
def test_latest_picks_newest_for_cwd(self)     # temp root, two files, os.utime
def test_no_usage_exits_1(self)                # main([empty_file]) == 1, stderr says "no usage"
def test_missing_path_exits_1(self)
def test_latest_without_transcripts_names_directory(self)
```

- [ ] **Step 2:** Run, expect FAIL.
- [ ] **Step 3: Implement** with `argparse` (mutually exclusive group).
- [ ] **Step 4:** Run `python -m unittest discover -s tests -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: add audit_tokens.py report and compare (#52)`

### Task 3: Baseline and docs

**Files:**
- Create: `docs/token-audit.md`
- Modify: `CHANGELOG.md` (under `## Unreleased`)

- [ ] **Step 1:** Run the script on the local scaffold sessions. Check one by hand: the script total equals the per-`message.id` sum of that file and its subagents.
- [ ] **Step 2:** Write `docs/token-audit.md`: usage of the script; transcripts are plaintext and can hold secrets; fallback `claude -p "/scaffold ..." --output-format json`; baseline table of scaffold turn vs. first later feature per harness level, numbers only, no project names or paths, `not measured` where no session exists.
- [ ] **Step 3:** Add the CHANGELOG line: `- scripts/audit_tokens.py (#52): offline token report for a Claude Code transcript, per turn, tool and subagent, with --compare.`
- [ ] **Step 4:** Run `claude plugin validate . --strict` and the full tests. Expected: both pass.
- [ ] **Step 5: Commit** `docs: add token audit usage and baseline (#52)`
