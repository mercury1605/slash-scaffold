# slash-scaffold

Claude Code plugin that adds a `/scaffold` skill (`/slash-scaffold:scaffold`). It interviews the user, runs the framework's own CLI, applies an architecture, adds a golden vertical slice (`/health` + `tasks` CRUD with tests), generates an AI-native harness (CLAUDE.md, `/plan-feature`, `/verify`, guardrail hooks, verifier subagent, REVIEW.md, intent and specs), then verifies everything. Target users: solo side projects and university student teams. Current version: 0.7.0.

## Where to start

- Current state, next plan items and lessons learned: [`docs/handoff.md`](../docs/handoff.md). Read it before starting work, and keep it current.

## Structure

- `.claude-plugin/` : `plugin.json` and `marketplace.json` manifests (bump version here and in CHANGELOG on release).
- `skills/scaffold/SKILL.md` : the orchestrator (interview, pre-flight, generation, Verify, lock file).
- `skills/scaffold/blueprints/` : per-stack blueprints (Next.js 16, FastAPI, NestJS 12, React SPA) plus source files; `_template.md` to add one (spec in `docs/blueprint-spec.md`).
- `skills/scaffold/harness/`, `references/`, `scripts/` : harness templates, reference docs, helpers.
- `scripts/` : `verify-blueprint.sh`, `check_harness.py`, `e2e-scaffold.sh`.
- `tests/` : offline unit tests (e.g. `test_retrofit.py`).
- `docs/` : `handoff.md`, `roadmap.md`, `blueprint-spec.md`, `upgrading.md`, `claude-code-paths.md` (hook events, minimum Claude Code version), `vi/` (Vietnamese quick guide), demo.

## Commands

- Offline tests (stdlib only, Python 3.9+): `python3 -m unittest discover -s tests -v`
- Validate manifests/skill: `claude plugin validate . --strict`
- Verify one blueprint combo: `scripts/verify-blueprint.sh <stack> <architecture> <database> [dir]`
- Try the plugin locally from an empty folder: `claude --plugin-dir /path/to/this/clone`, then `/reload-plugins` after edits.

## CI (`.github/workflows/`)

- `validate.yml` : `claude plugin validate . --strict` on PRs and main.
- `blueprints.yml` : unit tests plus a 20-combination blueprint matrix, no LLM needed.
- `fixtures.yml` : fixture repositories (`tests/fixtures/repos/`) rendered twice plus their own checks, Linux and Windows.
- `pins.yml` : weekly check of pinned CLI majors (`scripts/check_pins.py`); opens an issue when a major is out or the nightly matrix is red. `dependabot.yml` updates Actions versions.
- `scaffold-e2e.yml` : weekly real-Claude end-to-end run. Needs the `ANTHROPIC_API_KEY` secret. Thuy chose not to enable it for now; it skips without the key while the other CI runs as usual.

## Decisions so far

- Greenfield `/scaffold` runs default to `git init -b main` and make the first commit `chore: scaffold with slash-scaffold` as soon as Verify passes (PR 7). Opt out with `git=false`. Skipped in retrofit mode, inside an existing repo, when Verify fails, or when git `user.name`/`user.email` is unset (files are staged instead). It never adds a remote or pushes.
- Retrofit mode never overwrites existing files (`*.scaffold-proposed`, merged settings).
- Verify (install, lint, type check, build, tests) must pass before `/scaffold` reports done.
- Defaults must run on a laptop with nothing extra (SQLite, no Docker, no cloud accounts).

## Release and update

- Release: bump version (PR 8 made 0.1.1), add a CHANGELOG section, then publish a GitHub release tagged `vX.Y.Z` using that CHANGELOG section as notes.
- Users update with `/plugin marketplace update`, then Update in `/plugin`.

## Conventions

- Keep blueprints `status: experimental` until run for every listed architecture and database.
- Larger changes to the interview or safety rules: open an issue first (see CONTRIBUTING.md).
- Reply to Thuy in Vietnamese when chatting; code, commits and docs stay in English.
