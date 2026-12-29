# Handoff: where the project stands and what to do next

Written 2026-12-12 for Claude Code CLI sessions on the maintainer's machine. Read `.claude/CLAUDE.md`
first (commands, CI, decisions, conventions), then this file. When a section here goes stale, update it in
the PR that makes it stale.

## State on 2026-12-29

- **Direction changed on 2026-12-24 (#69):** `/scaffold` will configure existing repositories for agent work
  instead of generating projects. Blueprints and the greenfield flow go away in 0.8.0. Everything below about
  blueprints describes what is still on `main`.
- **Since 0.7.0 (unreleased):** hub `url` and service page filling (#58, #64), `log_event` (#47), fixture
  repositories (#71), the token audit script (#52, still open: the first feature after a scaffold is not measured).
- **Version:** 0.7.0 in `.claude-plugin/plugin.json`, published. The maintainer creates the GitHub releases and
  tags.
- **#70 is answered** (results in the issue): a project skill named `verify` hides the bundled one, rules in
  `.claude/rules/` are followed as well as CLAUDE.md, and safety hooks need `onFailure: "block"`, because a
  crashing hook otherwise lets the edit through. Live checks must run in a normal folder: Claude Code does
  not load CLAUDE.md or rules from a session scratchpad.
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

The redesign, in the order set by #69 (done: #71 fixture repositories, #72 inspector signals and dry run):

1. #73: core pack, in three pull requests. Done: the rules file (existing projects get
   `.claude/rules/slash-scaffold.md` and no `CLAUDE.md`, which also closes #78). Next: permissions (`ask` for
   `git push` and the "Ask first" interview answers, today a line in the rules file; `deny` rules from `signals`)
   and `.worktreeinclude`. Then `/check` instead of `/verify` (an upgrade adds `/check` and leaves `/verify`),
   `onFailure: "block"` on safety hooks, and `log_event` and `/metrics` out of the defaults.
2. #74: Jira and GitHub recipes.
3. #75: delete the blueprints, only after the fixtures are green on `main`.
4. #76: doctor, remove, docs watch (replaces #61).
5. #77: opt-in agents pack (replaces the role list of #42, narrows #66).

Around it: #53 and #59 are re-scoped to the new direction, #54 comes after #73, #55 after #75. #34 (its
draft PR #36 is closed) and #48 are deferred. The authentication add-on and a fifth blueprint fall away with
the blueprints.

Known limits found with the fixtures:

- #79: ruff's default settings reject the generated hook scripts, so `/verify` can fail in a Python project that uses
  ruff. The `python` fixture excludes `.claude` until this is fixed.
- `docs/architecture.md` and `lessons/README.md` contain the date of the run, so a retrofit run on a later day
  still proposes them.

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
