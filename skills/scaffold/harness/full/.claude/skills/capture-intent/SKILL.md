---
name: capture-intent
description: Turn an idea into a short intent file (intent/<date>-<slug>.md) before any design or code. Use when the user describes something they want to build or fix and no intent or spec exists yet.
argument-hint: "<the idea, in your own words>"
disable-model-invocation: true
---

# Capture an intent

Idea: $ARGUMENTS

Do not edit any source file in this step. The output is one markdown file for the user to review.

1. Read `{{INSTRUCTIONS_FILE}}` and skim `intent/` and `specs/` for related work, so you do not duplicate it.
2. Ask up to 4 short questions, one round (use AskUserQuestion when it is available), only about
   what the idea does not already answer: who is affected, what better looks like, what must not
   change, and what is out of scope.
3. Write `intent/<YYYY-MM-DD>-<short-slug>.md` using `intent/_template.md`, in the user's own
   words, with status `draft`. Keep it to one page. Put anything still unknown under Open questions
   rather than guessing.
4. Tell the user the path and ask them to correct anything you misunderstood. When they accept it
   (status `accepted`), the next step is `/plan-feature` with that intent.
