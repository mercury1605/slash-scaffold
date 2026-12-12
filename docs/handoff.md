# Handoff: where the project stands and what to do next

Written 2026-12-12 for Claude Code CLI sessions on the maintainer's machine. Read `.claude/CLAUDE.md`
first (commands, CI, decisions, conventions), then this file. When a section here goes stale, update it in
the PR that makes it stale.

## State on 2026-12-12

- **Version:** 0.6.0 in `.claude-plugin/plugin.json` (`agents=` option, issue #34). The maintainer creates the
  GitHub releases and tags; v0.5.0 is the last one published so far.
- **Follow-ups for other agents:** guardrail hooks for Codex and Antigravity, adding an agent through
  `/scaffold upgrade`, and verifying how to check loaded rules in Codex (`docs/agents.md`).
- **Blueprints:** all four are stable. The verify matrix has 20 combinations (`react-spa` runs only with
  database `none`).
- **Tests:** offline (`python3 -m unittest discover -s tests -v`), no API key needed. The weekly
  real-Claude end-to-end run stays disabled (no budget for an API key), so prefer proposals that need no paid
  API calls. `actions/upload-artifact@v7` has not run yet, because only that workflow uses it.

## Plan, in recommended order

### Known gaps from the 0.5.1 review

- The NestJS and FastAPI blueprints do not enable CORS, so `react-spa` with `VITE_API_URL` pointing at
  them is blocked by the browser until the user allows the dev origin.
- `inspect_project.py` returns no blueprint for React + Vite, so retrofit does not use the `react-spa` gotchas.

### Optional: HTTP contract test

A script that starts a `nestjs-api` project and a `react-spa` project, sets `VITE_API_URL`, and checks the
`HttpTaskStore` contract (`GET/POST /tasks`, `PATCH/DELETE /tasks/:id`) against the real API. Runs locally
and in CI, no key needed.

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
