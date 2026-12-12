# Monorepo layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** `fastapi` or `nestjs-api` plus `react-spa` scaffold into one repository (`apps/api`, `apps/web`).

**Architecture:** `render_harness.py --app api=<dir> --app web=<dir>` composes the two `harness.json` files into one
root harness, using the existing templates, and writes one short `CLAUDE.md` per app.

**Tech Stack:** Python 3.9+ standard library, `unittest`, bash.

**Spec:** `docs/superpowers/specs/2026-12-12-monorepo-layout-design.md`

## Global Constraints

- Single-app output is byte-identical to `main`.
- Verify commands are `uv --directory apps/api ...` / `npm --prefix apps/web ...`, never `cd`.
- No hand-maintained copy of blueprint commands or gotchas.
- SQLite only; offline tests; no AI attribution trailers.

## Review Focus

- A blueprint command starting with neither `uv` nor `npm`: verify steps error, other commands use `cd`, never pre-approved.
- Secrets in `apps/*/.env` are denied for reading, not only `./.env`.
- Editing a file outside `apps/` runs no formatter and breaks nothing.
- `--app` with one app, an unknown name or a missing folder gives a readable error.
- CI job for each app installs from that app's lockfile.

## Tasks

1. **Composition** (`render_harness.py`, `harness/partials/app-claude.md`, `tests/test_monorepo.py`):
   `parse_apps(list[str]) -> dict[str, Path]`, `compose(apps, arch) -> dict` (same keys as `harness.json`);
   `--app`; root harness plus `apps/<x>/CLAUDE.md`.
2. **Format hook** (`format_on_edit.py`): `formatFile` may be a list of `{run, extensions, cwd}`.
3. **CI** (`render_harness.py --ci`): `compose_ci(apps) -> str`, jobs `api` and `web`.
4. **Lock and upgrade** (`write_lock.py`, `upgrade_project.py`, `lockfile.md`): top-level `apps`, `choices.layout`.
5. **Verify in CI** (`verify-blueprint.sh`, `scripts/check_contract.py`, `blueprints.yml`).
6. **Skill and docs** (`SKILL.md`, `interview.md`, README, roadmap, handoff, Vietnamese guide, CHANGELOG).

Each task: failing test first (`python -m unittest discover -s tests`), implement, commit.
