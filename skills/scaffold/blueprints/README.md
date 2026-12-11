# Blueprints

One file per stack. The `/scaffold` orchestrator lists the frontmatter of every `*.md` file here
whose name does not start with `_` (this README is skipped too), then loads only the file for the
stack the user picks.

| Blueprint | Status | Phase |
| --- | --- | --- |
| `nextjs-fullstack.md` + `nextjs-fullstack/` | stable | Phase 2 |
| `fastapi.md` + `fastapi/` | stable | Phase 2 |
| `nestjs-api.md` + `nestjs-api/` | stable | Phase 7 |
| `react-spa.md` + `react-spa/` | experimental | Phase 11 |

The `<id>/` folder next to a blueprint holds its verified reference files (golden slice, config,
Docker, CI). Check them with `scripts/verify-blueprint.sh <id> <architecture> <database>`.

Any other stack runs through the experimental fallback (`../references/fallback.md`).

To add a blueprint, copy [`_template.md`](_template.md) and follow
[the blueprint spec](../../../docs/blueprint-spec.md).
