# Intent

An intent is the idea in your own words, written down before any design: what is wrong or missing,
what better looks like, who is affected, what limits apply. It is the first file in the chain

`intent/` → `specs/` → code and tests

and every file in the chain is committed, so git history shows who asked for what and what was
decided.

## Workflow

1. Run `/capture-intent <idea>`. Claude asks a few short questions and writes
   `intent/<YYYY-MM-DD>-<slug>.md` from [`_template.md`](_template.md) with status `draft`.
2. Read it and correct anything Claude misunderstood. Answer or keep the open questions.
3. Set the status to `accepted` and commit it. Then run `/plan-feature` pointing at the intent;
   the spec records which intent it came from.

Status values: `draft` → `accepted` (or `dropped`, with a one-line reason).
