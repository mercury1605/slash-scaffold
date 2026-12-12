# Design: Codex and Antigravity support (`agents=`)

Issue: [#34](https://github.com/mercury1605/slash-scaffold/issues/34). Target: v0.6.0. Status: draft.

## Intent

Student teams and solo developers do not all use the same coding agent. A scaffolded project should give
Codex and Antigravity the same project rules and workflows that Claude Code gets, from one source of truth.

## Goals

- An opt-in `agents=` choice adds Codex and/or Antigravity. Claude Code is always included.
- Shared content lives in `AGENTS.md`; `CLAUDE.md` imports it and adds only Claude-specific parts.
- With the default (Claude only), the generated files are byte-identical to today's.
- `/scaffold upgrade` and retrofit keep the never-overwrite rule and remember the choice.

## Non-goals

- A project without Claude files.
- Guardrail hooks or native subagents for Codex or Antigravity (follow-up issue).
- `.agents/rules/*.md`. The context file is about 4 KB, far from Antigravity's 24,000 byte limit.
- `GEMINI.md`. Antigravity reads `AGENTS.md`; Gemini CLI is not one of the choices.
- Adding an agent to an existing project through `/scaffold upgrade`.
- Codex MCP defaults and scheduled automations.

## Anti-goals

- `AGENTS.md` claiming a protection that only exists as a Claude hook.
- Two hand-maintained copies of the same text.

## Constraints

Offline tests only, Python 3.9+ standard library, defaults run on a laptop with nothing extra, no symlinks
(Windows).

## Approaches

| Approach | Trade-off |
|---|---|
| **1. One template, rendered with tags (chosen)** | One source and unchanged default output; templates get more tags. |
| 2. Always emit `AGENTS.md` | One render path, but changes output for people who chose nothing. |
| 3. Separate templates for multi-agent | Current templates untouched, but the text is duplicated and drifts. |

Chosen with the maintainer: approach 1, and no `.agents/rules/` in 0.6.0.

## Design

### Choice

- Interview key `agents`: comma list of `codex`, `antigravity` (`claude` is accepted and implied).
  Default `claude`, also with `--yes`.
- Asked in Wave 3 as a fourth question, multiSelect "Codex" / "Antigravity"; selecting none means Claude only.
- `render_harness.py --agents <list>`; unknown names are an error that lists the valid ones.

### Output when another agent is chosen

| File | Content | Levels |
|---|---|---|
| `AGENTS.md` | The `CLAUDE.md` template rendered without Claude-only text | all |
| `CLAUDE.md` | `@AGENTS.md` plus the Claude workflow and guardrails sections | all |
| `docs/agents.md` | Where each agent reads rules and skills, how to check they loaded, and that hooks and the `verifier` subagent are Claude-only | all |
| `.agents/skills/<name>/SKILL.md` | A copy of each harness skill, plus `verifier` | standard, full, team |

`.claude/`, `REVIEW.md`, `specs/`, `intent/` and `docs/` are generated as today. Both other agents read
`.agents/skills`, so there is one copy.

### Templates

- The Claude workflow and guardrails sections move to `harness/partials/claude-workflow.md`. The default
  `CLAUDE.md` and the thin `CLAUDE.md` both include it through a placeholder.
- A tag (`claude` / `agents`) selects the wording that differs. In `AGENTS.md`: "Things agents get wrong";
  a short workflow naming the skills, not slash commands; and a plain rule not to edit `.env` files or
  lockfiles by hand, with no mention of hooks.
- References to `CLAUDE.md` as the rules file (skills, `REVIEW.md`, team templates) become a
  `{{CONTEXT_FILE}}` placeholder: `CLAUDE.md` by default, `AGENTS.md` otherwise.
- Other prose that mentions Claude stays as it is.

### Skill copies

Both agents need only `name` and `description` frontmatter, so the copy drops `allowed-tools`,
`argument-hint` and `disable-model-invocation`, and replaces `$ARGUMENTS` with "the user's request".
The `verifier` copy is built from `.claude/agents/verifier.md`; it asks for a fresh session when the agent
cannot provide a clean context, and keeps "report only, do not edit".

This reconciles the issue's "no Codex subagents" with "ship the verifier": it ships as a skill, which can be
tested offline.

### What `/scaffold` writes by hand

Anything `SKILL.md` adds to `CLAUDE.md` after rendering (project-specific rules, the Context7 rules extra)
goes into `AGENTS.md` when another agent is chosen. Plugins chosen with `skills=` stay Claude-only, and
`skills=` has no effect on `.agents/skills`. At the minimal level the team skills are skipped, as their
`.claude/` originals are.

### Lock, upgrade, retrofit

- `scaffold.lock.json` gets `choices.agents` (`write_lock.py`, `references/lockfile.md`).
- `upgrade_project.py` passes it to the renderer. A lock without the key means Claude only.
- Retrofit: existing `AGENTS.md`, `CLAUDE.md` or `.agents/` files get `*.scaffold-proposed` as usual.

### Docs

`SKILL.md`, `references/interview.md`, `README.md` (a table of paths per agent with source links),
`docs/vi/huong-dan.md`, CHANGELOG.

## Tests (offline)

- Every blueprint, architecture and level, with each agent combination: expected files, no template markers,
  deterministic.
- Default render has no `AGENTS.md`, `.agents/` or `docs/agents.md`. Byte-identity with 0.5.1 is checked
  once in the PR by diffing renders from `main` and the branch.
- Skill copies have only `name` and `description`, and no `$ARGUMENTS`.
- `AGENTS.md` and each skill stay under 24,000 bytes; `AGENTS.md` mentions no hooks.
- Upgrade and retrofit keep existing files and the recorded choice.

## Left to the builder

Exact wording of `AGENTS.md` and `docs/agents.md`. Every vendor claim written there (paths, commands to
check loading) must be verified against current vendor docs first; note anything that cannot be.
