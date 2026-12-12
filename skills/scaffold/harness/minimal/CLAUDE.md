# {{PROJECT_NAME}}

{{STACK_NAME}}. Architecture: **{{ARCH_NAME}}**. Set up with
[slash-scaffold](https://github.com/mercury1605/slash-scaffold); choices are recorded in
`scaffold.lock.json`.

{{DEV_LINE}}
{{EXTRA_URLS}}
- Database: {{DATABASE}}

## Commands

{{COMMANDS_TABLE}}

## Definition of done

A change is done only when all of these pass, in this order:

{{VERIFY_LIST_HEALTHY}}

<!-- if:standard -->
<!-- if:claude -->
Run them with `/verify`, and paste the output when you report the task done.
<!-- endif -->
<!-- if:agents -->
Run them with the `verify` skill, and paste the output when you report the task done.
<!-- endif -->

<!-- endif -->
Never make a check pass by deleting or skipping tests, adding `skip`/`only`, adding lint-disable or
type-ignore comments, or loosening compiler, linter or test settings. Fix the code instead. If a
check cannot pass, stop and explain why.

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

<!-- if:claude -->
## Things Claude gets wrong
<!-- endif -->
<!-- if:agents -->
## Things agents get wrong
<!-- endif -->

{{GOTCHAS}}
<!-- if:standard -->
<!-- if:claude -->
- When Claude makes the same mistake twice, add a one-line correction here so the next session
  does not repeat it. Keep this file under a page: delete lines that went stale.
<!-- endif -->
<!-- if:agents -->
- When an agent makes the same mistake twice, add a one-line correction here so the next session
  does not repeat it. Keep this file under a page: delete lines that went stale.

## Workflow

1. **Plan first.** For anything bigger than a small fix, use the `plan-feature` skill: it saves a
   plan as a spec in `specs/`. Review it before implementing.
<!-- if:full -->
   For a new feature, start one step earlier with the `capture-intent` skill, which writes a short
   file in `intent/`.
<!-- endif -->
2. **Implement** following the plan and the existing patterns.
3. **Verify** with the `verify` skill; for anything bigger than a small fix, also use the
   `verifier` skill in a new session.

## Protected files

Do not edit `.env` files or lockfiles by hand, and format every file you edit.
<!-- endif -->

<!-- if:claude -->
{{CLAUDE_WORKFLOW}}
<!-- endif -->
<!-- endif -->
<!-- if:team -->

## Team

Module ownership, branch naming and the pull request flow are in `docs/team.md`. Before changing
code in a {{UNIT_SINGULAR}} you do not own, check the table there and mention the owner in the PR.
<!-- if:agents -->

Write and test migrations locally, but never run deploy or publish commands or apply migrations to a shared database: give the person the command to review.
<!-- endif -->
<!-- endif -->
