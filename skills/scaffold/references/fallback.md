# Fallback for stacks without a blueprint

Used when the user picks a stack that has no file in `blueprints/`, or a blueprint whose
`status` is `experimental`. The goal is the same shape of result (native init, architecture
overlay, golden slice, harness, Verify) with honest labelling.

## Rules

1. **Say it up front.** In the message after Wave 1: "There is no tested blueprint for <stack>
   yet, so this scaffold is experimental. I'll follow the same process and still verify it, but
   expect rough edges."
2. **Look up, don't guess.** Before choosing commands, check the official docs for the current
   non-interactive init command and versions. Use Context7 MCP if it is available, otherwise web
   search or fetch the framework's official documentation. Note the source in the pre-flight.
3. **Build an in-memory blueprint** with the same seven sections as
   the [blueprint template](../blueprints/_template.md): metadata, native init, architecture
   mapping, production overlay, golden slice, harness injections, verify commands. Show the
   native init command and the verify commands in the pre-flight table.
4. **Only modular monolith and layered** are supported, as for stable stacks.
5. **Verify is still mandatory.** The fallback is held to the same pass criteria.
6. **Lock file:** set `blueprint.id` to a slug of the stack, `blueprint.status` to
   `"experimental"`, and `blueprint.source` to `"fallback"`.
7. **Invite a contribution.** In the final report, mention that a verified run like this one is a
   good starting point for a blueprint pull request, and link to `CONTRIBUTING.md` in the
   slash-scaffold repository.
