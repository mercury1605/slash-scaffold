---
name: plan-feature
description: Plan a feature or change for this project before writing any code. Produces a step-by-step implementation plan that follows {{INSTRUCTIONS_FILE}}, the architecture rules and the existing code patterns.
argument-hint: "<what you want to build or change>"
disable-model-invocation: true
---

# Plan a feature

Request: $ARGUMENTS

Do not edit any source file in this step. The output is a plan for the user to review.

1. Read `{{INSTRUCTIONS_FILE}}` and `docs/architecture.md`.
<!-- if:full -->
   If the request points at a file in `intent/` (or an accepted intent clearly matches it), read it
   too: the plan must answer its open questions and respect its constraints.
<!-- endif -->
<!-- if:slice -->
2. Find the code the request touches. Use the `tasks` feature as the reference for structure,
   validation, errors and tests.
<!-- endif -->
<!-- if:noslice -->
2. Find the code the request touches and the most similar existing feature; use it as the
   reference for structure, validation, errors and tests.
<!-- endif -->
3. If the request is ambiguous, ask up to 3 short questions first (use AskUserQuestion when it is
   available), then continue.
4. Write the plan with these sections:
   - **Goal**: one or two sentences, in the user's words.
   - **Out of scope**: what this change will not do.
   - **Changes**: every file to create or modify, grouped by {{UNITS}}, each with a one-line reason.
     Respect the dependency rules in `{{ARCH_RULES_FILE}}`.
   - **Data**: schema changes and how they are applied (see "{{SCHEMA_HEADING}}" in `{{ARCH_RULES_FILE}}`).
   - **API / UI**: new or changed endpoints or screens, with request and response examples.
   - **Tests**: the tests to add (at least one happy path and one validation failure per endpoint).
   - **Risks and open questions**.
   - **Steps**: a numbered order of work, small enough that each step can be verified.
5. Save the plan as `specs/<YYYY-MM-DD>-<short-slug>.md` using `specs/_template.md`, with status
   `draft`.
<!-- if:full -->
   Set `intent:` in its header to the intent file it came from.
<!-- endif -->
   Tell the user the path and ask them to review it. While implementing, if the code has to depart
   from the plan, update the spec in the same commit.
<!-- if:team -->
6. Check `docs/team.md`: list the owners of every {{UNIT_SINGULAR}} the plan touches, so the
   user knows who to involve.
<!-- endif -->

Finish by asking whether to proceed. Implement only after the user agrees, then run `/verify`.
