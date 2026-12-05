# Specs

A spec is a short, reviewable description of a change, written **before** the code. Specs let
several people (or several Claude sessions) work in parallel without stepping on each other, and
leave a record of why things were built the way they were.

## Workflow

1. Run `/plan-feature <idea>`. Claude writes `specs/<YYYY-MM-DD>-<slug>.md` from
   [`_template.md`](_template.md) with status `draft`.
2. Review and edit the spec. Agree on scope, API and tests with whoever owns the affected
   {{UNITS}} (see `docs/team.md` if present).
3. Set the status to `approved`, then ask Claude to implement it ("implement specs/…").
4. Open a pull request that links the spec. When it merges, set the status to `done`.

Keep specs short: one to two pages. If a spec grows larger, split it.

## Status values

`draft` → `approved` → `in-progress` → `done` (or `dropped`, with a one-line reason).
