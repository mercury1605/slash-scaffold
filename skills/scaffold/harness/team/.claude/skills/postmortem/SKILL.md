---
name: postmortem
description: Write a blameless post-mortem for a bug, failed deploy or incident and save it to lessons/. Use after something went wrong and was fixed or rolled back.
argument-hint: "<what happened>"
disable-model-invocation: true
---

# Post-mortem

What happened: $ARGUMENTS

Do not change any source file in this step. The only file you write is the lesson.

1. Read `lessons/README.md` and the existing files in `lessons/` so you do not repeat a lesson
   that already exists (link to it instead).
2. Gather facts, do not guess: `git log` and `git diff` around the change, the failing test or
   error output, the related PR or spec. If a fact is unknown, write "unknown" and say how to find it.
3. Write `lessons/YYYY-MM-DD-<short-topic>.md` (today's date) with exactly these sections:
   - **Summary**: two sentences, what broke and who or what was affected.
   - **Timeline**: bullet list of times or commits, from the change that caused it to the fix.
   - **Root cause**: the underlying reason, not the symptom. Blameless: no names of people.
   - **What worked / what did not**: detection, diagnosis and the fix or rollback.
   - **Follow-ups**: concrete actions, each with a suggested owner from `docs/team.md`.
     Prefer actions that stop a repeat automatically: a regression test, a hook, a line in
     `{{INSTRUCTIONS_FILE}}` or `REVIEW.md`.
4. Never include secrets, tokens, customer data or the contents of `.env` files.
5. Show the user the file path and the follow-ups, and ask which follow-ups to turn into
   issues or specs. Do not apply the follow-ups yourself without being asked.
