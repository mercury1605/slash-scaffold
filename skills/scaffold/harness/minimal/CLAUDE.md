# {{PROJECT_NAME}}

<!-- if:rules -->
Commands and checks for this project, added by [slash-scaffold](https://github.com/mercury1605/slash-scaffold).
Edit this file freely. Where it disagrees with the project's own `CLAUDE.md` or `AGENTS.md`, follow those.

{{DEV_LINE}}
<!-- endif -->
<!-- if:claudemd -->
{{STACK_NAME}}. Architecture: **{{ARCH_NAME}}**. Set up with
[slash-scaffold](https://github.com/mercury1605/slash-scaffold); choices are recorded in
`scaffold.lock.json`.

{{DEV_LINE}}
{{EXTRA_URLS}}
- Database: {{DATABASE}}
<!-- endif -->

## Commands

{{COMMANDS_TABLE}}

## Definition of done

A change is done only when all of these pass, in this order:

{{VERIFY_LIST_HEALTHY}}

<!-- if:standard -->
Run them with `/check`, and paste the output when you report the task done.

<!-- endif -->
Never make a check pass by deleting or skipping tests, adding `skip`/`only`, adding lint-disable or
type-ignore comments, or loosening compiler, linter or test settings. Fix the code instead. If a
check cannot pass, stop and explain why.

<!-- if:claudemd -->
## Architecture

```
{{ARCH_TREE}}
```

Dependency rules:

{{ARCH_RULES}}

**Adding a feature:** {{ADD_FEATURE}}

<!-- if:slice -->
The `tasks` feature is the reference implementation (the "golden slice"): copy its structure,
naming, validation, error handling and tests for every new feature.
<!-- endif -->
<!-- if:standard -->

See `docs/architecture.md` for the reasoning, request flow and decision log.
<!-- endif -->

## Conventions

- **Tests:** {{TESTING}}
- **Database changes:** {{SCHEMA_CHANGE}}
<!-- if:slice -->
- **Errors:** return RFC 9457 Problem Details (`application/problem+json`) using the existing
  helpers; never leak stack traces or internal messages.
<!-- endif -->
<!-- if:noslice -->
- **Errors:** handle errors the way the existing code does; never leak stack traces or internal
  messages to users.
<!-- endif -->
- **Config:** read settings from environment variables with safe defaults; document new ones in
  `.env.example`. Never commit `.env` files or secrets, and never read them unless asked.
- Keep changes small and focused; do not reformat or refactor unrelated code.

<!-- endif -->

## Things Claude gets wrong

{{GOTCHAS}}
<!-- if:rules -->
- Never commit `.env` files or secrets, and never read them unless asked.
<!-- endif -->
<!-- if:standard -->
- When Claude makes the same mistake twice, add a one-line correction here so the next session
  does not repeat it. Keep this file under a page: delete lines that went stale.

## Workflow with Claude Code

1. **Plan first.** For anything bigger than a small fix, run `/plan-feature <what you want>`.
   Claude reads this file and `docs/architecture.md`, then saves a plan as a spec in `specs/`;
   review and edit it before saying "go".
<!-- if:full -->
   For a new feature, start one step earlier with `/capture-intent <idea>`, which writes a short
   file in `intent/`; the spec then records which intent it came from.
<!-- endif -->
2. **Implement** following the plan and the existing patterns. If the code departs from the plan,
   update the plan or spec in the same commit.
3. **Verify** with `/check` before calling anything done. For anything bigger than a small fix,
   also ask the `verifier` subagent (`.claude/agents/verifier.md`) for a fresh-context check.
<!-- if:review -->
4. **Review.** When the change has a spec and the verifier passed, ask the `reviewer` subagent
   (`.claude/agents/reviewer.md`, read-only) to review the diff against the spec. Append its Review
   log line to the spec, fix `needs-changes` findings and review again: at most 2 rounds, then stop
   and ask the user.
<!-- endif -->

## Guardrails

Hooks in `.claude/hooks/` block edits to `.env` files, lockfiles and the paths in `config.json` there.
<!-- if:formatter -->
Another hook formats the file you just edited.
<!-- endif -->
If an edit is blocked, follow the message instead of working around it.
For a bug fix, create `.claude/guard-tests.on` to also block edits to test files (write the failing
test first, commit it, then fix the code); delete the file when the fix is done.
<!-- if:stopverify -->
While `.claude/verify-on-stop.on` exists, the `/check` commands also run when you end a turn that
changed files, and a failure sends you back to fix it. Delete the file to turn this off.
<!-- endif -->
<!-- if:guardharness -->
Edits to `.claude/settings*.json`, `.claude/hooks/`, `.claude/agents/`, `.claude/state/`,
`.claude/skills/check/SKILL.md` and `.claude/verify-on-stop.on` are blocked unless the user creates
`.claude/harness-edit.on` (git-ignored); ask them instead of working around it. The guard covers the
Edit and Write tools only, so it is a speed bump, not a security boundary: never change these files
from the shell either.
<!-- endif -->
The hooks need Claude Code 2.1.295 or later.
<!-- endif -->
<!-- if:team -->

## Team

Module ownership, branch naming and the pull request flow are in `docs/team.md`. Before changing
code in a {{UNIT_SINGULAR}} you do not own, check the table there and mention the owner in the PR.
<!-- endif -->
<!-- if:github -->

## GitHub

Use the `gh` command for issues, pull requests and CI runs. Creating, changing or merging something asks the user first.
<!-- endif -->
<!-- if:jira -->

## Jira

`/ticket PROJ-123` reads a ticket and drafts a spec from it. Tickets are in the `{{JIRA_SERVER}}` MCP server: each
person approves it once and signs in with `/mcp`. Change a ticket only when the user asks for it.
<!-- endif -->
