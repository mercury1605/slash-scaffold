---
id: fastapi
name: FastAPI
version: "1"
status: stable
summary: Python 3.12+ REST API with FastAPI, SQLModel, uv, Ruff, mypy and pytest.
architectures: [modular-monolith, layered]
databases: [sqlite, postgres, none]
package-managers: [uv]
requires:
  - { tool: python3, version: ">=3.12", install: "https://www.python.org/downloads/ (uv can also install Python: uv python install 3.12)" }
  - { tool: uv, version: ">=0.5", install: "curl -LsSf https://astral.sh/uv/install.sh | sh   (Windows: powershell -c \"irm https://astral.sh/uv/install.ps1 | iex\")" }
  - { tool: docker, optional: true, only-for: postgres }
verified-with:
  date: "2026-12-02"
  versions: { python: "3.13", uv: "0.11", fastapi: "0.165", sqlmodel: "latest", ruff: "0.17", mypy: "2.4", pytest: "9.2" }
---

# Blueprint: FastAPI

Reference files live next to this blueprint in `fastapi/`. They are the verified source of truth:
copy them, do not rewrite them from memory. `scripts/verify-blueprint.sh fastapi <arch> <db>` in
the slash-scaffold repository renders and verifies them without an LLM.

```
fastapi/
├── common/             # copied for every architecture
├── modular-monolith/   # copied when architecture = modular-monolith
├── layered/            # copied when architecture = layered
├── ci/                 # copied when quality = standard + GitHub Actions
└── docker/             # copied only when Docker or Postgres was chosen
```

Placeholders to replace in every copied file: `{{PROJECT_NAME}}` (kebab-case name) and
`{{DEFAULT_DATABASE_URL}}` (see section 4). Files named `gitignore` and `dockerignore` are
written as `.gitignore` and `.dockerignore`.

## 1. Metadata & Prerequisites

- **Required:** Python 3.12+ and uv. If uv is missing, show the install command from `requires`
  and stop before the pre-flight; do not fall back to pip silently. (pip is not offered in v1.)
- **Optional:** Docker with Compose v2, only for PostgreSQL.
- **Main libraries:** FastAPI (`fastapi[standard]`), SQLModel, pydantic-settings, psycopg 3
  (Postgres only). Dev: pytest, Ruff, mypy.
- **Docs lookup:** Context7 `/fastapi/fastapi`, `/fastapi/sqlmodel`, `/astral-sh/uv`, or
  https://fastapi.tiangolo.com, https://sqlmodel.tiangolo.com, https://docs.astral.sh/uv.
- Versions are not pinned in commands: `uv add` resolves the latest compatible release and writes
  `uv.lock`, which the user commits.

## 2. Native CLI Initialization

Run in the project folder:

```bash
uv init --bare --name {{PROJECT_NAME}} --python 3.12 --no-workspace
uv add "fastapi[standard]" sqlmodel pydantic-settings
uv add "psycopg[binary]"            # only if database = postgres
uv add --dev pytest ruff mypy
```

- `--bare` writes only `pyproject.toml`, so it never conflicts with an existing `README.md`,
  `LICENSE`, `.gitignore` or `.git/`. If `.gitignore` already exists, append the lines from
  `common/gitignore` that are missing instead of replacing it.
- `--no-workspace` stops uv from attaching the project to a parent workspace.
- Nothing to clean up afterwards.

Then copy the reference files (`common/`, then the architecture folder, then `docker/` if
chosen) and append `common/pyproject.tools.toml` to the end of `pyproject.toml` (do not copy the
`.tools.toml` file itself).

## 3. Architecture Directory Mapping

### Modular monolith

```
app/
├── main.py                 # create_app(): registers error handlers and one router per module
├── core/                   # shared: config.py, cors.py, db.py, errors.py
└── modules/
    ├── health/router.py
    └── tasks/              # one feature, everything it needs
        ├── models.py       # SQLModel table
        ├── schemas.py      # request/response models
        ├── repository.py   # database access
        ├── service.py      # business rules, no HTTP
        └── router.py       # HTTP endpoints
tests/
├── conftest.py
├── test_health.py
└── modules/tasks/          # tests mirror the module
```

Dependency rules: `router → service → repository → models`. A module may import from
`app.core`, but never from another module's `repository` or `models`; if `projects` needs tasks,
it calls `TaskService`. `app.core` never imports from `app.modules`.

Adding a feature `projects`: copy `app/modules/tasks/` to `app/modules/projects/`, rename, register
the router in `app/main.py`, and add `tests/modules/projects/`.

### Layered

```
app/
├── main.py
├── core/                   # config.py, cors.py, db.py, errors.py
├── api/routes/             # health.py, tasks.py (HTTP only)
├── services/               # task_service.py (business rules)
├── repositories/           # task_repository.py (database access)
├── models/                 # task.py (SQLModel tables)
└── schemas/                # task.py (request/response models)
tests/                      # test_health.py, test_tasks_api.py, test_task_service.py
```

Dependency rules: `api → services → repositories → models`; `schemas` is used by `api` and
`services`. Lower layers never import upper ones.

Adding a feature `projects`: add one file to each of `models/`, `schemas/`, `repositories/`,
`services/`, `api/routes/`, register the router in `app/main.py`, add tests.

## 4. Production Overlay & Dependencies

Already included in the reference files:

- **Config:** `app/core/config.py` (pydantic-settings). Reads env vars and an optional `.env`.
  The app boots with no `.env`. `.env.example` documents every variable.
