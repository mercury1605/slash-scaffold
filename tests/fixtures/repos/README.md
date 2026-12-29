# Fixture repositories

Small projects used by `tests/test_fixtures.py`. Each test copies a fixture to a temporary folder, runs the
inspect and render scripts there twice, and compares files. Nothing is installed: the Node fixtures have no
dependencies (`node-ts` needs Node 22.18 or later, which runs TypeScript directly), and `python` needs
`pytest` and `ruff` only when its own checks run.

| Folder | Covers |
| --- | --- |
| `node-ts` | TypeScript project without any agent files |
| `python` | Python project without any agent files |
| `existing-config` | the project's own `CLAUDE.md`, `AGENTS.md` and `.claude/settings.json` |
| `agents-only` | `AGENTS.md` without a `CLAUDE.md`: no `CLAUDE.md` may be added, because it would hide `AGENTS.md` |
| `local-settings` | a personal `.claude/settings.local.json`, which must never be touched; code in `server/`, not `src/` |

`settings.local.json` is often in a global gitignore: add a new one with `git add -f`.
