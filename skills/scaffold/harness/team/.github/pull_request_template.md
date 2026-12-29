## What does this change?

<!-- One or two sentences. Link the spec or issue: "Closes #12", "Spec: specs/2026-01-15-due-dates.md" -->

## How was it tested?

- [ ] All checks in `{{INSTRUCTIONS_FILE}}` → "Definition of done" pass locally (or `/verify`)
- [ ] New or changed behaviour has tests (happy path and validation failure)

## Checklist

<!-- if:claudemd -->
- [ ] Follows the architecture rules in `{{ARCH_RULES_FILE}}` and matches the spec (if the code departed from it, the spec is updated)
<!-- endif -->
<!-- if:rules -->
- [ ] Follows the structure of the existing code and matches the spec (if the code departed from it, the spec is updated)
<!-- endif -->
- [ ] Ran the `verifier` subagent for anything bigger than a small fix
- [ ] Checked against `REVIEW.md` (bugs, security, compliance); at most a few nits left
- [ ] Owners of the {{UNITS}} I touched are requested as reviewers (`docs/team.md`)
- [ ] No secrets, `.env` files or debug leftovers
- [ ] Docs updated if behaviour or setup changed
- [ ] No deploy or migration was run by Claude; migrations are reviewed and run by a person
