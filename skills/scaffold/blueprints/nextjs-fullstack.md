---
id: nextjs-fullstack
name: Next.js full-stack
version: "1"
status: stable
summary: TypeScript web app with UI and API in one Next.js project (App Router, Drizzle ORM, Zod, Vitest, Tailwind).
architectures: [modular-monolith, layered]
databases: [sqlite, postgres, none]
package-managers: [npm]
requires:
  - { tool: node, version: ">=20.9", install: "https://nodejs.org (LTS), or nvm install --lts" }
  - { tool: npm, version: ">=10" }
  - { tool: docker, optional: true, only-for: postgres }
verified-with:
  date: "2026-12-02"
  versions: { node: "22.23", next: "16.5", react: "19.3", drizzle-orm: "0.45", "@libsql/client": "0.18", zod: "4.6", vitest: "5.1" }
---

# Blueprint: Next.js full-stack

Reference files live next to this blueprint in `nextjs-fullstack/`. They are the verified source
of truth: copy them, do not rewrite them from memory. `render.sh` there is the exact command
sequence, and `scripts/verify-blueprint.sh nextjs-fullstack <arch> <db>` in the slash-scaffold
repository runs it end to end without an LLM.

```
nextjs-fullstack/
├── common/             # Vitest config and setup, .env.example, .gitignore additions
├── modular-monolith/   # src/ for the modular monolith
├── layered/            # src/ for the layered architecture
├── db-sqlite/          # src/db + drizzle.config.ts for sqlite and none
├── db-postgres/        # src/db + drizzle.config.ts for postgres
├── docker/             # docker-compose.yml (postgres only)
├── ci/                 # .github/workflows/ci.yml (quality = standard + GitHub Actions)
└── render.sh
```

Placeholders: `{{PROJECT_NAME}}`, `{{DEFAULT_DATABASE_URL}}` (section 4) and, in
`vitest.setup.ts`, `{{TEST_DATABASE_URL}}` (`:memory:` for sqlite/none, `pglite://memory` for
postgres). `common/gitignore.append` is appended to the generated `.gitignore`, not copied.

## 1. Metadata & Prerequisites

- **Required:** Node.js 20.9+ and npm (pnpm is not offered in v1).
- **Optional:** Docker with Compose v2, only for PostgreSQL.
- **Main libraries:** Next.js 16 (App Router, Turbopack, Cache Components on by default),
  React 19, Tailwind CSS 4, Drizzle ORM, `@libsql/client` (SQLite) or `postgres` (PostgreSQL),
  Zod 4. Dev: drizzle-kit, Vitest, `@electric-sql/pglite` (postgres tests only).
- **Docs lookup:** Context7 `/vercel/next.js`, `/drizzle-team/drizzle-orm-docs`, `/colinhacks/zod`,
  `/vitest-dev/vitest`, or https://nextjs.org/docs, https://orm.drizzle.team.
- `create-next-app@16` pins the Next.js major; other packages resolve to the latest release and are
  locked by `package-lock.json`, which the user commits.

## 2. Native CLI Initialization

```bash
CI=1 npx -y create-next-app@16 <dir> --ts --tailwind --eslint --app --src-dir --import-alias "@/*" \
  --use-npm --disable-git --no-react-compiler --no-agents-md --no-agent-feedback --yes </dev/null
```

- Every option is given as a flag and stdin is closed, so it never prompts.
- `create-next-app` refuses folders that contain files it would create. If the target folder
  already holds `README.md`, `LICENSE`, `.gitignore` or `.git/`, create the app in a temporary
  sibling folder, then move its files in, skipping any path that already exists (merge
  `.gitignore` by appending missing lines). Use `.` only for a truly empty folder.
- `--disable-git`: the orchestrator runs `git init` and the first commit itself (SKILL.md Step 7b), after Verify passes.
- **Cleanup:** delete `src/app/page.tsx` (replaced by the reference file) and `public/*.svg`.
  Keep `layout.tsx`, `globals.css` and `favicon.ico`; set `metadata.title` in `layout.tsx` to
  the project name.

Then install packages:

```bash
npm install drizzle-orm zod
npm install @libsql/client                          # sqlite, none
npm install postgres && npm install -D @electric-sql/pglite   # postgres
npm install -D drizzle-kit vitest @types/node@22
```

