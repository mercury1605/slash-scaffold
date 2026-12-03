# Working as a team

This project is split into {{UNITS}} so that each person can own one part and work in parallel.

## Ownership

Fill in one owner per {{UNIT_SINGULAR}}. The owner reviews every pull request that touches it and
keeps its tests green. Add a row when you create a new {{UNIT_SINGULAR}}.

{{OWNERSHIP_TABLE}}

Optional: turn this table into a `.github/CODEOWNERS` file so GitHub requests reviews
automatically, for example `{{UNIT_PATH_EXAMPLE}} @github-username`.

## Branches and commits

- Never commit directly to `main`. One branch per change: `feat/<short-name>`,
  `fix/<short-name>`, `docs/<short-name>`.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):
  `feat(tasks): add due dates`, `fix(health): report database errors`.
- Keep pull requests small (ideally under 400 changed lines). Split large work.

## Pull requests

1. Run `/verify` (or the commands in `CLAUDE.md`) before opening the PR.
2. Fill in the pull request template; link the spec or issue.
3. Request a review from the owner of every {{UNIT_SINGULAR}} you touched.
4. Merge only when CI is green and at least one teammate approved.

## Working in parallel with Claude Code

- Each person works on their own branch. To run several Claude sessions on one machine, use a
  separate git worktree per branch: `git worktree add ../{{PROJECT_NAME}}-<name> -b feat/<name>`.
- Agree on shared pieces first (database schema, shared helpers, API contracts) and change them
  in their own small PR, because everyone depends on them.
- Claude follows `CLAUDE.md` for everyone, so team-wide rules belong there, not in personal prompts.
