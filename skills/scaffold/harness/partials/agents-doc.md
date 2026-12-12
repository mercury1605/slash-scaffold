# Coding agents

`AGENTS.md` holds the project rules for every agent. `CLAUDE.md` imports it and adds what only
Claude Code has.

<!-- if:codex -->
## Codex

- Rules: `AGENTS.md`, read from the repository root down to the folder you start in (32 KiB limit
  by default).
<!-- if:standard -->
- Skills: `.agents/skills/<name>/SKILL.md`.
<!-- endif -->
- Check it loaded: start Codex at the project root and ask which project instructions it was given.

<!-- endif -->
<!-- if:antigravity -->
## Antigravity

- Rules: `AGENTS.md` in the workspace folder or a parent folder.
<!-- if:standard -->
- Skills: `.agents/skills/<name>/SKILL.md`; in the CLI, `/skills` lists them.
<!-- endif -->
- Check it loaded: in the app, Settings, then your project, then Customizations.

<!-- endif -->
## Claude only

Nothing under `.claude/` (such as project plugins) does anything for other agents.
<!-- if:standard -->
That includes the guardrail hooks, the `verifier` subagent and the pre-approved commands. Other agents
get the rules as text, so review their changes to `.env` files, lockfiles, deploys and migrations
yourself.
<!-- endif -->
