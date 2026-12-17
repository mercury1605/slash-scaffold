---
title: <short title>
status: draft
<!-- if:full -->
intent: <intent/<date>-<slug>.md, or "none">
<!-- endif -->
owner: <name>
date: <YYYY-MM-DD>
---

# <short title>

## Goal

<One or two sentences: what changes for the user, and why.>

## Out of scope

- <What this spec deliberately does not do.>

## Design

### Changes

| {{UNIT_SINGULAR_TITLE}} | File | Change |
| --- | --- | --- |
| <name> | <path> | <create / modify: one line> |

### Data

<Schema changes and how they are applied, or "None".>

### API / UI

<Endpoints with example request and response, or screens. Errors use Problem Details.>

## Tests

- [ ] <Happy path>
- [ ] <Validation failure>
- [ ] <Edge case>

## Risks and open questions

- <...>

## Steps

1. <Small, verifiable step>
2. <...>
<!-- if:review -->

## Review log

<One line per `reviewer` round, appended by the main session: round, date, verdict, findings. At most
2 rounds; after that, the user decides.>
<!-- endif -->
