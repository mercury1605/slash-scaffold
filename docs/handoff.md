# Handoff: where the project stands and what to do next

Written 2026-12-12 for Claude Code CLI sessions on the maintainer's machine. Read `.claude/CLAUDE.md`
first (commands, CI, decisions, conventions), then this file. When a section here goes stale, update it in
the PR that makes it stale.

## State on 2026-12-12

- **Released:** v0.5.0 (React SPA blueprint). It also contains 0.4.1 (offline skills and renderer tests), which
  was never published on its own; the GitHub release notes cover both. The release tag points at commit
  `eb7183d` (merge of #23).
- **On `main` but not released** (CHANGELOG "Unreleased"): Vietnamese quick guide (`docs/vi/huong-dan.md`),
  `tests/test_skill_md.py`, weekly `pins.yml` with `scripts/check_pins.py` and `dependabot.yml`, and the
  `.gitattributes` LF fix (#30). The plugin version in `.claude-plugin/plugin.json` is still 0.5.0.
- **Open PRs:** four Dependabot PRs for GitHub Actions, all with green CI but each jumping several majors:
  #25 `actions/checkout` 4 to 7, #26 `actions/upload-artifact` 4 to 7, #27 `actions/setup-python` 5 to 7,
  #28 `astral-sh/setup-uv` 6 to 7. Open issues: none.
- **Blueprints:** `nextjs-fullstack`, `fastapi`, `nestjs-api` are stable; `react-spa` is experimental
  (CI is green for both architectures, it just has not been promoted). The verify matrix has 20 combinations
  (`react-spa` runs only with database `none`).
- **Tests:** 65 offline tests (`python3 -m unittest discover -s tests -v`), no API key needed. The weekly
  real-Claude end-to-end run stays disabled (no budget for an API key), so prefer proposals that need no paid
  API calls.

## Plan, in recommended order

Nothing has been chosen yet by the maintainer. Recommendation: do item 1 first.

### 1. v0.5.1: cleanup and reliability

1. Review and merge Dependabot #25 to #28. The major jumps are across runner and Node versions, so read each
   changelog for breaking inputs, and check the `windows` and `harness` jobs still pass. If one breaks, fix
   the workflow in that PR rather than pinning back.
2. Re-run `/code-review` on `main` and triage the findings reported earlier for `pins.yml`, the upgrade
   skills and `render_harness.py` (the details were not recorded, so regenerate them). Verify each finding
   against the code before changing anything; fix only real bugs, one focused PR, with a test. Two spots worth a
   careful look: the shell quoting and `PIPESTATUS` handling in `pins.yml`, and the new default database
   fallback in `render_harness.py` (`--db` defaults to `sqlite`, or the stack's only database).
3. Release: bump `.claude-plugin/plugin.json` and `README.md` status line and `.claude/CLAUDE.md` "Current version"
   to 0.5.1 and turn "Unreleased" into a `## 0.5.1 - <date>` section. The maintainer creates the GitHub release
   and tag, pasting that CHANGELOG section as the notes (see Conventions).

### 2. Promote `react-spa` to stable

- In `skills/scaffold/blueprints/react-spa.md` set `status: stable` and `verified-with.date`, and update the
  README table and `blueprints/README.md`. `tests/test_blueprints.py` already requires the date for a stable
  blueprint.
- Optional test: a script that starts a `nestjs-api` project and a `react-spa` project, sets `VITE_API_URL`,
  and checks the `HttpTaskStore` contract (`GET/POST /tasks`, `PATCH/DELETE /tasks/:id`) against the real API.
  Runs locally in CI, no key needed.

### 3. Authentication add-on (needs an issue first)

Authentication is listed under "Out of scope" in `docs/roadmap.md`, and CONTRIBUTING requires an issue before
larger changes to the interview or safety rules. Open a design issue first. Suggested shape: email and password
sessions for `nestjs-api` and `fastapi`, enabled with `extras=auth`, default off, with tests and a note that
secrets never go into `VITE_` variables. Do not implement before the issue is agreed.

### 4. Fifth blueprint (optional)

Candidates: Django (Python teams used to a batteries-included web framework) or a Vue SPA next to the React one.
Follow `docs/blueprint-spec.md` and `skills/scaffold/blueprints/_template.md`: seven sections, a `harness.json`,
reference files in `<id>/`, a `render.sh` (or the FastAPI-style branch in `scripts/verify-blueprint.sh`), a CI
matrix entry (and the `for stack in ...` loops in `blueprints.yml`), and keep it `experimental` until CI is green
for every listed combination. `tests/test_blueprints.py` lists the expected blueprint ids; update it.

## Conventions and lessons

- **Language:** reply to Thuy in Vietnamese when chatting. Code, commits and docs stay in English; the English
  docs are the source of truth. The only Vietnamese doc is `docs/vi/huong-dan.md`, a summary for beginners:
  update it when the README changes in a way that affects beginners.
- **Releases are made by the maintainer in the GitHub UI** (tag `vX.Y.Z` on the merge commit, notes from the
  CHANGELOG section). Automated sessions in the Claude cloud environment cannot create releases (API returns
  403). If a version was never published separately, say so in the notes of the one that is.
- **Version bumps** touch `.claude-plugin/plugin.json`, `README.md` ("Status: vX.Y.Z"), `.claude/CLAUDE.md`
  ("Current version") and the CHANGELOG. Test-only or CI-only PRs go under "Unreleased" without a bump.
- **CHANGELOG conflicts:** several PRs add a line under `## Unreleased`, so the second to merge conflicts.
  Resolve by keeping all lines. Prefer merging `main` into the branch over rebasing, because force-pushing is
  blocked in the cloud environment.
- **Offline first:** features and fixes must be verifiable without an API key. Use `scripts/verify-blueprint.sh`
  for blueprints and `python3 -m unittest discover -s tests -v` for everything else.
- **Blueprints stay `experimental`** until run for every listed architecture and database.
- **Defaults must run on a laptop** with nothing extra (SQLite, no Docker, no cloud accounts).
- **Retrofit never overwrites** existing files (`*.scaffold-proposed`).
- **CI lessons:** the harness and Windows jobs render with the renderer's default database, so a stack with a
  single database needs that fallback; CRLF checkouts on Windows break Prettier checks, hence `.gitattributes`.
- **PR hygiene:** one focused PR per change, run the offline tests and `claude plugin validate . --strict`
  before pushing, wait for the CI matrix before merging.
