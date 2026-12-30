# Claude Code paths, hooks and versions

What the generated harness relies on in Claude Code, so a change in Claude Code can be checked against
one list. Read on 2026-12-18 from the docs below; update this file in the PR that changes what the
harness uses.

## Minimum version

The generated files are documented for **Claude Code 2.1.295 or later**. The version is written to
`scaffold.lock.json` (`claudeCode.minVersion`, from `MIN_CLAUDE_CODE` in
`skills/scaffold/scripts/write_lock.py`) and to the generated rules file (standard and full harness, from `harness/minimal/CLAUDE.md`).
2.1.295 is the first version with `onFailure` on command hooks, which the safety hooks use. Change all three places together.

## Docs

- Hooks reference: https://code.claude.com/docs/en/hooks
- Changelog: https://code.claude.com/docs/en/changelog

## Files the harness writes

| Path | Purpose |
| --- | --- |
| `CLAUDE.md` | Only in projects where a version up to 0.7.0 generated it: it stays the instructions file. |
| `.claude/rules/slash-scaffold.md` | Commands, definition of done and gotchas, loaded every session. Rules files load next to `CLAUDE.md` or `AGENTS.md`; adding a `CLAUDE.md` would make Claude Code stop reading `AGENTS.md`. |
| `.claude/settings.json` | Permissions, hooks, project-scope plugins. |
| `.mcp.json` | The Atlassian MCP server, only with `tools=jira`. Each person approves it and signs in through `/mcp`. |
| `.worktreeinclude` | Git-ignored files that Claude Code copies into new worktrees. |
| `.claude/hooks/*.py`, `.claude/hooks/config.json` | Hook scripts and their settings. |
| `.claude/agents/*.md` | Subagents (`verifier`). |
| `.claude/skills/*/SKILL.md` | Project skills (`/check`, `/plan-feature`). |
| `.claude/state/` | Hook state (`verify.stamp`), ignored by git. |
| `.claude/*.on` | On-switches a person creates: `guard-tests.on`, `verify-on-stop.on` (commit it to turn the Stop gate on for everyone), `harness-edit.on` (local only, ignored by `.claude/.gitignore`). |

## Hooks

Every hook is a `command` hook that runs a Python script through the launcher in `hook_command()`
(`render_harness.py`), so it works from Git Bash on Windows without `python3`. Exit code 2 blocks and
sends stderr to Claude.
Safety hooks set `onFailure: "block"`, so a crash or a timeout blocks the call. Without Python they exit 0 with a
`systemMessage` warning, so a teammate without Python can still work; the reviewer's guard blocks the reviewer instead.
`onFailure` has no effect on `Stop` hooks.

| Script | Event, matcher | Default | Kind |
| --- | --- | --- | --- |
| `protect_paths.py` | `PreToolUse`, `Edit\|Write\|MultiEdit` | standard, full | safety, `timeout` 30 |
| `format_on_edit.py` | `PostToolUse`, `Edit\|Write\|MultiEdit` | standard, full, only with a formatter (`formatFile`) | quality |
| `block_deploy.py` | `PreToolUse`, `Bash` | team kit | safety, `timeout` 30 |
| `guard_harness.py` | `PreToolUse`, `Edit\|Write\|MultiEdit` | `--hooks guard-harness` | safety, fails closed, `timeout` 30 |
| `stop_verify.py` | `Stop` | `--hooks stop-verify` | quality, fails open, `timeout` 300 |
| `guard_reviewer_bash.py` | `PreToolUse`, `Bash` | `--roles review` | safety, acts only when the input's `agent_type` is `reviewer` (only read-only git), fails closed for the reviewer even without Python, `timeout` 30 |

`scripts/check_harness.py` warns (without failing) when a settings file uses an event outside the list
below, a `prompt` or `agent` hook, a safety hook without `timeout` or `onFailure: "block"`, `jq` or bash-only syntax, or more
than 10 hooks.

Known gaps, planned for wave 2 (`guard_bash`): `protect_paths.py` and `guard_harness.py` do not see
edits made through `Bash` or `NotebookEdit`, so `touch .claude/harness-edit.on` from the shell unlocks
the guard. Until then `guard_harness` is a speed bump, not a security boundary.

The reviewer guard is in `.claude/settings.json`, not in the agent's frontmatter: project subagent
frontmatter hooks are skipped in `-p` sessions and in folders that are not trusted yet, while settings hooks
also run inside subagents and carry `agent_type` (hooks reference, "Common input fields").

