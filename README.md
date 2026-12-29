# slash-scaffold

> Start a project with Claude Code that **builds, passes its tests and explains itself** from the first minute.

`slash-scaffold` is a [Claude Code](https://code.claude.com) plugin that adds a `/scaffold`
skill. It asks you a few multiple-choice questions, then:

1. **Runs the framework's own CLI** (`create-next-app`, `uv init`, ...) so the base project is
   exactly what the framework maintainers ship.
2. **Applies an architecture** you chose: modular monolith or layered.
3. **Adds a golden vertical slice**: a `/health` endpoint and a complete `tasks` CRUD module with
   tests. It is the example that you, your teammates and Claude copy for every new feature.
4. **Sets up an AI-native workflow** at the level you pick:
   - *Minimal*: a `CLAUDE.md` with commands, a definition of done, architecture rules and stack
     gotchas.
   - *Standard*: plus `docs/architecture.md`, a `.claude/settings.json` that pre-approves only
     the safe check commands, guardrail hooks (no edits to `.env` files or lockfiles, the edited
     file is formatted when the project has a formatter), a `verifier` subagent that checks the work with a fresh context, a
     `REVIEW.md` review policy, `specs/`, and two project skills: `/plan-feature` (plan before
     coding, saved as a spec) and `/check` (run every check). Hooks work on Windows too.
     Two more hooks are opt-in (`hooks=stop-verify,guard-harness`): run `/check` when Claude ends a
     turn that changed files, and block Claude from editing its own settings, hooks, agents and
     verify checks. The harness guard covers the Edit and Write tools only: a speed bump, not a
     security boundary, until a later Bash guard.
   - *Full*: plus `intent/` and `/capture-intent`, so an idea becomes an intent, then a spec, then
     code, and every step is committed.
   - *Reviewer* (`roles=review`, Standard or Full, off by default): a read-only `reviewer` subagent
     that checks the diff against the spec (correctness, missing tests, risks) with evidence for
     every finding and a `pass` or `needs-changes` verdict, at most 2 rounds.
   - *Team tools* (`tools=jira,github`, existing projects, Standard or Full): Claude reads issues and pull requests
     with `gh`, and Jira tickets through the Atlassian MCP server (`/ticket PROJ-123` drafts a spec). The known
     commands and tools that change something ask first. The Jira part is not tested against a real Jira site yet.
   - *Team kit* (any level): module ownership table and CODEOWNERS, branch protection and PR rules, PR and issue templates; with the standard or full harness also a hook that blocks deploy/migration commands, `/postmortem` and `lessons/`.
5. **Verifies everything**: install, lint, type check, build and tests must pass before
   `/scaffold` says it is done. If something still fails, it tells you exactly what.

It is made for **solo side projects and university student teams**: defaults run on a laptop
with nothing extra installed (SQLite, no Docker, no cloud accounts), and team mode adds a module
ownership guide plus pull request and issue templates so a group can split the work cleanly.

![A real headless /scaffold run: inspect, blueprint, native init, verified reference files, harness, verify, lock file](docs/demo/demo.gif)

<sub>A real headless run (answers passed as arguments); interactively, the same choices are
clickable questions. Rendered from [`docs/demo/demo.json`](docs/demo/demo.json).</sub>

> **Status: v0.7.0.** See the
> [changelog](CHANGELOG.md) and the [roadmap](docs/roadmap.md). Tiếng Việt: [hướng dẫn cho nhóm sinh viên](docs/vi/huong-dan.md).

## Install

Requires Claude Code with plugin support. Generated projects are documented for Claude Code 2.1.295
or later (see [docs/claude-code-paths.md](docs/claude-code-paths.md)). Inside Claude Code:

```
/plugin marketplace add mercury1605/slash-scaffold
/plugin install slash-scaffold@slash-scaffold
```

On Claude Code 2.1.275 or later you can do it in one step:

```
/plugin install slash-scaffold --marketplace mercury1605/slash-scaffold
```

From a terminal instead:

```bash
claude plugin marketplace add mercury1605/slash-scaffold
claude plugin install slash-scaffold@slash-scaffold
```

## Usage

Open Claude Code in an **empty folder** (new project) or in an **existing repository** (retrofit),
then run:

```
/slash-scaffold:scaffold a todo app for our software engineering course
```

Plugin skills are namespaced by the plugin name. If no other command is called `/scaffold`, the
short form `/scaffold` works too.

In an existing repository you get one round of questions (known gotchas, files never to touch, steps that need
approval). In an empty folder you get at most three, each answered by clicking an option:

| Round | Asks about |
| --- | --- |
| 1. Foundation | stack, architecture, solo or team, project name |
| 2. Data and quality | database, package manager, lint/test/CI level, boilerplate depth |
| 3. AI harness | how much of the Claude Code workflow to generate, optional extras |

Then it shows a pre-flight summary of every command and file, and waits for you to proceed. For an existing
repository that summary is a real dry run, including the changes to `.claude/settings.json`.

### Skip the questions

Pass answers as `key=value` pairs, and `--yes` to skip the confirmation (useful in scripts and CI).
In an empty folder, `--yes` is only honoured when `stack` and `arch` are given; every other question then takes its
recommended default and nothing is asked:

```
/slash-scaffold:scaffold todo-api stack=fastapi arch=modular-monolith db=sqlite harness=standard --yes
```

All keys are listed in [`skills/scaffold/references/interview.md`](skills/scaffold/references/interview.md).

### What happens, step by step

1. **Inspect (silent).** Reads the folder (read-only) to decide the mode: *greenfield* (empty),
   *retrofit* (has code) or *already scaffolded* (has `scaffold.lock.json`, so it offers
   `/scaffold upgrade`, retrofit for other missing pieces, or stops). It also checks
   which tools you have (Node, Python, uv, Docker, git) so it never recommends something you
   cannot run.
2. **Interview.** Up to three clickable waves (one in retrofit), skipping anything you already passed as arguments.
3. **Pre-flight.** Shows every choice, the exact CLI commands and the files it will create (and,
   in retrofit, the files that would become `*.scaffold-proposed`). Nothing is written until you
   confirm.
4. **Generate.** Native CLI, architecture, production overlay (only what you chose), golden slice,
   harness, team kit and CI, copied from verified reference files rather than written from memory.
5. **Verify.** Install, lint, type check, build and tests run in order. A failing step gets up to
   3 fix attempts on the generated code; it may not skip tests, add `xfail` or lint-disable
   comments, or loosen strictness. If it still fails, the report says so with the last output.
6. **Lock file and first commit.** Writes `scaffold.lock.json`, then, on a new project whose Verify
   passed, makes the first git commit.
7. **Report.** One line with the result, how to run the app, what was created and next steps.

### Existing projects (retrofit)

In a folder that already has code, `/scaffold` inspects the project (read-only), detects your stack
and the check commands you already have (`package.json` scripts, Ruff, mypy, pytest, `go test`, ...),
and adds the AI harness and team kit around them. It **never overwrites, moves or deletes your
files** and never adds an example slice, tests or CI. Default plugins are left out unless you pass
`skills=default` or a list.

- Commands, the definition of done and gotchas go in `.claude/rules/slash-scaffold.md`. Claude Code loads it next
  to your own `CLAUDE.md` or `AGENTS.md`, so neither is changed or replaced.
- Your `.claude/settings.json`, `REVIEW.md` and friends are kept. If one already exists, the new
  version is written next to it as `<file>.scaffold-proposed`; for settings, the proposal is your
  file with the new permission rules merged in. Review with `diff`, accept by renaming.
- The rules allow your check commands, ask before `git push` and block reading `.env` files (not
  `.env.example`). A hook blocks edits to committed `vendor` or generated folders. `.worktreeinclude` makes new Claude Code
  worktrees start with your git-ignored `.env` files.
- Your existing checks are run once before anything is written (a baseline), so a failure that was
  already there is never blamed on the scaffold.
- If the project has no lint or test command yet, the generated rules file says so instead of
  inventing one.

### Other stacks (fallback)

For a stack without a blueprint (Go, Spring Boot, Laravel, ...), `/scaffold` follows the same
steps with up-to-date documentation lookups, labels the result **experimental**, and still verifies
it. Its harness data goes through the same validator as the built-in blueprints.

### `scaffold.lock.json`

Every run writes `scaffold.lock.json` with your choices, the tool versions and the verify results,
so the scaffold can be reproduced and upgraded. Commit it.

### Upgrading an older scaffold (`/scaffold upgrade`)

Projects scaffolded with an older version (for example 0.1.x) can get the current harness (guardrail
hooks, `verifier` subagent, `REVIEW.md`, `specs/`, ...) without redoing anything:

```
/slash-scaffold:scaffold upgrade
```

It reads `scaffold.lock.json`, shows a dry-run plan, and after you confirm it **creates only the
missing files**. It never overwrites, moves or deletes anything: a file that already exists and was
not generated by an earlier run is written next to it as `<file>.scaffold-proposed`, and
`.claude/settings.json` gets a proposal with the new rules and hooks merged into your file. Files
generated earlier are left alone (even if you edited them), and files you deleted stay deleted.
The lock file records the upgrade, then your own checks run to confirm nothing broke. Raise the
harness level with `--level full` or add the team kit with `--team`. Offline, you can also run
`python3 skills/scaffold/scripts/upgrade_project.py <project> --dry-run`.
See [docs/upgrading.md](docs/upgrading.md) for the full walkthrough.

### Git

On a new project the skill runs `git init -b main` and makes one first commit once Verify has
passed, so you start from a clean, verified state. It never adds a remote or pushes, never touches
an existing repository, and does nothing in retrofit mode. Pass `git=false` to skip it.

## After scaffolding: the daily loop

With the Standard or Full harness, the generated project gives you (and your teammates) a
repeatable way to work with Claude Code:

1. `/capture-intent` (Full only): turn a rough idea into an intent file.
2. `/plan-feature`: Claude plans before coding and saves the plan as a spec in `specs/`.
3. Implement, copying the `tasks` slice. Guardrail hooks block edits to `.env` files and
   lockfiles and format each edited file.
4. `/check`: runs every check from `CLAUDE.md`; the `verifier` subagent re-checks with a fresh
   context and reports differences from the spec. With `roles=review`, the `reviewer` subagent then
   reviews the diff against the spec and logs each round in it.
5. Open a PR; `REVIEW.md` and the PR template say what a reviewer should look for.

## Supported stacks (v1)

| Stack | Architectures | Status |
| --- | --- | --- |
| Next.js full-stack: Next.js 16, Drizzle, Zod, Vitest, Tailwind | modular monolith, layered | stable |
| FastAPI: Python 3.12+, uv, SQLModel, pytest, Ruff, mypy | modular monolith, layered | stable |
| NestJS API: NestJS 12, Drizzle, Zod, Vitest | modular monolith, layered | stable |
| React SPA: React 19, Vite 8, TypeScript, Zod, Vitest, Testing Library (browser only, no database) | feature folders, layered | stable |
| Anything else | modular monolith, layered | experimental fallback |

Every stable blueprint supports SQLite (default), in-memory, and PostgreSQL via Docker Compose.
`react-spa` has no database: tasks live in `localStorage`, and a `VITE_API_URL` setting connects it to a NestJS or FastAPI project from the same plugin (both allow the Vite dev origin by default; set `CORS_ORIGINS` for a deployed frontend).
All 20 combinations (3 stacks x 2 architectures x 3 databases, plus 2 for `react-spa`) and both monorepo pairs are rendered and verified in CI on every blueprint change and nightly.

**API plus web in one repository.** Pick `fastapi` or `nestjs-api` and answer "2" to the
parts question (or pass `layout=monorepo`): you get `apps/api` and `apps/web` (`react-spa`), one root
`CLAUDE.md` and `.claude/`, and one CI workflow with a job per app. SQLite only.

**Services in separate repositories (experimental context hub).** When services must live in their own
repositories, run `/slash-scaffold:scaffold hub` in an empty parent folder to create `hub/` (shared rules,
index, `workspace.json`, contracts, knowledge, backlog and a standard-library `scripts/setup.py` that clones
the repositories, regenerates the parent `CLAUDE.md` and checks the hub), then run
`/slash-scaffold:scaffold hub=../hub` in each service folder next to it. Claude Code started in a service
loads the hub through the parent `CLAUDE.md`; the first time, it asks you to approve that import from
outside the folder; decline it and the hub is not loaded. Details: [`skills/scaffold/references/hub.md`](skills/scaffold/references/hub.md).

## Quality: how this repo tests itself

| Check | What it proves | When |
| --- | --- | --- |
| `claude plugin validate --strict` | manifests and skill are valid | every push and PR |
| Blueprint matrix (20 combinations) | every stack × architecture × database builds, passes lint, type check, tests and a health smoke test, including the harness | PRs that touch blueprints, and nightly |
| Harness and retrofit unit tests | 24 harness variants render cleanly; retrofit never overwrites; settings merge; lock file validates (Python 3.9 and 3.13) | every push and PR |
| Windows check | generated hooks run on `windows-latest` (unit tests plus a harness check) | every push and PR |
| Real-Claude end-to-end | the actual `/scaffold` skill, run headless with `claude -p`, produces a project whose checks pass when re-run independently, and a retrofit leaves the user's files untouched | weekly and on demand; skipped until the repository has an `ANTHROPIC_API_KEY` secret |

## How it works

```
skills/scaffold/
├── SKILL.md            # orchestrator: inspect → interview → pre-flight → generate → verify → lock file
├── references/         # interview script, retrofit rules, lock file format, fallback rules
├── harness/            # templates for CLAUDE.md, docs, .claude/, specs/, team kit
├── scripts/            # inspect_project.py, render_harness.py, write_lock.py, upgrade_project.py (stdlib only)
└── blueprints/         # <stack>.md instructions + <stack>/ verified reference files
```

The orchestrator is stack-agnostic. Everything specific to a stack lives in a blueprint that
follows the [blueprint spec](docs/blueprint-spec.md), so adding a stack never touches the core.

## Contributing

New blueprints are the most valuable contribution. Read [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
