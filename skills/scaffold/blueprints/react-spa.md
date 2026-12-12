---
id: react-spa
name: React SPA
version: "1"
status: stable
summary: Browser-only React 19 app with Vite 8, TypeScript, Zod and Vitest; tasks live in localStorage and can switch to a real API.
architectures: [modular-monolith, layered]
databases: [none]
package-managers: [npm]
requires:
  - { tool: node, version: ">=20.19", install: "https://nodejs.org (LTS), or nvm install --lts" }
  - { tool: npm, version: ">=10" }
verified-with:
  date: 2026-12-12
  versions: { node: "22.23", react: "19.3", vite: "8.4", vitest: "5.1", zod: "4.6", typescript: "7.0" }
---

# Blueprint: React SPA

Reference files live next to this blueprint in `react-spa/`. They are the verified source of
truth: copy them, do not rewrite them from memory. `render.sh` there is the exact command
sequence, and `scripts/verify-blueprint.sh react-spa <arch> none` in the slash-scaffold
repository runs it end to end without an LLM.

```
react-spa/
├── common/             # vite.config.ts (Vitest inside), src/main.tsx, index.css, test/setup.ts, vite-env.d.ts,
│                       # public/health.json, .prettierrc.json, .env.example, gitignore.append
├── modular-monolith/   # src/ with feature folders (features/tasks/, shared/)
├── layered/            # src/ with components/, hooks/, services/, schemas/, lib/
├── ci/                 # .github/workflows/ci.yml (quality = standard + GitHub Actions)
└── render.sh
```

Placeholder: `{{PROJECT_NAME}}` (in `App.tsx`). There is no database: the interview's database
question is skipped for this stack and the value is always `none`.

Why a localStorage slice: a single-page app has no server of its own, so the golden slice is a
working tasks screen behind a `TaskStore` interface. The default `LocalTaskStore` needs nothing
(laptop-only, no Docker, no accounts). Setting `VITE_API_URL` swaps in `HttpTaskStore`, which speaks
the same `/tasks` contract as the `nestjs-api` and `fastapi` blueprints, so a student team can
scaffold a frontend and a backend separately and connect them with one variable.

## 1. Metadata & Prerequisites

- **Required:** Node.js 20.19+ and npm (Vite 8 needs it). pnpm is not offered in v1.
- **Main libraries:** React 19, Vite 8 with `@vitejs/plugin-react`, TypeScript, Zod 4. Dev: Vitest
  with jsdom, Testing Library (`react`, `jest-dom`, `user-event`), oxlint, Prettier.
- **Docs lookup:** Context7 `/facebook/react`, `/vitejs/vite`, `/vitest-dev/vitest`,
  `/testing-library/testing-library-docs`, `/colinhacks/zod`, or https://react.dev and https://vite.dev.
- `create-vite@9` pins the template; other packages resolve to the latest release and are locked by
  `package-lock.json`, which the user commits.

## 2. Native CLI Initialization

```bash
CI=1 npx -y create-vite@9 <dir> --template react-ts --no-interactive --no-immediate </dev/null
```

- `--no-interactive` answers every prompt; `--no-immediate` stops it from installing and starting
  the dev server by itself.
- Cleanup: delete the sample `README.md`, `src/App.tsx`, `src/App.css`, `src/index.css`,
  `src/main.tsx`, `src/assets/` and `public/icons.svg`; keep `index.html`, the favicon, the
  tsconfig files and `.oxlintrc.json`. Set the `<title>` in `index.html` to the project name.
- Then `npm install zod` and the dev tools (see `render.sh`), copy `common/`, the architecture
  folder and `ci/`, and set the npm scripts (`typecheck`, `test`, `test:watch`, `format`,
  `format:check`). `lint`, `build`, `dev` and `preview` already exist.
- If the folder already has `README.md`, `LICENSE` or `.gitignore`, run the CLI into a temporary
  sibling folder and move the files in without overwriting.

## 3. Architecture Directory Mapping

### Modular monolith (feature folders)

```
src/
├── main.tsx, App.tsx, index.css   # entry, root component, global styles
├── test/setup.ts              # Vitest setup
├── shared/                    # code used by several features
└── features/
    └── tasks/
        ├── task.schema.ts     # Zod schemas and types
        ├── task.store.ts      # TaskStore interface, LocalTaskStore, HttpTaskStore
        ├── use-tasks.ts       # hook: state and actions
        ├── TaskList.tsx       # UI
        └── *.test.ts(x)
public/health.json             # static health file for smoke checks
```

Dependency rules: `component → hook → store → schema`. A feature imports another feature only
through its exported hook or component, never its store or schema internals. `shared/` never
imports from `features/`.

Adding a feature `projects`: copy `src/features/tasks/` to `src/features/projects/` and rename,
adjust schema, store, hook and UI, and render the new screen from `src/App.tsx`.

### Layered

