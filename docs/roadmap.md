# Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 0. Foundation | Plugin manifest, marketplace manifest, README, LICENSE, CONTRIBUTING, validation CI | done |
| 1. Orchestrator | `/scaffold` skill: silent inspection, 3 question waves (AskUserQuestion), pre-flight, mandatory Verify, `scaffold.lock.json`, retrofit safety rules, blueprint spec | done |
| 2. First blueprints | `nextjs-fullstack` and `fastapi` with verified reference files, modular monolith and layered, SQLite / in-memory / Postgres, golden vertical slice (`/health` + `tasks` CRUD + tests), LLM-free `scripts/verify-blueprint.sh` and a CI matrix (nightly + on change) | done |
| 3. AI-native SDLC layer | Harness templates + `harness.json` per blueprint, deterministic renderer, three levels (minimal, standard, full) plus team kit; `/verify` checked with a real Claude run (no permission prompts) and harness checks in the CI matrix | done |
| 4. Retrofit and fallback | `inspect_project.py` (read-only detection of stack, real check commands, architecture guess), retrofit harness from the project's own commands with merged settings and no example-slice claims, validated fallback harness data, `write_lock.py`, offline tests in CI; checked with real `/scaffold` retrofit runs | done |
| 5. CI and v0.1.0 | Nightly headless runs (`claude -p`) of the full `/scaffold` flow, demo GIF, tag v0.1.0 (LLM-free blueprint checks already run nightly since phase 2) | next |

Out of scope for v1: microservices, monorepos, authentication boilerplate, `/scaffold upgrade`.