`@types/node@22` is required: Vitest 5 rejects the `@types/node@20` that `create-next-app` installs.

Copy `common/`, the architecture folder, the matching `db-*` folder, and `docker/` for postgres.
Then add scripts and generate the first migration:

```bash
npm pkg set scripts.typecheck="next typegen && tsc --noEmit" scripts.test="vitest run" \
  scripts.db:generate="drizzle-kit generate"
npx drizzle-kit generate --name init
```

## 3. Architecture Directory Mapping

Both architectures share `src/db/` (Drizzle schema and client) and keep `src/app/` thin: route
files only add Next.js specifics (such as `await connection()`) and call a handler.

### Modular monolith

```
src/
├── app/                        # Next.js routing only
│   ├── page.tsx                # composes module components
│   └── api/{health,tasks}/…/route.ts
├── db/                         # schema.ts (all tables), client.ts (getDb, ping)
├── shared/http/problem.ts      # Problem Details helpers, NotFoundError
└── modules/
    ├── health/http.ts
    └── tasks/
        ├── index.ts            # public surface: the only import path for other code
        ├── validation.ts       # Zod request schemas
        ├── repository.ts       # Drizzle queries
        ├── service.ts          # business rules
        ├── http.ts             # route handler logic
        ├── actions.ts          # server actions
        ├── components/         # task-form.tsx (client), task-list.tsx
        └── *.test.ts
```

Dependency rules: `http/actions/components → service → repository → db`. Code outside a module
imports only from `@/modules/<name>` (its `index.ts`) or its `http.ts` from a route file. Modules
never import another module's internals. `shared/` and `db/` never import from `modules/`.

Adding a feature `projects`: add the table to `src/db/schema.ts`, run `npm run db:generate`, copy
`src/modules/tasks/` to `src/modules/projects/`, rename, and add route files under
`src/app/api/projects/`.

### Layered

```
src/
├── app/                        # routing: pages and thin route files
├── components/                 # task-form.tsx, task-list.tsx
├── actions/                    # task-actions.ts (server actions)
├── controllers/                # task-controller.ts, health-controller.ts (+ tests)
├── services/                   # task-service.ts (+ unit test)
├── repositories/               # task-repository.ts
├── validation/                 # task.ts (Zod)
├── lib/problem.ts
└── db/                         # schema.ts, client.ts
```

Dependency rules: `app → controllers/actions/components → services → repositories → db`.
Lower layers never import upper ones; components never import repositories or `db`.

Adding a feature: one file per layer, plus the table in `src/db/schema.ts` and
`npm run db:generate`.

## 4. Production Overlay & Dependencies

Already included in the reference files:

- **Config:** `DATABASE_URL`, read in `src/db/client.ts` with a built-in default, so the app runs
  with no `.env.local`. `.env.example` documents it. `{{DEFAULT_DATABASE_URL}}`:

  | Database | Value |
  | --- | --- |
  | sqlite | `file:./dev.db` |
  | none | `:memory:` (data lost on restart) |
  | postgres | `postgres://app:app@localhost:5432/app` |

- **Migrations:** Drizzle Kit writes SQL to `drizzle/`; `getDb()` applies pending migrations on
  first use. After changing `schema.ts`, run `npm run db:generate` and commit the new SQL.
- **Errors:** route handlers return RFC 9457 Problem Details: 422 with Zod issues, 400 for a bad
  id, 404 from `NotFoundError`, 500 without leaking internals.
- **CI** (quality = standard + GitHub Actions): copy `ci/`, which adds `.github/workflows/ci.yml`
  running lint, typecheck, test and build on every push and pull request.
- **Postgres:** `docker/docker-compose.yml` runs `postgres:17-alpine`; start it with
  `docker compose up -d --wait db`. A Dockerfile for the app is not included in v1.
- **OpenAPI extra:** not built in for Next.js; skip it in v1 and say so in the pre-flight.

## 5. Golden Vertical Slice

Included for both architectures:

- `GET /api/health` → `{"status":"ok","version":"0.1.0","database":"ok"}`, 503 when the database
  does not answer.
- `tasks` REST API: `GET`/`POST /api/tasks`, `GET`/`PATCH`/`DELETE /api/tasks/[id]`.
- UI at `/`: a server-rendered task list streamed inside `<Suspense>`, a client form using a server
  action with validation feedback, and a done toggle.
