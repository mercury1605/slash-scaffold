# Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 0. Foundation | Plugin manifest, marketplace manifest, README, LICENSE, CONTRIBUTING, validation CI | done |
| 1. Orchestrator | `/scaffold` skill: silent inspection, 3 question waves (AskUserQuestion), pre-flight, mandatory Verify, `scaffold.lock.json`, retrofit safety rules, blueprint spec | done |
| 2. First blueprints | `nextjs-fullstack.md` and `fastapi.md`, each with modular monolith and layered, golden vertical slice (`/health` + `tasks` CRUD + tests); repeated manual runs until Verify is stable | next |
| 3. AI-native SDLC layer | Generated harness at three levels (minimal, standard, full) incl. `/plan-feature`, `/verify`, `specs/`, team module ownership | planned |
| 4. Retrofit and fallback | Hardened retrofit flow (`*.scaffold-proposed`, baseline checks) and experimental fallback for other stacks | planned |
| 5. CI and v0.1.0 | Nightly headless runs (`claude -p`) of every blueprint combination, demo GIF, tag v0.1.0 | planned |

Out of scope for v1: microservices, monorepos, authentication boilerplate, `/scaffold upgrade`.
