---
id: nestjs-api
name: NestJS API
version: "1"
status: stable
summary: TypeScript REST API with NestJS 12 (Express), Drizzle ORM, Zod and Vitest; Nest modules fit both architectures.
architectures: [modular-monolith, layered]
databases: [sqlite, postgres, none]
package-managers: [npm]
requires:
  - { tool: node, version: ">=20.19", install: "https://nodejs.org (LTS), or nvm install --lts" }
  - { tool: npm, version: ">=10" }
  - { tool: docker, optional: true, only-for: postgres }
verified-with:
  date: "2026-12-07"
  versions: { node: "22.23", "@nestjs/core": "12.6", drizzle-orm: "0.45", zod: "4.6", vitest: "4.1" }
---

# Blueprint: NestJS API

Reference files live next to this blueprint in `nestjs-api/`. They are the verified source of
truth: copy them, do not rewrite them from memory. `render.sh` there is the exact command
sequence, and `scripts/verify-blueprint.sh nestjs-api <arch> <db>` in the slash-scaffold
repository runs it end to end without an LLM.

```
nestjs-api/
├── common/             # src/main.ts, app.setup.ts, shared/http, db/database.module.ts, Vitest config + setup,
│                       # .env.example, .npmrc, gitignore.append
├── modular-monolith/   # src/ for the modular monolith (app.module.ts + modules/)
├── layered/            # src/ for the layered architecture (app.module.ts + controllers/, services/, ...)
├── db-sqlite/          # src/db/{schema,client}.ts + drizzle.config.ts for sqlite and none
├── db-postgres/        # same files for postgres
├── docker/             # docker-compose.yml (postgres only)
├── ci/                 # .github/workflows/ci.yml (quality = standard + GitHub Actions)
└── render.sh
```

Placeholders: `{{PROJECT_NAME}}`, `{{DEFAULT_DATABASE_URL}}` (section 4) and, in
`vitest.setup.ts`, `{{TEST_DATABASE_URL}}` (`:memory:` for sqlite/none, `pglite://memory` for
postgres). `common/gitignore.append` is appended to the generated `.gitignore`, not copied.

Why NestJS and not Django: Nest's module system maps directly onto both architectures (a Nest
module is a modular-monolith module; the layered variant lists the same providers in one root
module), its CLI is fully non-interactive with flags, and it reuses the Drizzle, Zod and Vitest
choices of `nextjs-fullstack`. Django's project/app layout, ORM and migrations would fight the
architecture mapping.

## 1. Metadata & Prerequisites

- **Required:** Node.js 20.19+ and npm (Nest 12 and Vite 8 need it). pnpm is not offered in v1.
- **Optional:** Docker with Compose v2, only for PostgreSQL.
- **Main libraries:** NestJS 12 (ESM, Express adapter), Drizzle ORM, `@libsql/client` (SQLite) or
  `postgres` (PostgreSQL), Zod 4, supertest. Dev: drizzle-kit, Vitest, oxlint, Prettier,
  `@electric-sql/pglite` (postgres tests only).
- **Docs lookup:** Context7 `/nestjs/docs.nestjs.com`, `/drizzle-team/drizzle-orm-docs`,
  `/colinhacks/zod`, `/vitest-dev/vitest`, or https://docs.nestjs.com (an LLM index is at
  https://docs.nestjs.com/llms.txt). Nest 12 is newer than most model training data: read the docs.
- `@nestjs/cli@12` pins the Nest major; other packages resolve to the latest release and are
  locked by `package-lock.json`, which the user commits.

## 2. Native CLI Initialization

```bash
CI=1 npx -y @nestjs/cli@12 new <dir> --package-manager npm --skip-git --skip-install --skip-skills \
  --no-observe --no-interactive </dev/null
```

- `--no-observe` keeps the app free of telemetry and accounts; `--skip-skills` and `--no-interactive`
  prevent prompts.
