# Handoff: where the project stands and what to do next

Written 2026-12-12 for Claude Code CLI sessions on the maintainer's machine. Read `.claude/CLAUDE.md`
first (commands, CI, decisions, conventions), then this file. When a section here goes stale, update it in
the PR that makes it stale.

## State on 2026-12-29

- **Direction (#69, decided 2026-12-24):** `/scaffold` sets up existing repositories for agent work and no longer creates
  projects. The blueprints, the monorepo layout and the sample slice left in 0.8.0 (#75); their code is in tag `v0.7.0`.
- **Version:** 0.8.0 in `.claude-plugin/plugin.json`. The maintainer creates the GitHub release and tag.
- **Upgrades of old projects:** locks written by 0.1.x to 0.7.0 with `mode: greenfield` must keep upgrading for at least two
  releases after 0.8.0. Two such projects are in `tests/fixtures/old-projects/`.
- **Token audit** (#52): the script exists; the issue stays open because the first feature after a scaffold is not measured.
- **#70 is answered** (results in the issue): a project skill named `verify` hides the bundled one, rules in
  `.claude/rules/` are followed as well as CLAUDE.md, and safety hooks need `onFailure: "block"`, because a
  crashing hook otherwise lets the edit through. Live checks must run in a normal folder: Claude Code does
  not load CLAUDE.md or rules from a session scratchpad.
- **Hooks:** wave 1 of the hook set (#44) adds opt-in `stop_verify.py` and `guard_harness.py`
  (`--hooks`), hook config warnings in `scripts/check_harness.py`, payload-driven tests in
  `tests/test_hooks.py` and `docs/claude-code-paths.md` (events, docs links, minimum Claude Code version).
  Next waves: `session_context`, `precompact_notes`, `guard_bash` (absorbs `block_deploy`),
  `no_test_tampering`, and `Bash`/`NotebookEdit` coverage for both `protect_paths` and `guard_harness`
  (today a speed bump: `touch .claude/harness-edit.on` from Bash unlocks it) (wave 2); `role_guard` and
  subagent hooks with #42 (wave 3, building on the `agent_type` guard that #41 shipped); approval gates and `approve.py` (wave 4). The metrics log (wave 5, #47) was removed again in #73.
  The live-session checks listed in #44 (real payload field names, matcher and `if`, the Stop block cap,
  Windows latency) are still open.
- **Tests:** offline (`python3 -m unittest discover -s tests -v`), no API key needed. The weekly
  real-Claude end-to-end run stays disabled (no budget for an API key), so prefer proposals that need no paid
  API calls. `actions/upload-artifact@v7` has not run yet, because only that workflow uses it.

## Plan, in recommended order

The redesign of #69. Done: #71 to #75, and the doctor and remove part of #76 (`maintain_project.py`, replaces #61).

1. #76: the weekly docs watch.
2. #77: opt-in agents pack (replaces the role list of #42, narrows #66).

Around it: #53, #54, #55 and #59 are re-scoped to the new direction. #34 (its draft PR #36 is closed) and #48 are deferred.

Known limits found with the fixtures:

- #79: ruff's default settings reject the generated hook scripts, so `/check` can fail in a Python project that uses
  ruff. The `python` fixture excludes `.claude` until this is fixed.
- The Jira recipe (`harness/tools/jira/`) was never tried against a real Jira site. Its tool names come from Atlassian's
  docs of 2026-12-29 (`tests/fixtures/atlassian-tools.json`); check them again when the recipe changes.
- The 0.8.0 `SKILL.md` was reviewed and its commands are tested, but it was never run end to end with a real Claude session.
- `harness=minimal` with `team=team`: `docs/team.md` and `lessons/README.md` mention `/postmortem` and `block_deploy.py`,
  which only the standard and full harness have.
- A second `/scaffold` run writes `scaffold.lock.json.scaffold-proposed`. `doctor` and `remove` read both files, `upgrade` only the first,
  and a third run replaces the second list.
- `/scaffold --yes` in an already scaffolded project has no clear default (upgrade, continue or stop).
- `docs/architecture.md` and `lessons/README.md` contain the date of the run, so a run on a later day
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
- **Offline first:** features and fixes must be verifiable without an API key, with `python3 -m unittest discover -s tests -v`.
- **Defaults must run on a laptop** with nothing extra (no Docker, no cloud accounts).
- **Never overwrite** existing files (`*.scaffold-proposed`).
- **CI lessons:** CRLF checkouts on Windows break Prettier checks, hence `.gitattributes`.
- **PR hygiene:** one focused PR per change, run the offline tests and `claude plugin validate . --strict`
  before pushing, wait for CI before merging.
