---
name: verify
description: Run this project's full check sequence ({{VERIFY_NAMES}}) and report the result. Use before saying any change is done.
allowed-tools:
{{VERIFY_ALLOWED_TOOLS}}
---

# Verify

Run these commands from the project root, in order, and stop at the first failure:

{{VERIFY_LIST}}

Then report in this shape:

- **Result:** "All checks pass" or "Failed at <step>".
- For a failure: the last 20 relevant lines of output and the most likely cause.

Rules:

- Do not change any file while running `/verify`. If the user then asks you to fix a failure,
  fix the code, not the check: never delete or skip tests, add `skip`/`only`, add lint-disable or
  type-ignore comments, or loosen compiler, linter or test settings.
- Formatting failures may be fixed by running the formatter, then re-running `/verify`.