- Tests (7, Vitest): health; full CRUD cycle through the HTTP handlers; empty title → 422 Problem
  Details; missing task → 404; three service unit tests with a fake store. Each test gets a fresh
  in-memory database (libSQL `:memory:` or PGlite), so tests never need Docker or a server.

**Skeleton only:** keep `src/db/`, the problem helpers, the health handler, route and test; remove
the tasks files and routes; make `page.tsx` a static page with the project name. Keep the
`tasks` table so the first migration is not empty, or drop it and skip `drizzle-kit generate`.

## 6. AI Harness Injections

The machine-readable source for the harness is `nextjs-fullstack/harness.json` (commands, verify
steps, allow/deny lists, architecture trees and rules, gotchas); `/scaffold` renders it with
`scripts/render_harness.py`. Keep this section and `harness.json` in sync.

- **Commands**

  | Purpose | Command |
  | --- | --- |
  | install | `npm install` |
  | dev server | `npm run dev` (http://localhost:3000, health at `/api/health`) |
  | lint | `npm run lint` |
  | typecheck | `npm run typecheck` |
  | test | `npm test` (watch mode: `npx vitest`) |
  | build | `npm run build` |
  | new migration | `npm run db:generate` |

- **`.claude/settings.json` allow list:** `Bash(npm run lint)`, `Bash(npm run typecheck)`,
  `Bash(npm test)`, `Bash(npm test *)`, `Bash(npx vitest *)`, `Bash(npm run build)`,
  `Bash(npm run db:generate)`, `Bash(npm install)`, `Bash(docker compose ps)`.
  Do not pre-approve `npm publish`, `npx drizzle-kit push` (it changes the database without a
  migration file), `docker compose down -v`, or reading `.env*` files.
- **Folder map:** the tree and dependency rules from section 3 for the chosen architecture.
- **Stack gotchas** (copy into `CLAUDE.md`):
  - Cache Components is on: anything that reads the database during render must sit inside
    `<Suspense>` after `await connection()`, or the build fails with "uncached or runtime data
    during prerendering". Do not add `export const dynamic`; it is not allowed with Cache Components.
  - `GET` route handlers are prerendered at build time unless they call `await connection()`;
    keep that call in the route file, not in the tested handler (it throws outside a request).
  - Server Components cannot use hooks or event handlers; put interactivity in `"use client"`
    components and mutations in server actions that call the service, then `revalidatePath`.
  - Never import `@/db/*` or repositories from client components.
  - Schema changes need `npm run db:generate` and a committed migration in `drizzle/`.
  - `next/font/google` downloads fonts during `npm run build`; offline builds need the font
    removed from `layout.tsx` or switched to `next/font/local`.

## 7. Verify Commands

Run from the project root, in order:

| Step | Command | Timeout | Pass condition |
| --- | --- | --- | --- |
| install | `npm install` | 5 min | exit 0 |
| format-check | n/a (no formatter in v1) | | |
| lint | `npm run lint` | 2 min | exit 0 |
| typecheck | `npm run typecheck` | 2 min | exit 0 |
| test | `npm test` | 3 min | exit 0, 7 tests pass (slice) or 1 (skeleton) |
| build | `npm run build` | 5 min | exit 0; `/api/health` and `/api/tasks` show as `ƒ` (dynamic) |
| db-up | `docker compose up -d --wait db` (postgres only) | 3 min | exit 0 |
| smoke | start `PORT=3999 npm start`, request `http://localhost:3999/api/health`, stop the server | 1 min | HTTP 200 with `"status":"ok"` |

Stop the smoke server's whole process group: `npm start` spawns `next-server` as a child.

Common failures and correct fixes:

- `ERESOLVE ... peerOptional @types/node` when installing Vitest: install `@types/node@22`.
- Build error "uncached or runtime data during prerendering": wrap the data-reading component in
  `<Suspense>` and call `await connection()` inside it.
- `/api/health` shows `○` (static) in the build output: the route file is missing
  `await connection()`.
- `connection()` errors in Vitest: a test imported a route file; test the handler in
  `http.ts` / the controller instead.
- `no such table: tasks` or `relation "tasks" does not exist`: the `drizzle/` migration was not
  generated; run `npx drizzle-kit generate --name init`.
