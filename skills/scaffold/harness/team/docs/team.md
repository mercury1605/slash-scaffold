# Working as a team

This project is split into {{UNITS}} so that each person can own one part and work in parallel.

## Ownership

Fill in one owner per {{UNIT_SINGULAR}}. The owner reviews every pull request that touches it and
keeps its tests green. Add a row when you create a new {{UNIT_SINGULAR}}.

{{OWNERSHIP_TABLE}}

`.github/CODEOWNERS` already lists these paths. Replace each `@github-username` with the real
owner so GitHub requests their review automatically (for example `{{UNIT_PATH_EXAMPLE}} @github-username`),
and keep the file and this table in sync.

### Protect `main` (once, in GitHub)

A CODEOWNERS file only asks for reviews; branch protection makes them mandatory. In the repository,
go to Settings, Branches, Add branch ruleset (or classic rule) for `main` and turn on:

- Require a pull request before merging, with at least 1 approval.
- Require review from Code Owners.
- Require status checks to pass (pick the CI job) and require branches to be up to date.
- Block force pushes and branch deletion.

This also keeps Claude honest: anything it writes reaches `main` only as a reviewed pull request.

## Branches and commits

- Never commit directly to `main`. One branch per change: `feat/<short-name>`,
  `fix/<short-name>`, `docs/<short-name>`.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):
  `feat(tasks): add due dates`, `fix(health): report database errors`.
- Keep pull requests small (ideally under 400 changed lines). Split large work.

## Pull requests

1. Run `/verify` (or the commands in `{{INSTRUCTIONS_FILE}}`) before opening the PR.
2. Fill in the pull request template; link the spec or issue.
3. Request a review from the owner of every {{UNIT_SINGULAR}} you touched.
4. Merge only when CI is green and at least one teammate approved.

## Working in parallel with Claude Code

- Each person works on their own branch. To run several Claude sessions on one machine, give each
  its own worktree: `claude --worktree feat-<name>` creates a separate checkout on its own branch
  and starts Claude in it, so sessions cannot overwrite each other's files. Plain git works too:
  `git worktree add ../{{PROJECT_NAME}}-<name> -b feat/<name>`. Remove it when the PR is merged:
  `git worktree remove ../{{PROJECT_NAME}}-<name>`.
- Agree on shared pieces first (database schema, shared helpers, API contracts) and change them
  in their own small PR, because everyone depends on them.
- Claude follows `{{INSTRUCTIONS_FILE}}` for everyone, so team-wide rules belong there, not in personal prompts.

## Safety rails and lessons

- `.claude/hooks/block_deploy.py` stops Claude from running deploy, publish and database
  migration commands (for example `vercel deploy`, `alembic upgrade`, `prisma migrate deploy`,
  `terraform apply`). Claude prepares the change and tells you the command; a person runs it after
  review. Add your own patterns under `"blockedCommands"` in `.claude/hooks/config.json`.
- When something breaks and is fixed, run `/postmortem <what happened>`. It writes a blameless
  note to `lessons/`; review and commit it like any other change. Claude reads `lessons/` when it
  investigates, so the team does not repeat the same mistake.
