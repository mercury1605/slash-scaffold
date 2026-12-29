# Changelog

## Unreleased

- `/scaffold doctor` (#76, #61): a read-only check of the harness. It reports hooks that cannot work, a Claude Code older than
  `claudeCode.minVersion`, waiting proposals, and generated files that were edited or deleted.
- `/scaffold remove` (#76): shows a plan, asks, then deletes the generated files that still match their hash in
  `scaffold.lock.json`. Edited files, files without a hash (made before 0.8.0) and hooks that your settings still register stay.
- `render_harness.py` reports a `.claude/settings.json` or `.mcp.json` of yours that needs nothing as `alreadyMerged` instead of
  `unchanged`, so a run without a lock file no longer records it as created by `/scaffold` (#76).

## 0.8.0 - 2026-12-29

- **Removed:** `/scaffold` no longer creates projects (#75). The blueprints, the monorepo layout, the sample `tasks` slice,
  the first commit and the arguments `stack`, `arch`, `db`, `pm`, `layout`, `quality`, `depth` and `extras` are gone. In an
  empty folder it now says how to create a project with the framework's own tool, then to run it again. Projects made by
  earlier versions keep working and can still be upgraded; the old code is in tag `v0.7.0`. For the team kit use
  `team=team` instead of `extras=team-kit`; `git=` now only applies to `/scaffold hub`.
- **Changed:** Python 3.9 or later is required. Without it `/scaffold` stops instead of rendering the templates by hand (#75).
- **Changed:** `inspect_project.py` reports the mode `empty` instead of `greenfield` and no `blueprint` any more, and
  `scaffold.lock.json` has no `blueprint` object (#75).
- Dry run first (#72): in an existing project `/scaffold` prints the plan (files to create, files to propose, files
  left alone, the changes to `.claude/settings.json`) and writes only after confirmation or with `--yes`.
  `render_harness.py` has a `--dry-run` option.
- Shorter interview for existing projects (#72): one wave about gotchas, files never to touch and steps that need
  approval. The "Quality gates" and "Example slice" scopes are gone, and plugins are added only with `skills=`.
- `scaffold.lock.json` records a hash per created file (`files.hashes`, #72). `lockVersion` stays 1.
- Rules file (#73, #78): an existing project gets its commands, definition of done and gotchas in
  `.claude/rules/slash-scaffold.md`, without a folder tree or architecture description, and no `CLAUDE.md` any
  more. Claude Code loads the rules file next to `AGENTS.md`, which it stops reading once a `CLAUDE.md` exists.
  A `CLAUDE.md` from an earlier run stays in use. The inspector and `/scaffold upgrade` warn when a `CLAUDE.md` or
  `CLAUDE.local.md`, here or in a parent folder, hides an `AGENTS.md`, and when git ignores `.claude/`.
- Permissions for existing projects (#73): `.claude/settings.json` asks before `git push` and the steps named in the
  interview, and denies reading `.env*` files at any depth except `.env.example` and the like. The edit hook also
  blocks committed `vendor` and generated folders.
- **Renamed:** the generated `/verify` skill is now `/check` (#73), because it hid the `/verify` that comes with Claude
  Code. `/scaffold upgrade` adds `/check`, leaves the old skill and lists the files that still mention it.
- **Removed:** the `/metrics` skill and `git_metrics.py` are no longer generated (#73). Existing copies keep working.
- Safety hooks block the call when they crash or time out (`onFailure: "block"`, #73). Without Python they still only
  warn. `/scaffold upgrade` proposes this for hooks from earlier versions.
- Fix (retrofit): the format hook never ran in an existing project. It is now set up for Prettier, Biome, Ruff, Black
  and gofmt when the project checks the format of all its files without extra flags, and left out otherwise (#73).
- Team tools for existing projects (#74): a new interview question, or `tools=jira,github`. `github` lets Claude read
  issues, pull requests and CI runs with `gh` and asks before changing them. `jira` adds the Atlassian MCP server to
  `.mcp.json`, asks before the tools that change something, and adds `/ticket PROJ-123`, which reads a ticket and
  drafts a spec. The Jira part is not tested against a real Jira site. `/scaffold upgrade` keeps the choice.
- Fix: an existing FastAPI, Next.js or React + Vite project no longer gets notes about code that only our templates had,
  such as `TaskRead` (#75).
- `render_harness.py` enables plugins only when `--skills` names them, and no longer takes `--blueprint-dir`, `--app`,
  `--ci`, `--arch`, `--db`, `--no-slice` or `--no-default-skills` (#75).
- `write_lock.py` accepts `passed` when the only failing checks already failed in the baseline (#75).
- `/scaffold upgrade` no longer needs the blueprints (#75): it inspects the project, also one that slash-scaffold
  created, and keeps the commands of its generated check list. Such a project now gets the same `ask` rule for
  `git push` as an existing one.
- Fix: a `.claude/hooks/config.json` with the wrong structure no longer crashes `protect_paths` and `block_deploy`.
- `.worktreeinclude` (#73): lists the git-ignored `.env*` files, so new Claude Code worktrees start with them.
- Inspector (#72): `inspect_project.py` reports `signals` (generated and vendored folders, `.env*` file names,
  migrations, CI commands, Makefile targets, formatters) within a size limit, and no longer prints a folder tree.
  Checks missing from the project's own config are taken from the Makefile, then from GitHub Actions (only known
  checkers with harmless flags, and only when there is one candidate).
- Fix (retrofit): no invented checks. A `tests/` folder alone no longer means `pytest`, and Maven or Gradle
  projects without a wrapper use `mvn` or `gradle`.
- `scripts/audit_tokens.py` (#52): offline token report for a Claude Code transcript, per turn, tool and
  subagent, with `--compare`. Usage and a first baseline in `docs/token-audit.md`.
- Fix (retrofit): a second run no longer writes a `*.scaffold-proposed` copy of a file that already has the
  same content (listed as `unchanged`), and the files the harness writes (in `docs/`, `specs/`, `intent/`, ...)
  are no longer listed as project structure, modules or code owners.
- Tests (#71): small fixture repositories in `tests/fixtures/repos/`, inspected and rendered twice by
  `tests/test_fixtures.py`. The new `fixtures.yml` workflow also runs their own checks on Linux and Windows.
- `/scaffold upgrade` now writes `<file>.scaffold-proposed` for a generated hook that
  differs from the current one, so fixes reach existing projects without overwriting anything.
- Context hub: `register` fills `url` in `workspace.json` from the service's `origin` remote when it has one
  (usually a retrofit; local paths are skipped, passwords and http(s) userinfo are never written), and `/scaffold` now fills the new service page (and the hub overview, from
  the project description) instead of leaving placeholders.
- Fix: the new service page is written by `hub.py register` (`--purpose`, `--talks-to`, `--commands`),
  after Verify. Editing it needed a permission for a file outside the service folder, so a headless or
  unattended run left the placeholders.
- The pre-flight suggests the context hub when the repository sits next to a hub or looks like one of several.

## 0.7.0 - 2026-12-18

- Fix: the reviewer's Bash guard no longer blocks other sessions when the hook input cannot be read; it
  still blocks when that input mentions `reviewer`.
- New interview question `roles` (#41), asked in a follow-up call after Wave 3: `roles=review` (Standard
  or Full harness, off by default) adds a read-only `reviewer` subagent, a Bash guard hook in
  `.claude/settings.json` that allows only read-only git commands when the hook input's `agent_type` is
  `reviewer` (fails closed, also without Python; `timeout` 30), and a "Review log" section in the spec
  template. Recorded in `scaffold.lock.json` and kept by `/scaffold upgrade`; `roles=none` renders exactly
  the same harness as before. CI renders `roles=review` on one row per stack and in the Windows job.
- Hooks, wave 1 (#44): two opt-in hooks for the standard and full harness, off by default
  (`hooks=stop-verify,guard-harness`, `--hooks` in the renderer). `stop_verify.py` runs the `/verify`
  checks when Claude ends a turn that changed files; `guard_harness.py` blocks edits to
  `.claude/settings*.json`, hooks, agents, hook state and the `/verify` skill until a person creates
  `.claude/harness-edit.on` (git-ignored); it covers Edit and Write only, a speed bump until wave 2.
  Safety hooks now have a `timeout`, `scripts/check_harness.py` warns about risky hook config, the lock
  records `claudeCode.minVersion` (2.1.295), and `docs/claude-code-paths.md` lists the hook events and
  docs. New offline hook tests use full payload fixtures (`tests/fixtures/hooks/`).
- Fix (retrofit): an existing React + Vite project now matches the `react-spa` blueprint and gets its
  React and Vite gotchas (without the ones that only describe the blueprint's own template), and the dev
  URL `http://localhost:5173`.
- The monorepo layout (`layout=monorepo`) is now **stable**: both pairs are green in CI on `main`.
- New, experimental: context hub for services in separate repositories (#38). `/scaffold hub` creates
  `hub/` (rules and index, `workspace.json`, knowledge, contracts, backlog with a sample PBI, and a
  standard-library `scripts/setup.py` that clones or pulls the repositories, regenerates the parent
  `CLAUDE.md` and checks the hub); `/scaffold hub=../hub` registers a service and adds one import line to
  its `CLAUDE.md`. The Wave 2 layout question now asks how many parts the project has first.

## 0.6.0 - 2026-12-12

- New, experimental: monorepo layout. With `fastapi` or `nestjs-api`, `/scaffold` can add a `react-spa`
  web app in the same repository (`apps/api`, `apps/web`), with one root `CLAUDE.md`, `.claude/` and CI
  workflow. `layout=monorepo` or the Layout question; `/scaffold upgrade` keeps it. Not offered for
  existing projects.
- The format hook (`.claude/hooks/format_on_edit.py`) also accepts a list of formatters, one per folder.
- NestJS and FastAPI blueprints allow cross-origin calls from the Vite dev server
  (`http://localhost:5173`), so a `react-spa` frontend connects with only `VITE_API_URL`. Set
  `CORS_ORIGINS` (comma separated) for other origins, or leave it empty to disable CORS.
  Existing projects are not changed by `/scaffold upgrade`, which only updates the harness.

## 0.5.1 - 2026-12-12

- `react-spa` is now **stable**, so `/scaffold` uses its verified reference files instead of the
  experimental fallback.
- Fix (`react-spa`): saved tasks that cannot be parsed are backed up to `tasks.bak` before being
  overwritten, and a failed add keeps what you typed.
- Fix (`/scaffold upgrade`): a lock with `database: null` no longer fails; the `minimal` level no longer
  registers hooks it does not generate; declined plugins stay declined (the lock now records
  `choices.skills`, and older locks get no new plugins); a `*.scaffold-proposed` file you are still
  merging is never overwritten.
- Fix (renderer): without `--db`, a stack with several databases and no `sqlite` is now an error instead of
  a silent first choice.
- Fix (CI): the nightly-failure issue could not be opened, and a registry outage was reported as
  outdated CLI pins.
- CI: GitHub Actions bumped (`checkout`, `setup-python`, `upload-artifact`, `setup-uv` to v7).
- Docs: `docs/handoff.md` (current state, next plan, conventions and lessons) and a pointer to it in
  `.claude/CLAUDE.md`, so a fresh Claude Code session can continue the work.
- Docs: Vietnamese quick guide for solo projects and student teams, `docs/vi/huong-dan.md` (the English docs
  remain the source of truth).
- Tests (no API key needed): `tests/test_skill_md.py` checks that every file `SKILL.md` mentions exists and every
  reference or script is used, each blueprint doc matches its folders and databases, and generated
  project skills and hooks are well formed. These stand in for the paid end-to-end run.
- CI: weekly `pins.yml` runs `scripts/check_pins.py` (newer major of `create-next-app`, `@nestjs/cli`
  or `create-vite` than the blueprint pins) and opens one issue when a major is out or the nightly
  blueprint matrix is red. `dependabot.yml` keeps GitHub Actions versions current monthly.
- Fix: `.gitattributes` forces LF line endings, so a Windows checkout with `core.autocrlf=true` no longer
  renders CRLF blueprint files that fail Verify (`format:check` on `react-spa`).

## 0.5.0 - 2026-12-11

- **React SPA blueprint** (`react-spa`, experimental): React 19, Vite 8, TypeScript 7, Zod, Vitest and
  Testing Library, with feature folders (modular monolith) or layered architecture. It runs on a
  laptop with nothing extra: there is no database, and the golden slice is a tasks screen (add, mark
  done, delete, validation errors) stored in `localStorage` behind a `TaskStore` interface, with a
  static `/health.json`. Set `VITE_API_URL` to switch to `HttpTaskStore`, which uses the same
  `/tasks` contract as the NestJS and FastAPI blueprints, so a frontend and a backend scaffolded
  separately connect with one variable. 11 tests; oxlint and Prettier.
- CI: the verify matrix now has 20 combinations (`react-spa` runs only with `none`), and the
  Windows and harness jobs include `react-spa`.
- `scripts/verify-blueprint.sh` accepts `react-spa`; the interview skips the database question for
  stacks whose only database is `none`.

## 0.4.1 - 2026-12-11

- **Tests only, no behaviour change**: `tests/test_skills.py` checks that the default plugin ids are
  well formed, every third-party marketplace is declared (and none is unused), the skill docs list every
  default plugin, `--skills` parsing handles all variants, merging is idempotent and keeps user choices,
  and the renderer is deterministic and leaves no template markers for every blueprint and level.
- Docs: roadmap now shows v0.1.0 as tagged.

## 0.4.0 - 2026-12-10

- **Skill selection in the interview**: Wave 3 now asks which skill groups to enable (code workflow,
  library docs, UI and design, skill authoring). The choice is passed to the renderer as
  `--skills <comma list|default|none>` and pre-answered with `skills=context7,code-review` etc.
  `--yes` keeps all defaults; `skills=none` still skips them. Only the chosen plugins and their
  marketplaces are written to `.claude/settings.json`.
- **Default skills**: every scaffold now enables `code-review`, `commit-commands`, `context7`,
  `skill-creator`, `ui-ux-pro-max` and `impeccable` as project-scope plugins in
  `.claude/settings.json` (`enabledPlugins` and `extraKnownMarketplaces`). Nothing is written to the
  user's global config; Claude Code asks to install them when the folder is trusted. Opt out with
  `skills=none`. Settings are merged without overriding choices already made, and `/scaffold upgrade`
  merges them in too. The minimal level now also writes `.claude/settings.json` for this.

## 0.3.0 - 2026-12-08

- **Windows**: generated hooks now work on Windows. The hook command picks the first working Python
  launcher (`python3`, `python`, `py`) instead of assuming `python3`, hook files are written with LF
  endings, `protect_paths.py` matches case-insensitively and accepts backslash paths, and
  `format_on_edit.py` finds `.cmd` tools such as `npx`. CI runs the unit tests and a harness check
  on `windows-latest`.
- **Git metrics**: standard and full harnesses add `/metrics` and `.claude/scripts/git_metrics.py`
  (commits and active days, authors, median commit size, share of commits touching tests, Claude
  co-authored share, conventional subjects, fixes and reverts; `--days N`, `--json`). Read-only.
- **`/scaffold upgrade`**: projects scaffolded with an older version get the current harness from
  `scaffold.lock.json`. A dry-run plan comes first; then only missing files are created, conflicts
  become `*.scaffold-proposed` (settings are merged, and the old `python3` hook commands are swapped for the new launcher-picking ones), files from earlier runs are left alone and
  deleted ones stay deleted. The lock gains an `upgrades` history. Offline tests in
  `tests/test_upgrade.py`; the logic is `skills/scaffold/scripts/upgrade_project.py`.
- **Team kit safety** (guide stages 5 and 6):
  - **`.github/CODEOWNERS`** generated from the ownership table, plus branch-protection steps in
  `docs/team.md` that make code-owner review mandatory.
  - **`block_deploy.py` hook** (team + standard or full): blocks deploy, publish and database
  migration commands (Vercel, Fly, kubectl, terraform, alembic, prisma, manage.py migrate, ...);
  extend with `blockedCommands` in `.claude/hooks/config.json`.
  - **`claude --worktree`** documented in `docs/team.md` for parallel sessions.
  - **`/postmortem`** project skill and a `lessons/` folder for blameless post-mortems.
- **NestJS API blueprint** (`nestjs-api`, stable): NestJS 12, Drizzle ORM, Zod, Vitest, oxlint and Prettier;
  modular monolith and layered; SQLite, in-memory or PostgreSQL (PGlite in tests). Golden slice is
  `/api/health` plus `tasks` CRUD with 8 tests. Included in the verify matrix (now 18 combinations).
- `tests/test_blueprints.py`: every blueprint must have all seven sections, a matching
  `harness.json`, full CI matrix coverage, and a `verified-with` date before it can be `stable`.

## 0.2.0 - 2026-12-05

Applies practices from Anthropic's AI-native SDLC playbook to the generated harness.

- **Guardrail hooks** (standard and full): `.claude/hooks/protect_paths.py` blocks edits to `.env`
  files and lockfiles (and any paths listed in `.claude/hooks/config.json`) and explains why;
  `format_on_edit.py` formats the edited file (FastAPI blueprint: Ruff). An opt-in test guard,
  `.claude/guard-tests.on`, blocks edits to test files during a bug fix. Hooks are merged into an
  existing `.claude/settings.json` without duplicates; retrofit never overwrites anything.
- **`verifier` subagent** (`.claude/agents/verifier.md`): fresh-context check that runs the checks and
  the app and reports differences from the plan. It never fixes anything.
- **`REVIEW.md`** review policy (bugs, security, compliance with the spec) and a PR template that
  checks the spec, the verifier and `REVIEW.md`.
- **intent -> spec chain**: `specs/` now ships at the standard level and `/plan-feature` always saves
  the plan as a spec; the full level adds `intent/` and `/capture-intent`, and specs record their
  `intent:`. Specs are updated when the code departs from them.
- **CLAUDE.md**: healthy-output hints per check, "paste the output when done", a rule to record
  repeated mistakes, a Guardrails section.
- **Checks**: `scripts/check_harness.py` validates agents, hooks (including sample block/allow runs),
  settings and the CLAUDE.md length; new offline tests in `tests/test_harness.py`.

## 0.1.1 - 2026-12-03

- Greenfield runs now `git init -b main` and create the first commit (`chore: scaffold with slash-scaffold`)
  as soon as Verify passes. Skipped in retrofit mode, inside an existing repository, on a failed
  Verify, without a git identity, or with `git=false`. No remote is added and nothing is pushed.

## 0.1.0 - 2026-12-03

First release.

- `/slash-scaffold:scaffold` skill: silent inspection, three clickable question waves, pre-flight
  confirmation, generation, mandatory Verify, `scaffold.lock.json`.
- Blueprints for **Next.js 16 full-stack** and **FastAPI**, each with **modular monolith** and
  **layered** architectures, SQLite (default), in-memory or PostgreSQL (Docker Compose), a golden
  vertical slice (`/api/health` and `tasks` CRUD with tests), and optional GitHub Actions CI.
- AI-native harness at three levels (minimal, standard, full) with `/plan-feature`, `/verify`,
  `specs/`, and a team kit (ownership table, PR and issue templates).
- Retrofit mode that never overwrites existing files (`*.scaffold-proposed`, merged settings,
  baseline checks) and an experimental fallback for stacks without a blueprint.
- CI: manifest validation, a 12-combination blueprint matrix, offline unit tests, and a weekly
  real-Claude end-to-end run.