The flag files only switch a hook that is registered in `.claude/settings.json`. `/scaffold upgrade`
keeps the recorded `roles` (and registers the reviewer guard) but does not add the opt-in hooks; see `docs/upgrading.md` for registering them by hand.

## Names the docs watch looks for

Every Monday `.github/workflows/docs-watch.yml` runs `scripts/check_docs.py`. It fetches these pages
(`https://code.claude.com/docs/en/<page>.md`), the hook events below, and Atlassian's pages for the Jira recipe (tool names, server address), and opens an
issue when a name is gone, a hook event is new, or Atlassian has a new tool that is about Jira or on by default (of the other
Atlassian products only the default tools that write are followed). It closes the issue when nothing differs any more. It also checks
that a `CLAUDE.md` is still read instead of `AGENTS.md`, while `.claude/rules/` loads alongside it. It compares names, not prose, so
expect a false alarm now and then. When the harness starts to use another name, add it here.

`page#Heading` means only the text under that heading. "Defined" means the name has its own heading or table row there.

| Page | Defined | Mentioned |
| --- | --- | --- |
| `hooks` | | `matcher`, `CLAUDE_PROJECT_DIR` |
| `hooks#Common fields` | `type`, `timeout` | |
| `hooks#Command hook fields` | `command`, `onFailure` | |
| `hooks#Common input fields` | `cwd`, `agent_type` | |
| `hooks#JSON output` | `systemMessage` | |
| `hooks#PreToolUse input` | | `tool_input` |
| `hooks#Bash` | `command` | |
| `hooks#Write` | `file_path` | |
| `hooks#Edit` | `file_path` | |
| `hooks#Stop input` | | `stop_hook_active` |
| `settings-reference` | `permissions.allow`, `permissions.ask`, `permissions.deny`, `hooks`, `disableAllHooks`, `enabledPlugins`, `extraKnownMarketplaces` | |
| `permissions` | | `PowerShell(`, `Read(./.env)`, `Read(!` |
| `tools-reference` | `Read`, `Edit`, `Write`, `Grep`, `Glob`, `Bash`, `PowerShell`, `AskUserQuestion` | |
| `skills#Frontmatter reference` | `name`, `description`, `argument-hint`, `allowed-tools`, `disable-model-invocation` | |
| `skills` | | `.claude/skills/`, `$ARGUMENTS`, `CLAUDE_SKILL_DIR` |
| `sub-agents#Frontmatter reference` | `name`, `description`, `tools`, `model` | `inherit` |
| `sub-agents` | | `.claude/agents/` |
| `memory` | | `.claude/rules/`, `@path`, `/doctor` |
| `mcp` | | `.mcp.json`, `mcpServers`, `"type": "http"` |
| `worktrees` | | `.worktreeinclude`, `--worktree` |

## Hook events

From the hooks reference: `SessionStart`, `Setup`, `UserPromptSubmit`, `UserPromptExpansion`,
`PreSkillShellCommand`, `PreToolUse`, `PermissionRequest`, `PermissionDenied`, `PostToolUse`,
`PostToolUseFailure`, `PostToolBatch`, `Notification`, `MessageDisplay`, `SubagentStart`, `SubagentStop`,
`TaskCreated`, `TaskCompleted`, `Stop`, `StopFailure`, `Interrupt`, `TeammateIdle`, `InstructionsLoaded`,
`ConfigChange`, `CwdChanged`, `DirectoryAdded`, `FileChanged`, `WorktreeCreate`, `WorktreeRemove`,
`PreCompact`, `PostCompact`, `PreModelSwitch`, `PostModelSwitch`, `Elicitation`, `ElicitationResult`,
`SessionEnd`. The same list is `HOOK_EVENTS` in `scripts/check_harness.py`; a test keeps them equal.

Facts the hooks depend on (from the reference):

- Checked in a live session on 2026-12-20: `PostToolUse` has `tool_name`, `tool_input`, `duration_ms`, and
  `agent_type` inside a subagent; `SubagentStop` has `agent_type`; `SessionEnd` has `reason`. `StopFailure`
  was not produced. The rest is not yet checked:

- `timeout` is in seconds; command hooks default to 600.
- `Stop` input has `stop_hook_active`, true while Claude continues because of a stop hook. After 8
  consecutive stop-hook continuations Claude Code ends the turn anyway (`CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`).
- Test fixtures in `tests/fixtures/hooks/` follow the documented payload shape; they were not captured
  from a real session.
