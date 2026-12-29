# Lessons

One short file per incident or hard-won lesson, written with `/postmortem`. Claude reads this
folder when it investigates a bug or an incident, so each file should help the next person (or the
next session) avoid the same mistake.

- Name: `YYYY-MM-DD-short-topic.md`, for example `{{TODAY}}-example-topic.md`.
- Blameless: describe what happened and what the system allowed, not who made the mistake.
- Every lesson ends with a follow-up that changes something: a test, a hook, a rule in
  `{{INSTRUCTIONS_FILE}}`, or `REVIEW.md`. A lesson nobody can act on is just a story.
- Treat the files as notes for the team: never paste secrets, tokens or personal data into them.

Use `/postmortem <what happened>` to draft one. Review and commit it like any other change.
