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

{{VERIFY_LIST}}

<!-- if:standard -->
Run them with `/verify`.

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

## Stack gotchas

{{GOTCHAS}}
<!-- if:standard -->

## Workflow with Claude Code

1. **Plan first.** For anything bigger than a small fix, run `/plan-feature <what you want>`.
   Claude reads this file and `docs/architecture.md`, then writes a plan before touching code.
<!-- if:full -->
   The plan is saved as a spec in `specs/`; review and edit it before saying "go".
<!-- endif -->
2. **Implement** following the plan and the existing patterns.
3. **Verify** with `/verify` before calling anything done.
<!-- endif -->
<!-- if:team -->

## Team

Module ownership, branch naming and the pull request flow are in `docs/team.md`. Before changing
code in a {{UNIT_SINGULAR}} you do not own, check the table there and mention the owner in the PR.
<!-- endif -->
