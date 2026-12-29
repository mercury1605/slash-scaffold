# Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 0. Foundation | Plugin manifest, marketplace manifest, README, LICENSE, CONTRIBUTING, validation CI | done |
| 1. Orchestrator | `/scaffold` skill: silent inspection, 3 question waves (AskUserQuestion), pre-flight, mandatory Verify, `scaffold.lock.json`, retrofit safety rules, blueprint spec | done |
| 2. First blueprints | `nextjs-fullstack` and `fastapi` with verified reference files, modular monolith and layered, SQLite / in-memory / Postgres, golden vertical slice (`/health` + `tasks` CRUD + tests), LLM-free `scripts/verify-blueprint.sh` and a CI matrix (nightly + on change) | done |
| 3. AI-native SDLC layer | Harness templates + `harness.json` per blueprint, deterministic renderer, three levels (minimal, standard, full) plus team kit; `/verify` checked with a real Claude run (no permission prompts) and harness checks in the CI matrix | done |
| 4. Retrofit and fallback | `inspect_project.py` (read-only detection of stack, real check commands, architecture guess), retrofit harness from the project's own commands with merged settings and no example-slice claims, validated fallback harness data, `write_lock.py`, offline tests in CI; checked with real `/scaffold` retrofit runs | done |
| 5. CI and v0.1.0 | `scripts/e2e-scaffold.sh` and a weekly workflow running the real `/scaffold` skill headless (needs `ANTHROPIC_API_KEY`), demo GIF from a real run, changelog; v0.1.0 is tagged | done |
| 6. v0.2.0 | Guardrail hooks, `verifier` subagent, `REVIEW.md`, intent -> spec chain, harness checks and tests (from the AI-native SDLC playbook) | done |
| 7. v0.3.0 | `/scaffold upgrade`: bring projects scaffolded with 0.1.x up to the current harness from `scaffold.lock.json`, creating only missing files and proposing the rest (`upgrade_project.py`, offline tests); Windows-safe hooks with CI on `windows-latest`; `/metrics` git metrics; team kit safety (CODEOWNERS, `block_deploy.py`, `/postmortem`) | done |
| 8. Third blueprint | `nestjs-api` (NestJS 12, Drizzle, Zod, Vitest) with the same golden slice, added to the nightly verify matrix; blueprint consistency tests | done |
| 9. v0.4.0 | Skill selection in the interview (`--skills`); default project-scope skills on scaffold (`code-review`, `commit-commands`, `context7`, `skill-creator`, `ui-ux-pro-max`, `impeccable`) via `enabledPlugins` and `extraKnownMarketplaces`, merged on upgrade, opt out with `skills=none` | done |
| 10. v0.4.1 | Hardening: offline tests for the default skills (plugin ids, marketplaces, docs in sync, `--skills` parsing, idempotent merge) and renderer determinism across all blueprints and levels | done |
| 11. v0.5.0 | Fourth blueprint `react-spa` (React 19, Vite 8, Zod, Vitest, Testing Library): browser-only tasks slice in `localStorage`, optional `VITE_API_URL` to use a NestJS or FastAPI API; added to the verify matrix (experimental until CI is green; stable since v0.5.1) | done |
| 12. v0.6.0 | Monorepo layout (`layout=monorepo`): `fastapi` or `nestjs-api` plus `react-spa` in `apps/`, one composed harness and CI workflow, per-app formatter, `/tasks` contract check in the verify matrix (experimental until CI was green on `main`; stable after v0.6.0) | done |
| 13. v0.7.0 | Experimental context hub for services in separate repositories (`/scaffold hub`, #38); opt-in hooks `stop_verify.py` and `guard_harness.py` with hook config lint (#44); opt-in read-only `reviewer` subagent (`roles=review`, #41) | done |
| 14. v0.8.0 | New direction (#69): `/scaffold` sets up existing repositories and no longer creates projects. Dry run and one question wave (#72), `.claude/rules/slash-scaffold.md`, permissions and `/check` (#73), Jira and GitHub recipes (#74), blueprints and monorepo layout removed (#75) | done |

Phases 2, 8, 11 and 12 were removed again in v0.8.0; their code is in tag `v0.7.0`. So was `/metrics` (phase 7), and the
plugins of phase 9 are now enabled only on request.

Next: doctor, remove and a docs watch (#76), then an opt-in agents pack (#77).
