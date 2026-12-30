# slash-scaffold

> Set up an existing repository for Claude Code, from the project's own commands, without overwriting a single file.

`slash-scaffold` is a [Claude Code](https://code.claude.com) plugin that adds a `/scaffold`
skill. It reads your project, asks one round of multiple-choice questions, shows you the plan, then
adds a harness at the level you pick:

- *Minimal*: a rules file, `.claude/rules/slash-scaffold.md`, with your commands, a definition of done and gotchas.
- *Standard* (default): plus `docs/architecture.md`, a `.claude/settings.json` that pre-approves only
  your own check commands and read-only git, guardrail hooks (no edits to `.env` files or lockfiles, the edited
  file is formatted when the project checks the format of all its files), a `verifier` subagent that checks the work with a fresh
  context, a `REVIEW.md` review policy, `specs/`, and two project skills: `/plan-feature` (plan before
  coding, saved as a spec) and `/check` (run every check). Hooks work on Windows too.
- *Full*: plus `intent/` and `/capture-intent`, so an idea becomes an intent, then a spec, then
  code, and every step is committed.

Optional parts, off unless you ask for them:

| Argument | Adds | Harness |
| --- | --- | --- |
| `team=team` | Module ownership table and CODEOWNERS, branch protection and PR rules, PR and issue templates, `lessons/`. With Standard or Full also `/postmortem` and a hook that blocks deploy and migration commands | any |
| `tools=jira,github` | Claude reads issues and pull requests with `gh`, and Jira tickets through the Atlassian MCP server (`/ticket PROJ-123` drafts a spec). The known commands and tools that change something ask first. The Jira part is not tested against a real Jira site yet | Standard, Full |
| `roles=review` | A read-only `reviewer` subagent that checks the diff against the spec (correctness, missing tests, risks) with evidence for every finding and a `pass` or `needs-changes` verdict, at most 2 rounds | Standard, Full |
| `hooks=stop-verify,guard-harness` | Run `/check` when Claude ends a turn that changed files, and block Claude from editing its own settings, hooks, agents and checks. The guard covers the Edit and Write tools only: a speed bump, not a security boundary | Standard, Full |
| `skills=default` or a list | Project-scope plugins: `code-review`, `commit-commands`, `context7`, `skill-creator`, `ui-ux-pro-max`, `impeccable` | any |

It is made for **solo side projects and university student teams**: no paid services, no Docker, no accounts.

> **Status: v0.8.0.** Since this version `/scaffold` no longer creates projects: use the framework's own tool, then
> run `/scaffold` in the result. See the
> [changelog](CHANGELOG.md) and the [roadmap](docs/roadmap.md). Tiếng Việt: [hướng dẫn cho nhóm sinh viên](docs/vi/huong-dan.md).

## Install

Requires Claude Code with plugin support, and Python 3.9 or later. The generated files are documented for Claude Code
2.1.295 or later (see [docs/claude-code-paths.md](docs/claude-code-paths.md)). Inside Claude Code:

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

Open Claude Code in your repository and run:

```
/slash-scaffold:scaffold
```

Plugin skills are namespaced by the plugin name. If no other command is called `/scaffold`, the
short form `/scaffold` works too.

**No project yet?** Create it with the framework's own tool (`npx create-next-app@latest`, `npm create vite@latest`,
`uv init`, ...), add a linter and a test, commit, then run `/scaffold`. In an empty folder it only tells you this.

### What happens, step by step

