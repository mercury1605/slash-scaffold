# Blueprint specification (v1)

A blueprint tells the `/scaffold` orchestrator how to build one stack. The orchestrator
(`skills/scaffold/SKILL.md`) owns the interview, the safety rules and the Verify loop; a blueprint
owns everything stack-specific. Only the one blueprint the user picks is loaded, so blueprints
can be detailed without costing context for other stacks.

Blueprints live in `skills/scaffold/blueprints/<id>.md`, with their verified reference files
(golden slice source, config, tests, Docker, CI) in `skills/scaffold/blueprints/<id>/`. Shipping
real files instead of describing code in prose is what makes the output reproducible and testable
by `scripts/verify-blueprint.sh`. Start from
[`_template.md`](../skills/scaffold/blueprints/_template.md).

## File layout

A blueprint is a Markdown file with YAML frontmatter followed by **seven numbered sections**, in
this order and with these exact headings, so the orchestrator can find them:

```
---
frontmatter
---
# Blueprint: <Display name>
## 1. Metadata & Prerequisites
## 2. Native CLI Initialization
## 3. Architecture Directory Mapping
## 4. Production Overlay & Dependencies
## 5. Golden Vertical Slice
## 6. AI Harness Injections
## 7. Verify Commands
```

Sections 1 to 6 follow the original design; section 7 is new and mandatory.

## Frontmatter

The orchestrator reads only the frontmatter when listing stacks, so it must be complete.

```yaml
---
id: fastapi                    # kebab-case, equals the file name without .md
name: FastAPI                  # shown in the Stack question
version: "1"                   # bump when generated output changes
status: stable                 # stable | experimental
summary: Python 3.12+ API with FastAPI, SQLModel and uv.   # one line, shown as option description
architectures: [modular-monolith, layered]
databases: [sqlite, postgres, none]
package-managers: [uv, pip]
requires:                      # checked in Step 0
  - { tool: python3, version: ">=3.12" }
  - { tool: uv, version: ">=0.5", optional: true }
verified-with:                 # filled in by the nightly CI (phase 5)
  date: null
  versions: {}
---
```

A blueprint may only be `stable` once its Verify commands pass for every combination of
`architectures` × `databases` it lists, on a clean machine. Until then it is `experimental`.

## Section requirements

### 1. Metadata & Prerequisites

- Required CLIs with minimum versions, and the install hint to show if one is missing.
- Context7 library IDs (or official doc URLs) for the main libraries, so the orchestrator can look
  up current APIs instead of guessing.
- Pinned major versions of the framework and key libraries.

### 2. Native CLI Initialization

- The exact command, **fully non-interactive** (every prompt answered by a flag, for example
  `--yes`, `--ts`, `--no-git`, `--use-pnpm`). A command that can hang waiting for input is a bug.
- One variant per package manager in `package-managers`.
- How to handle a greenfield folder that already contains `README.md`, `LICENSE`, `.gitignore` or
  `.git/` (for example: init into a temporary sibling folder, then move files in without
  overwriting).
- Cleanup: default files from the CLI that should be removed or replaced (demo pages, sample
  assets), listed explicitly.

### 3. Architecture Directory Mapping

One subsection per supported architecture, each with:

- A directory tree with one-line comments.
- Dependency rules (what may import what), stated so they can be copied into `CLAUDE.md`.
- Where a new feature goes, as a short recipe ("to add `projects`, create ...").

### 4. Production Overlay & Dependencies

- Packages to add (validation, ORM or DB driver, test framework, linter, formatter, type checker)
  with the exact install command per package manager.
- Configuration via environment variables with a documented `.env.example`. The app must boot with
  no `.env` file, using SQLite defaults.
- Error handling: one consistent error response shape (RFC 9457 Problem Details or
  `{ code, message, details }`).
- Database setup for each value in `databases`, including how the schema is created (migrations
  or create-on-start) and, for Postgres, a `docker-compose.yml` service.
- Docker files only when the user picked Docker or Postgres.

### 5. Golden Vertical Slice

The reference pattern every later feature copies. Must include:

- `GET /api/health` (or the stack's idiomatic path) returning status, version and a database check.
- A `tasks` module with full CRUD (create, list, get by id, update, delete), input validation and
  separate request/response schemas from persistence models.
- Tests: at least one unit test and one integration/API test covering the happy path and a
  validation failure (HTTP 400 or 422). Tests must use an isolated database (in-memory SQLite or a
  temporary file) and must not need Docker.
- For full-stack blueprints, a minimal page that lists and creates tasks.

For "Skeleton only", the orchestrator generates only the health endpoint and its test; the
blueprint must make clear which parts belong to the skeleton.

### 6. AI Harness Injections

Ship the data as `<id>/harness.json`; the shared templates in `skills/scaffold/harness/` turn it
into `CLAUDE.md`, `docs/architecture.md`, `.claude/settings.json`, the `/plan-feature` and
`/verify` skills, `specs/` and the team kit. Keys (see `fastapi/harness.json` for a full example):
`stackName`, `devUrl`, `healthPath`, `extraUrls`, `commands[]` (`name`, `run`, `purpose`; include
one named `dev`), `verify[]` (`name`, `run`, in order; must equal section 7 minus install and
smoke), `allow[]`, `deny[]`, `secretFiles[]`, `database{sqlite,none,postgres}`, `schemaChange`,
`testing`, `gotchas[]`, and per architecture: `name`, `tree`, `rules[]`, `addFeature`, `units`
(`modules` or `layers`), `unitList[]` (`name`, `paths[]`), `diagram` (Mermaid).
Optional, for a hand-written `harness.json` in fallback mode: `agentsImports[]`, the `AGENTS.md` files that
`CLAUDE.md` must import when the project has no `CLAUDE.md` yet.

The section in the Markdown blueprint describes the same content for humans:

Content the orchestrator puts into the generated project's harness:

- Commands: install, dev, lint, format, typecheck, build, test (must match section 7).
- `.claude/settings.json` `permissions.allow` entries for safe read, lint, test and build commands.
  Never pre-approve commands that deploy, publish, delete outside the project, or read secrets.
- Folder map and dependency rules for `CLAUDE.md`, per architecture.
- **Stack gotchas**: 3 to 7 concrete pitfalls for this stack (for example "Server Components cannot
  use hooks", "do not share a SQLModel session across requests").
- Optional `docs/architecture.md` content: a short explanation of the chosen architecture with a
  diagram in Mermaid.

### 7. Verify Commands (new, mandatory)

The commands the orchestrator runs in Step 6, and which `/verify` in the generated project runs.

- An ordered table with columns **step**, **command** (per package manager if different),
  **timeout**, and **pass condition** (normally exit code 0).
- Steps in this order, marking any that do not apply as `n/a`: `install`, `format-check`, `lint`,
  `typecheck`, `build`, `test`, and an optional `smoke` step that starts the app, requests the
  health endpoint and stops the app.
- Every command must be non-interactive, must not need network access after `install`, must not
  need Docker unless the user chose Postgres, and must exit non-zero on failure.
- Common failure modes and their correct fixes, so the fix loop does not reach for forbidden
  shortcuts (disabling rules, skipping tests).

## Review checklist for blueprint PRs

- [ ] Frontmatter is complete and `id` matches the file name.
- [ ] All seven sections are present with the exact headings.
- [ ] The native init command runs without any prompt.
- [ ] A clean run of `/slash-scaffold:scaffold stack=<id> arch=<a> db=<d> --yes` passes Verify for every
      listed combination (paste the `verify` block of `scaffold.lock.json` in the PR).
- [ ] No secrets, telemetry or paid services are required to boot.
