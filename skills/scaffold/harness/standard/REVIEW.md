# Review instructions

Used by `/code-review`, by a reviewer Claude on a pull request, and as a checklist for human
reviewers. Findings inform the human who approves; they never approve or block a change alone.

## Passes

Run three passes and tag each finding with its pass:

- **Bugs:** logic errors, broken edge cases, missing error handling, subtle regressions.
- **Security:** injection, missing input validation, secrets or personal data in code or logs,
  new endpoints that skip the project's error format.
- **Compliance:** the change matches its spec in `specs/` (and `intent/` when present), follows the
  architecture rules in `{{ARCH_RULES_FILE}}` ({{ARCH_NAME}}), and every behavior change has a test.

## What Important means here

Reserve **Important** for findings that would break behavior, leak data, break a dependency rule or
leave a behavior change untested. Style, naming and taste are nits.

## Cap the nits

Report at most five nits per review and summarize the rest as a count.

## Do not report

Anything the checks in `{{INSTRUCTIONS_FILE}}` already enforce (formatting, lint, types), lockfiles, and
generated files.

## When a mistake repeats

If a review flags the same mistake a second time, add a one-line correction to `{{INSTRUCTIONS_FILE}}` in the
same pull request.
