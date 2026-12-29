# `scaffold.lock.json`

Written at the project root at the end of every run, including failed ones. It records what was
generated and how it was checked, so that a later run can resume, reproduce or (in a future
version) upgrade the scaffold (`/scaffold upgrade`). It contains no secrets and should be committed.

## Example

```json
{
  "lockVersion": 1,
  "generator": { "name": "slash-scaffold", "version": "0.2.0" },
  "claudeCode": { "minVersion": "2.1.295" },
  "generatedAt": "2026-12-02T20:45:00Z",
  "mode": "greenfield",
  "project": { "name": "todo-api" },
  "blueprint": { "id": "fastapi", "version": "1", "status": "stable", "source": "blueprint" },
  "choices": {
    "stack": "fastapi",
    "architecture": "modular-monolith",
    "team": "team",
    "database": "sqlite",
    "packageManager": "uv",
    "quality": "standard-ci",
    "depth": "slice",
    "harness": "standard",
    "extras": ["openapi", "team-kit"],
    "skills": "default",
    "layout": "single",
    "hooks": [],
    "roles": "none"
  },
  "toolchain": { "python": "3.12.7", "uv": "0.5.4", "git": "2.47.0", "docker": null },
  "commands": {
    "install": "uv sync",
    "dev": "uv run fastapi dev src/app/main.py",
    "lint": "uv run ruff check .",
    "typecheck": "uv run mypy src",
    "build": null,
    "test": "uv run pytest -q"
  },
  "verify": {
    "status": "passed",
    "ranAt": "2026-12-02T20:52:10Z",
    "results": [
      { "step": "install", "command": "uv sync", "exitCode": 0, "attempts": 1 },
      { "step": "lint", "command": "uv run ruff check .", "exitCode": 0, "attempts": 2 },
      { "step": "typecheck", "command": "uv run mypy src", "exitCode": 0, "attempts": 1 },
      { "step": "test", "command": "uv run pytest -q", "exitCode": 0, "attempts": 1 }
    ],
    "baseline": null
  },
  "files": {
    "created": ["CLAUDE.md", "src/app/main.py", "src/app/modules/tasks/router.py"],
    "proposed": [],
    "hashes": { "CLAUDE.md": "9f2c…" }
  }
}
```

## Fields

| Field | Type | Notes |
| --- | --- | --- |
| `lockVersion` | integer | Format version of this file. Currently `1`. |
| `generator.version` | string | `version` from the plugin's `plugin.json`. |
| `claudeCode.minVersion` | string | Oldest Claude Code the generated hooks and settings are documented for (see `docs/claude-code-paths.md` in the plugin repository). |
| `generatedAt` | string | ISO 8601 UTC time the run finished. |
| `mode` | `"greenfield"` \| `"retrofit"` | From Step 0. |
| `project.name` | string | kebab-case. |
| `blueprint.id` | string | Blueprint `id`, or a slug of the stack in fallback mode. |
| `blueprint.version` | string | Blueprint frontmatter `version`. |
| `blueprint.status` | `"stable"` \| `"experimental"` | |
| `blueprint.source` | `"blueprint"` \| `"fallback"` | |
| `choices.*` | strings / array | Same keys and values as the argument keys in `interview.md` (`arch` is stored as `architecture`, `pm` as `packageManager`). |
| `choices.hub` | string | Context hub only (experimental): the relative path given as `hub=`, for example `"../hub"`. |
| `choices.roles` | `"none"` \| `"review"` | Agent roles. Missing in older locks, which means `none`. `/scaffold upgrade` keeps it. |
| `choices.tools` | string[] | Existing projects only: `jira`, `github`. Missing in older locks, which means none. `/scaffold upgrade` keeps it. |
| `apps` | object | Monorepo only (`choices.layout` = `monorepo`): blueprint id per folder, `{"api": "fastapi", "web": "react-spa"}`. |
| `toolchain` | object | Versions found in Step 0; `null` for tools not installed. |
| `commands` | object | The exact commands written to `CLAUDE.md`; `null` when a step does not apply. |
| `verify.status` | `"passed"` \| `"failed"` \| `"skipped"` | `skipped` only if the user cancelled after generation. |
| `verify.results[]` | array | One entry per verify step, in run order, with the final exit code and number of attempts. |
| `verify.baseline` | array \| null | Retrofit only: the results of the existing checks before any change. |
| `files.created` | string[] | Paths created by this run, relative to the project root. List files, not every file under generated dependency folders. |
| `files.proposed` | string[] | Retrofit only: `*.scaffold-proposed` paths. |
| `files.hashes` | object | SHA-256 per created file when the lock was written, computed with LF line endings. A different hash later means the file changed since then: edited, or replaced by an accepted proposal. Missing in older locks. |

`/scaffold upgrade` updates the file in place: `generator.version`, `claudeCode`, `choices.harness` and the file lists
are refreshed, and an optional `upgrades` array gets one entry per upgrade
(`{"from": "0.1.1", "to": "0.3.0", "at": "<ISO time>", "level": "standard", "created": [...], "proposed": [...]}`).
`lockVersion` stays `1` because the change is additive.

Never store secrets, tokens, absolute home paths or the user's email in this file.
