# slash-scaffold

Claude Code plugin that adds a `/scaffold` skill (`/slash-scaffold:scaffold`). It inspects an existing repository, asks one wave of questions, shows a dry run, then adds an AI-native harness built from the project's own commands (`.claude/rules/slash-scaffold.md`, `/plan-feature`, `/check`, guardrail hooks, verifier subagent, REVIEW.md, intent and specs, optional Jira and GitHub recipes) and runs the project's checks. It does not create projects. Target users: solo side projects and university student teams. Current version: 0.8.0.

## Where to start

- Current state, next plan items and lessons learned: [`docs/handoff.md`](../docs/handoff.md). Read it before starting work, and keep it current.

## Structure

- `.claude-plugin/` : `plugin.json` and `marketplace.json` manifests (bump version here and in CHANGELOG on release).
- `skills/scaffold/SKILL.md` : the orchestrator (inspect, interview, dry run, generation, Verify, lock file).
- `skills/scaffold/harness/`, `references/`, `scripts/` : harness templates, reference docs, helpers.
- `scripts/` : `check_harness.py`, `check_docs.py`, `audit_tokens.py`, `e2e-scaffold.sh`.
- `tests/` : offline unit tests (e.g. `test_retrofit.py`).
- `docs/` : `handoff.md`, `roadmap.md`, `upgrading.md`, `claude-code-paths.md` (hook events, minimum Claude Code version), `vi/` (Vietnamese quick guide).

## Commands

- Offline tests (stdlib only, Python 3.9+): `python3 -m unittest discover -s tests -v`
- Validate manifests/skill: `claude plugin validate . --strict`
- Try the plugin locally, from the folder of a test project: `claude --plugin-dir /path/to/this/clone`, then `/reload-plugins` after edits.

## CI (`.github/workflows/`)

- `validate.yml` : `claude plugin validate . --strict` on PRs and main.
- `tests.yml` : offline tests on Linux (Python 3.9 and 3.13) and Windows, hub tests on macOS.
- `fixtures.yml` : fixture repositories (`tests/fixtures/repos/`) rendered twice plus their own checks, Linux and Windows.
- `docs-watch.yml` : weekly, compares names we rely on with the Claude Code and Atlassian docs (`check_docs.py`) and opens an issue on a change.
- `dependabot.yml` updates Actions versions.
- `scaffold-e2e.yml` : weekly real-Claude end-to-end run. Needs the `ANTHROPIC_API_KEY` secret. Thuy chose not to enable it for now; it skips without the key while the other CI runs as usual.

## Decisions so far

- `/scaffold` only sets up existing repositories (#69, 0.8.0). In an empty folder it explains how to create a project first. It never commits, except the first commit of a new context hub.
- It never overwrites existing files (`*.scaffold-proposed`, merged settings). `/scaffold remove` deletes only files that match their hash in the lock.
- Verify (the project's own checks, compared with a baseline) must pass before `/scaffold` reports done.
- Defaults must run on a laptop with nothing extra (no Docker, no cloud accounts).

## Release and update

- Release: bump version (PR 8 made 0.1.1), add a CHANGELOG section, then publish a GitHub release tagged `vX.Y.Z` using that CHANGELOG section as notes.
- Users update with `/plugin marketplace update`, then Update in `/plugin`.

## Conventions

- Larger changes to the interview or safety rules: open an issue first (see CONTRIBUTING.md).
- Reply to Thuy in Vietnamese when chatting; code, commits and docs stay in English.
