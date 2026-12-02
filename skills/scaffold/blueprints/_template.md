---
id: my-stack
name: My Stack
version: "1"
status: experimental
summary: One line that helps a student choose this stack.
architectures: [modular-monolith, layered]
databases: [sqlite, postgres, none]
package-managers: [npm]
requires:
  - { tool: node, version: ">=20" }
verified-with:
  date: null
  versions: {}
---

# Blueprint: My Stack

<!-- Copy this file to <id>.md and fill every section. See docs/blueprint-spec.md. -->

## 1. Metadata & Prerequisites

- **Required CLIs:** `<tool> >= <version>` (install hint: <url or command>)
- **Pinned versions:** <framework> <major>, <key library> <major>
- **Docs lookup:** Context7 IDs `<org/lib>`, or official URLs

## 2. Native CLI Initialization

```bash
<exact non-interactive command>
```

- Package manager variants: ...
- Non-empty greenfield folder handling: ...
- Cleanup after init: ...

## 3. Architecture Directory Mapping

### Modular monolith

```
src/
├── shared/          # cross-cutting: config, errors, db
└── modules/
    └── tasks/       # one feature, owns its routes, service, repository, schemas, tests
```

Dependency rules: ...
Adding a feature: ...

### Layered

```
src/
├── routes/
├── services/
├── repositories/
└── models/
```

Dependency rules: ...
Adding a feature: ...

## 4. Production Overlay & Dependencies

- Packages: ...
- Environment variables (`.env.example`): ...
- Error response shape: ...
- Database setup per option: ...
- Docker (only if chosen): ...

## 5. Golden Vertical Slice

- Health endpoint: ...
- `tasks` CRUD: ...
- Tests: ...
- Skeleton-only subset: ...

## 6. AI Harness Injections

- Commands: install `...`, dev `...`, lint `...`, format `...`, typecheck `...`, build `...`, test `...`
- `.claude/settings.json` allow list: ...
- Folder map for CLAUDE.md: ...
- Stack gotchas:
  - ...

## 7. Verify Commands

| Step | Command | Timeout | Pass condition |
| --- | --- | --- | --- |
| install | `...` | 5 min | exit 0 |
| format-check | `...` | 1 min | exit 0 |
| lint | `...` | 2 min | exit 0 |
| typecheck | `...` | 2 min | exit 0 |
| build | `...` | 5 min | exit 0 |
| test | `...` | 5 min | exit 0 |
| smoke | start app, `GET <health path>`, stop | 1 min | HTTP 200 |

Common failures and correct fixes:

- ...
