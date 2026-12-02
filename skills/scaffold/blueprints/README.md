# Blueprints

One file per stack. The `/scaffold` orchestrator lists the frontmatter of every `*.md` file here
whose name does not start with `_` (this README is skipped too), then loads only the file for the
stack the user picks.

| Blueprint | Status | Phase |
| --- | --- | --- |
| `nextjs-fullstack.md` | planned | Phase 2 |
| `fastapi.md` | planned | Phase 2 |

Until these exist, every stack runs through the experimental fallback
(`../references/fallback.md`).

To add a blueprint, copy [`_template.md`](_template.md) and follow
[the blueprint spec](../../../docs/blueprint-spec.md).
