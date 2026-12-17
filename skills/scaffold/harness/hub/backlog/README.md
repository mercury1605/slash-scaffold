# Backlog

One markdown file per item, `PBI-<4 digits>-<slug>.md`, with this front matter:

| Field | Values |
| --- | --- |
| `id` | `PBI-0001` |
| `type` | `Epic`, `Feature`, `PBI`, `Task`, `Bug` |
| `title` | one line |
| `state` | `New`, `Approved`, `Committed`, `Done` |
| `parent` | id of the parent item, or empty |
| `services` | repositories it touches, as named in `workspace.json` |
| `contracts` | contract files it changes |
| `external` | optional link to the same item in another tracker (for example Azure DevOps) |

Body: description, acceptance criteria, then tasks per service. See
[PBI-0001-example.md](PBI-0001-example.md).