- **CORS:** `app/core/cors.py` allows the origins in `CORS_ORIGINS` (default: the Vite dev server,
  `http://localhost:5173`; empty disables it), without credentials. Set it for a deployed frontend.
- **Database:** `app/core/db.py`. Tables are created on startup (`create_db_and_tables`); suggest
  Alembic in the final report as the next step once real data exists.
  `{{DEFAULT_DATABASE_URL}}` by database choice:

  | Database | Value |
  | --- | --- |
  | sqlite | `sqlite:///./app.db` |
  | none | `sqlite://` (in memory, data lost on restart) |
  | postgres | `postgresql+psycopg://app:app@localhost:5432/app` |

- **Errors:** `app/core/errors.py` returns RFC 9457 Problem Details (`application/problem+json`)
  for 404, other `HTTPException`s and validation errors (422). Services raise `NotFoundError`.
- **OpenAPI:** built into FastAPI at `/docs`, nothing to add for the OpenAPI extra.
- **CI** (quality = standard + GitHub Actions): copy `ci/`, which adds `.github/workflows/ci.yml`
  running the section 7 checks on every push and pull request.
- **Docker** (Postgres or the Docker extra): copy `docker/`. `docker compose up -d --wait db`
  starts PostgreSQL; `docker compose --profile full up --build` runs API and database.

## 5. Golden Vertical Slice

Included in the reference files for both architectures:

- `GET /api/health` → `{"status": "ok", "version": "0.1.0", "database": "ok"}` (runs `SELECT 1`).
- `tasks` CRUD under `/api/tasks`: `POST` (201), `GET` list, `GET /{id}`, `PATCH /{id}`,
  `DELETE /{id}` (204). Titles are trimmed and must be 1 to 200 characters.
- Tests (7): health; API happy path through the full CRUD cycle; empty title returns 422 Problem
  Details; missing task returns 404; three service unit tests with an in-memory fake store.
  Tests use `create_app(init_db=False)` plus an in-memory SQLite session override, so they never
  touch the configured database and never need Docker.

**Skeleton only:** copy `common/` plus only `main.py` and the health router and `test_health.py`
of the chosen architecture; remove the tasks router import and registration from `main.py`.

## 6. AI Harness Injections

The machine-readable source for the harness is `fastapi/harness.json` (commands, verify steps,
allow/deny lists, architecture trees and rules, gotchas); `/scaffold` renders it with
`scripts/render_harness.py`. Keep this section and `harness.json` in sync.

- **Commands**

  | Purpose | Command |
  | --- | --- |
  | install | `uv sync` |
  | dev server | `uv run fastapi dev app/main.py` (http://127.0.0.1:8000, docs at `/docs`) |
  | format | `uv run ruff format .` |
  | lint | `uv run ruff check .` (auto-fix: `--fix`) |
  | typecheck | `uv run mypy app tests` |
  | test | `uv run pytest` |

- **`.claude/settings.json` allow list:**
  `Bash(uv sync)`, `Bash(uv run pytest *)`, `Bash(uv run pytest)`, `Bash(uv run ruff *)`,
  `Bash(uv run mypy *)`, `Bash(uv add *)`, `Bash(uv tree)`, `Bash(docker compose ps)`.
  Do not pre-approve `uv publish`, `docker compose down -v`, or anything reading `.env`.
- **Folder map:** the tree and dependency rules from section 3 for the chosen architecture.
- **Stack gotchas** (copy into `CLAUDE.md`):
  - Never return SQLModel table objects from endpoints; convert with `TaskRead.model_validate(...)`.
  - One session per request via `Depends(get_session)`; never create a module-level `Session`.
  - Use `def` endpoints for sync database code; `async def` with blocking SQLAlchemy calls blocks
    the event loop.
  - New tables are only created if their model module is imported before `create_db_and_tables`
    runs (importing the router does that).
  - Do not silence mypy or Ruff with `# type: ignore` / `# noqa`; fix the types (for example,
    `col(Task.id)` in `order_by`).
  - Tests must use the `client`/`session` fixtures from `tests/conftest.py`, never the real database.

## 7. Verify Commands

Run from the project root, in order:

| Step | Command | Timeout | Pass condition |
| --- | --- | --- | --- |
| install | `uv sync` | 5 min | exit 0 |
| format-check | `uv run ruff format --check .` | 1 min | exit 0 |
| lint | `uv run ruff check .` | 1 min | exit 0 |
| typecheck | `uv run mypy app tests` | 3 min | exit 0 |
| build | n/a | | |
| test | `uv run pytest` | 3 min | exit 0, 7 tests pass (slice) or 1 (skeleton) |
| db-up | `docker compose up -d --wait db` (postgres only) | 3 min | exit 0 |
| smoke | `uv run python -c "from fastapi.testclient import TestClient; from app.main import app; r = TestClient(app).get('/api/health'); assert r.status_code == 200 and r.json()['status'] == 'ok', r.text"` | 1 min | exit 0 |

Common failures and correct fixes:

- `format-check` fails after you edited a file: run `uv run ruff format .` (this is formatting,
  not a rule change).
- `I001` import order: run `uv run ruff check --fix .`.
- mypy `arg-type` on `select(...).order_by(Model.id)`: wrap the column with `col()`.
- `sqlite3.OperationalError: no such table` in tests: the model module is not imported before
  `create_db_and_tables`; import it in the router or service.
- Smoke `connection refused` with Postgres: the database container is not up; run the `db-up`
  step and check `docker compose ps`.