```
src/
├── main.tsx, App.tsx, index.css
├── test/setup.ts
├── components/                # UI (+ tests)
├── hooks/                     # state and actions
├── services/                  # TaskStore interface, LocalTaskStore, HttpTaskStore (+ tests)
├── schemas/                   # Zod schemas and types
└── lib/                       # small helpers and cross-cutting tests
public/health.json
```

Dependency rules: `components → hooks → services → schemas`; lower layers never import upper
ones; `lib/` imports from none of them.

Adding a feature `projects`: one file in each of `schemas/`, `services/`, `hooks/`, `components/`,
render the component from `src/App.tsx`, and add tests.

## 4. Production Overlay & Dependencies

Already included in the reference files:

- **Config:** one optional variable, `VITE_API_URL` (empty by default, see `.env.example`; copy to
  `.env.local`). Vite exposes only `VITE_` variables to the browser and everything in them is
  public, so no secrets. `{{DEFAULT_DATABASE_URL}}` is not used.
- **Storage:** `LocalTaskStore` keeps tasks as JSON in `localStorage` and ignores corrupt data.
  `HttpTaskStore` calls `<VITE_API_URL>/tasks` and shows the `detail` of RFC 9457 Problem Details
  errors. Both validate input and parse output with the Zod schemas.
- **Static health file:** `public/health.json` (`{"status":"ok"}`), served at `/health.json`.
- **CORS:** a real API on another origin must allow this app's origin. The NestJS and FastAPI
  blueprints allow the dev server (`http://localhost:5173`) by default and take `CORS_ORIGINS` for
  others; this is an API setting, not a change to the SPA.
- **CI** (quality = standard + GitHub Actions): copy `ci/`, which runs the section 7 checks.
- **Docker:** none. Deploy the `dist/` folder to any static host.

## 5. Golden Vertical Slice

Included in the reference files for both architectures:

- A tasks screen: add (title trimmed, 1 to 200 characters), list, mark done, delete, with an error
  message (`role="alert"`) for invalid input or failed requests, plus loading and empty states.
- `GET /health.json` → `{"status":"ok","version":"0.1.0"}` (static file).
- Tests (11, Vitest + Testing Library): store create/list/update/remove cycle, empty title,
  missing task, persistence and corrupt data, `HttpTaskStore` URL and parsing, Problem Details
  errors, store factory choice, three component tests (add, toggle and delete, empty title) and
  the health file.

**Skeleton only:** keep `main.tsx`, `App.tsx` (render a heading only), `test/setup.ts` and the
health test; delete the tasks files.

## 6. AI Harness Injections

The machine-readable source for the harness is `react-spa/harness.json`; `/scaffold` renders it
with `scripts/render_harness.py`. Keep this section and `harness.json` in sync.

- **Commands**

  | Purpose | Command |
  | --- | --- |
  | install | `npm install` |
  | dev server | `npm run dev` (http://localhost:5173, health at `/health.json`) |
  | format | `npm run format` |
  | lint | `npm run lint` |
  | typecheck | `npm run typecheck` |
  | test | `npm test` |
  | build | `npm run build` |
  | preview build | `npm run preview` |

- **`.claude/settings.json` allow list:** lint, format, typecheck, test, build, `npm install`, and
  read-only git. Deny `npm publish`.
- **Folder map:** the tree and dependency rules from section 3 for the chosen architecture.
- **Stack gotchas:** see `harness.json` (`VITE_` variables are public, `erasableSyntaxOnly`, data
  access only through hooks and the store, untrusted input parsed with Zod, no secrets in a SPA,
  explicit Vitest imports, rules of hooks).

## 7. Verify Commands

Run from the project root, in order:

| Step | Command | Timeout | Pass condition |
| --- | --- | --- | --- |
| install | `npm install` | 5 min | exit 0 |
| format-check | `npm run format:check` | 1 min | exit 0 |
| lint | `npm run lint` | 2 min | exit 0 |
| typecheck | `npm run typecheck` | 2 min | exit 0 |
| test | `npm test` | 3 min | exit 0, 11 tests pass (slice) or 1 (skeleton) |
| build | `npm run build` | 3 min | exit 0, `dist/` created |
| smoke | start `npx vite preview --port 3999 --strictPort`, request `http://localhost:3999/health.json`, stop the server | 1 min | HTTP 200 with `"status":"ok"` |

Stop the smoke server's whole process group: `npx` spawns `node` as a child.

Common failures and correct fixes:

- `format-check` fails after an edit: run `npm run format` (formatting, not a rule change).
- `TS1294` or an error about `enum` or a constructor parameter property: `erasableSyntaxOnly` is
  on; use a plain object or union type and declare fields explicitly.
- `Cannot find name 'describe'`: import `describe`, `it` and `expect` from `vitest`.
- `toBeInTheDocument is not a function`: `src/test/setup.ts` is missing or not listed in
  `vite.config.ts` under `test.setupFiles`.
- A test sees tasks from another test: the setup file clears `localStorage` before each test; do
  not remove it.
- `Not wrapped in act(...)` warnings: await the async UI update with `await screen.findBy...`.
