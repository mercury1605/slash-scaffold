# Handoff: where the project stands and what to do next

Written 2026-12-12 for Claude Code CLI sessions on the maintainer's machine. Read `.claude/CLAUDE.md`
first (commands, CI, decisions, conventions), then this file. When a section here goes stale, update it in
the PR that makes it stale.

## State on 2026-12-18

- **Since 0.7.0 (unreleased):** hub `url` and service page filling (#58, #64), `log_event` (#47).
- **Version:** 0.7.0 in `.claude-plugin/plugin.json` (context hub #38, hook set wave 1 #44, reviewer
  subagent #41; the maintainer tested them before the release). The maintainer creates the GitHub releases
  and tags: `v0.7.0` goes on the merge commit of the release PR. `v0.6.0` is published and includes 0.5.1,
  which has no release or tag of its own.
- **Open:** #48 (custom metrics.json and static HTML report), #42
  (agent team, extends #41) and the token cost issues #52 (audit script), #53 (cheaper defaults), #54
  (trim-output hook) and #55 (slimmer SKILL.md), not yet placed in the order. #34 (Codex and Antigravity) is deferred, with draft PR #36 on
  `feat/agents-option`; it needs a new release number before it can merge. Claude Code comes first.
- **Blueprints:** all four are stable. The verify matrix has 20 combinations (`react-spa` runs only with
  database `none`) and 2 monorepo pairs.
- **Hooks:** wave 1 of the hook set (#44) adds opt-in `stop_verify.py` and `guard_harness.py`
  (`--hooks`), hook config warnings in `scripts/check_harness.py`, payload-driven tests in
  `tests/test_hooks.py` and `docs/claude-code-paths.md` (events, docs links, minimum Claude Code version).
  Next waves: `session_context`, `precompact_notes`, `guard_bash` (absorbs `block_deploy`),
  `no_test_tampering`, and `Bash`/`NotebookEdit` coverage for both `protect_paths` and `guard_harness`
  (today a speed bump: `touch .claude/harness-edit.on` from Bash unlocks it) (wave 2); `role_guard` and
  subagent hooks with #42 (wave 3, building on the `agent_type` guard that #41 shipped); approval gates and `approve.py` (wave 4). The metrics log (wave 5) is done (#47).
  The live-session checks listed in #44 (real payload field names, matcher and `if`, the Stop block cap,
  Windows latency) are still open.
- **Tests:** offline (`python3 -m unittest discover -s tests -v`), no API key needed. The weekly
  real-Claude end-to-end run stays disabled (no budget for an API key), so prefer proposals that need no paid
  API calls. `actions/upload-artifact@v7` has not run yet, because only that workflow uses it.

## Plan, in recommended order

### Metrics (#47, #48) and agent roles (#42)

The agreed order (maintainer, 2026-12-12, from `plans/next-steps-2026-12.md`) was #38, #44, #47, #41.
#38, #44, #41 and #47 are done.

- #48 depends on #47, and comes only once there is real data.
- #42 is the agent-team roadmap, opened in stages after #41, each stage measured before the next.
- #34 and draft PR #36 (Codex and Antigravity) stay deferred and need a new release number.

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