1. **Inspect (silent, read-only).** Detects the stack, the package manager and the checks you already have
   (`package.json` scripts, Ruff, mypy, pytest, Makefile targets, GitHub Actions, `go test`, ...). It never adds a
   tool you do not have (a project with Ruff also gets Ruff's format check). If it finds no checks at all, the rules file
   says so.
2. **One round of questions**, at most four: known gotchas, files never to touch, steps that need your
   approval, and team tools.
3. **Plan.** A real dry run: files to create, files to propose, and the changes to `.claude/settings.json`. Nothing is
   written until you confirm.
4. **Baseline.** Your checks run once, so a failure that was already there is never blamed on the scaffold.
5. **Generate**, from templates and your project's facts.
6. **Verify.** Your checks run again. The run is done only when nothing fails that passed before. It may not skip
   tests, add lint-disable comments or loosen strictness.
7. **Lock file and report.** Writes `scaffold.lock.json` (choices, tool versions, verify results; commit it) and lists
   what was created. It never commits or pushes in your repository.

### Your files stay yours

`/scaffold` **never overwrites, moves or deletes your files** (`/scaffold remove` deletes only its own, unchanged ones), and never adds dependencies, tests or CI.

- The instructions go in `.claude/rules/slash-scaffold.md`. Claude Code loads it next
  to your own `CLAUDE.md` or `AGENTS.md`, so neither is changed or replaced.
- If a file such as `.claude/settings.json` or `REVIEW.md` already exists, the new
  version is written next to it as `<file>.scaffold-proposed`; for settings, the proposal is your
  file with the new permission rules merged in. Review with `diff`, accept by renaming.
- With Standard or Full, the permission rules allow your check commands, ask before `git push` and block reading `.env` files (not
  `.env.example`). A hook blocks edits to committed `vendor` or generated folders. `.worktreeinclude` makes new Claude
  Code worktrees start with your git-ignored `.env` files.

### Skip the questions

Pass answers as `key=value` pairs, and `--yes` to skip the questions and the confirmation (useful in scripts and CI):

```
/slash-scaffold:scaffold harness=full team=team tools=github --yes
```

All keys are listed in [`skills/scaffold/references/interview.md`](skills/scaffold/references/interview.md).

### Upgrading an older scaffold (`/scaffold upgrade`)

Projects set up or created with an older version (0.1.x and later) can get the current harness without redoing anything:

```
/slash-scaffold:scaffold upgrade
```

It reads `scaffold.lock.json`, shows a dry-run plan, and after you confirm it **creates only the
missing files**. A file that already exists and was
not generated by an earlier run is written next to it as `<file>.scaffold-proposed`, and
`.claude/settings.json` gets a proposal with the new rules and hooks merged into your file. Files
generated earlier are left alone, even if you edited them (a hook script that differs from the current one gets a
proposal), and files you deleted stay deleted.
Your own checks then run to confirm nothing broke. Raise the
harness level with `--level full` or add the team kit with `--team`. A plain `/scaffold` in such a project asks whether to
upgrade, check it, continue or stop.
See [docs/upgrading.md](docs/upgrading.md) for the full walkthrough.

### Checking or removing the harness (`/scaffold doctor`, `/scaffold remove`)

- `/slash-scaffold:scaffold doctor` changes nothing. It reports hooks that cannot work (missing script, broken settings,
  not registered), a Claude Code that is too old, proposals still waiting, and which generated files you edited or
  deleted since. It does not judge what your `CLAUDE.md` says: Claude Code's own `/doctor` does that.
- `/slash-scaffold:scaffold remove` shows a plan, asks, then deletes the generated files that still have the content we wrote.
  Files you edited stay, and so do files from a version before 0.8.0, which recorded no hashes. It does not change
  a `.claude/settings.json` or `.mcp.json` of your own: it lists the entries that match ours, for you to take out
  (not the approval rules you gave in the interview).

### Services in separate repositories (experimental context hub)

When services must live in their own
repositories, run `/slash-scaffold:scaffold hub` in an empty parent folder to create `hub/` (shared rules,
index, `workspace.json`, contracts, knowledge, backlog and a standard-library `scripts/setup.py` that clones
the repositories, regenerates the parent `CLAUDE.md` and checks the hub), then run
`/slash-scaffold:scaffold hub=../hub` in each service folder next to it. Claude Code started in a service
loads the hub through the parent `CLAUDE.md`; the first time, it asks you to approve that import from
outside the folder; decline it and the hub is not loaded. Details: [`skills/scaffold/references/hub.md`](skills/scaffold/references/hub.md).

## The daily loop

With the Standard or Full harness, you and your teammates get a repeatable way to work with Claude Code:

1. `/capture-intent` (Full only): turn a rough idea into an intent file.
2. `/plan-feature`: Claude plans before coding and saves the plan as a spec in `specs/`.
3. Implement. Guardrail hooks block edits to `.env` files and
   lockfiles, and format each edited file when the project checks its format.
4. `/check`: runs every check from the definition of done; the `verifier` subagent re-checks with a fresh
   context and reports differences from the spec. With `roles=review`, the `reviewer` subagent then
   reviews the diff against the spec, and Claude logs each round in it.
5. Open a PR; `REVIEW.md` and, with the team kit, the PR template say what a reviewer should look for.

## Quality: how this repo tests itself

| Check | What it proves | When |
| --- | --- | --- |
| `claude plugin validate --strict` | manifests and skill are valid | every push to `main` and PR |
| Offline tests (Linux with Python 3.9 and 3.13, Windows; the hub also on macOS) | detection, rendering at every level, hooks, settings merge, lock file, and upgrades of projects from older releases | every push to `main` and PR |
| Fixture repositories (Linux, Windows) | five small projects are set up twice: no file of theirs changes, the second run adds nothing, their own checks still pass | PRs and pushes to `main` that touch the templates, scripts or tests |
| Docs watch | the names we rely on (hook events and fields, settings keys, frontmatter fields, tools) are still in the Claude Code and Atlassian docs | weekly |
| Real-Claude end-to-end | the actual `/scaffold` skill, run headless with `claude -p`, leaves the user's files untouched | weekly and on demand; skipped until the repository has an `ANTHROPIC_API_KEY` secret |

## How it works

```
skills/scaffold/
├── SKILL.md      # orchestrator: inspect → interview → dry run → generate → verify → lock file
├── references/   # interview script, rules for your files, lock file format, context hub
├── harness/      # templates: rules file, docs, .claude/, specs/, team kit, Jira and GitHub recipes
└── scripts/      # inspect_project.py, render_harness.py, write_lock.py, upgrade_project.py, maintain_project.py, hub.py (stdlib only)
```

## Contributing

A project that `/scaffold` detects wrongly is the most valuable report. Read [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
