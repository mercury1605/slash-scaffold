# Changelog

## 0.1.0 - 2026-12-03

First release.

- `/slash-scaffold:scaffold` skill: silent inspection, three clickable question waves, pre-flight
  confirmation, generation, mandatory Verify, `scaffold.lock.json`.
- Blueprints for **Next.js 16 full-stack** and **FastAPI**, each with **modular monolith** and
  **layered** architectures, SQLite (default), in-memory or PostgreSQL (Docker Compose), a golden
  vertical slice (`/api/health` and `tasks` CRUD with tests), and optional GitHub Actions CI.
- AI-native harness at three levels (minimal, standard, full) with `/plan-feature`, `/verify`,
  `specs/`, and a team kit (ownership table, PR and issue templates).
- Retrofit mode that never overwrites existing files (`*.scaffold-proposed`, merged settings,
  baseline checks) and an experimental fallback for stacks without a blueprint.
- CI: manifest validation, a 12-combination blueprint matrix, offline unit tests, and a weekly
  real-Claude end-to-end run.