- Cleanup: delete the sample `src/app.*` and `src/main.ts`, `test/`, `vitest.config.e2e.ts`,
  `vitest.config.ts`, and the `AGENTS.md` / `CLAUDE.md` Nest writes (the harness writes `CLAUDE.md`).
- Then copy `common/` (this adds `.npmrc`, see below), run `npm install`, add libraries (see
  `render.sh`), copy the architecture and database folders, set the npm scripts, and run
  `npx drizzle-kit generate --name init` to create the first migration in `drizzle/`.
- `.npmrc` contains `legacy-peer-deps=true`: npm 10 crashes ("Cannot read properties of null
  (reading 'edgesOut')") on the peer dependencies of the Nest 12 template. It is harmless on npm 11+.
- If the folder already has `README.md`, `LICENSE` or `.gitignore`, run the CLI into a temporary
  sibling folder and move the files in without overwriting.

## 3. Architecture Directory Mapping

### Modular monolith

```
src/
├── main.ts, app.module.ts, app.setup.ts   # bootstrap, root module, configureApp() shared with tests
├── db/                         # schema.ts (all tables), client.ts, database.module.ts (DB token)
├── shared/http/                # problem.ts (errors + filter), zod.pipe.ts, parse-id.pipe.ts
└── modules/
    ├── health/                 # controller, module, spec
    └── tasks/
        ├── tasks.module.ts     # wires the module
        ├── tasks.controller.ts # HTTP endpoints
        ├── tasks.service.ts    # business rules
        ├── tasks.repository.ts # TaskStore (abstract) + Drizzle implementation
        ├── tasks.validation.ts # Zod request schemas
        └── *.spec.ts
```

Dependency rules: `controller → service → repository → db`. A module imports another module only
through its `*.module.ts` and exported service, never its repository or validation. `shared/` and
`db/` never import from `modules/`.

Adding a feature `projects`: add the table to `src/db/schema.ts` and run `npm run db:generate`; copy
`src/modules/tasks/` to `src/modules/projects/` and rename; import the new module in
`src/app.module.ts`.

### Layered

```
src/
├── main.ts, app.module.ts, app.setup.ts
├── controllers/                # HTTP endpoints (+ specs)
├── services/                   # business rules (+ unit tests)
├── repositories/               # TaskStore (abstract) + Drizzle implementation
├── validation/                 # Zod request schemas
├── shared/http/                # problem.ts, zod.pipe.ts, parse-id.pipe.ts
└── db/                         # schema.ts, client.ts, database.module.ts
```

Dependency rules: `controllers → services → repositories → db`; lower layers never import upper
ones. `app.module.ts` registers every controller and provider.

Adding a feature `projects`: add the table and migration, then one file in each of `validation/`,
`repositories/`, `services/`, `controllers/`, register them in `app.module.ts`, and add specs.

## 4. Production Overlay & Dependencies

Already included in the reference files:

- **CORS:** `configureApp` allows the origins in `CORS_ORIGINS` (default: the Vite dev server,
  `http://localhost:5173`; empty disables it), without credentials. Set it for a deployed frontend.
- **Config:** `PORT`, `DATABASE_URL` and `CORS_ORIGINS` environment variables, read from the process environment
  and an optional `.env` (loaded in `main.ts` with `process.loadEnvFile`). The app boots with no
  `.env`. `.env.example` documents them. `{{DEFAULT_DATABASE_URL}}` by database choice:

  | Database | Value |
  | --- | --- |
  | sqlite | `file:./dev.db` |
  | none | `:memory:` (data lost on restart) |
  | postgres | `postgres://app:app@localhost:5432/app` |

- **Database:** Drizzle ORM. `src/db/database.module.ts` provides one connection under the `DB`
  token and applies the SQL migrations in `drizzle/` at startup. Migrations are generated with
  `npm run db:generate` (never `drizzle-kit push`).
- **Errors:** `ProblemDetailsFilter` (global, installed by `configureApp`) returns RFC 9457
  Problem Details (`application/problem+json`): 404 from `NotFoundError`, 422 with an `errors`
  array from `ValidationError`, 400 for a bad id, 500 without details for anything unexpected.
- **API prefix:** every route lives under `/api` (set in `configureApp`).
- **CI** (quality = standard + GitHub Actions): copy `ci/`, which runs the section 7 checks.
- **Docker** (Postgres): copy `docker/`; `docker compose up -d --wait db` starts PostgreSQL 17.

## 5. Golden Vertical Slice

Included in the reference files for both architectures:

- `GET /api/health` → `{"status": "ok", "version": "0.1.0", "database": "ok"}` (runs `select 1`).
- `tasks` CRUD under `/api/tasks`: `POST` (201), `GET` list, `GET /:id`, `PATCH /:id`,
  `DELETE /:id` (204). Titles are trimmed and must be 1 to 200 characters. Request validation
  (Zod) is separate from the Drizzle table.
- Tests (8, Vitest, `*.spec.ts`): health; full CRUD cycle through supertest; empty title returns
  422 Problem Details; missing task returns 404; non-numeric id returns 400; three service unit
  tests with an in-memory fake `TaskStore`. API tests build the real `AppModule` on a fresh
  in-memory database (`vitest.setup.ts`), so they never touch `dev.db` and never need Docker.

**Skeleton only:** keep the health controller/module and its spec; delete the tasks files and
remove the tasks module (or controller and providers, in the layered variant) from
`app.module.ts`.

## 6. AI Harness Injections

The machine-readable source for the harness is `nestjs-api/harness.json`; `/scaffold` renders it
with `scripts/render_harness.py`. Keep this section and `harness.json` in sync.

- **Commands**

  | Purpose | Command |
  | --- | --- |
  | install | `npm install` |
  | dev server | `npm run start:dev` (http://localhost:3000, health at `/api/health`) |
  | format | `npm run format` |
  | lint | `npm run lint` |
  | typecheck | `npm run typecheck` |
  | test | `npm test` |
  | build | `npm run build` |
  | new migration | `npm run db:generate` |

- **`.claude/settings.json` allow list:** lint, format, typecheck, test, build, `db:generate`,
  `npm install`, and read-only git. Deny `npm publish`, `drizzle-kit push` and
  `docker compose down -v`.
- **Folder map:** the tree and dependency rules from section 3 for the chosen architecture.
- **Stack gotchas:** see `harness.json` (ESM `.js` import suffixes, runtime-type dependency
  injection, registering providers, Zod pipes, `configureApp` in tests, the `.npmrc` workaround).

## 7. Verify Commands

Run from the project root, in order:

| Step | Command | Timeout | Pass condition |
| --- | --- | --- | --- |
| install | `npm install` | 5 min | exit 0 |
| format-check | `npm run format:check` | 1 min | exit 0 |
| lint | `npm run lint` | 2 min | exit 0 |
| typecheck | `npm run typecheck` | 2 min | exit 0 |
| test | `npm test` | 3 min | exit 0, 8 tests pass (slice) or 1 (skeleton) |
| build | `npm run build` | 3 min | exit 0, `dist/` created |
| db-up | `docker compose up -d --wait db` (postgres only) | 3 min | exit 0 |
| smoke | start `PORT=3999 npm run start:prod`, request `http://localhost:3999/api/health`, stop the server | 1 min | HTTP 200 with `"status":"ok"` |

Stop the smoke server's whole process group: `npm run` spawns `node` as a child.

Common failures and correct fixes:

- `npm install` fails with `Cannot read properties of null (reading 'edgesOut')`: `.npmrc` is
  missing; copy `common/.npmrc` or use npm 11.
- `Nest can't resolve dependencies of X (?)`: the provider is not registered in the module, or the
  injected class was imported with `import type`.
- `ERR_MODULE_NOT_FOUND` for a relative import: add the `.js` suffix.
- `format-check` fails after an edit: run `npm run format` (formatting, not a rule change).
- `no such table: tasks` or `relation "tasks" does not exist`: the `drizzle/` migration was not
  generated; run `npx drizzle-kit generate --name init`.
