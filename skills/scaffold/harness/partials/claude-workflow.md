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
3. **Verify** with `/verify` before calling anything done. For anything bigger than a small fix,
   also ask the `verifier` subagent (`.claude/agents/verifier.md`) for a fresh-context check.

## Guardrails

Hooks in `.claude/hooks/` run on every edit: they block changes to `.env` files and lockfiles and
format the edited file. If an edit is blocked, follow the message instead of working around it.
For a bug fix, create `.claude/guard-tests.on` to also block edits to test files (write the failing
test first, commit it, then fix the code); delete the file when the fix is done.
