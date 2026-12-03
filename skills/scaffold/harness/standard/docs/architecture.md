# Architecture

**{{PROJECT_NAME}}** is a {{STACK_NAME}} application organised as a **{{ARCH_NAME}}**.
This document explains how the code is organised and why, so that people and Claude make
consistent decisions. Update it when a decision changes.

## Overview

```mermaid
{{ARCH_DIAGRAM}}
```

```
{{ARCH_TREE}}
```

## Rules

{{ARCH_RULES}}

These rules keep each part replaceable and testable on its own: business rules can be unit
tested without a database or HTTP, and the database can change without touching the API.

## Request flow (example: create a task)

1. The HTTP layer receives `POST /api/tasks`, validates the body against the request schema, and
   returns `422` Problem Details if it is invalid.
2. The service applies business rules (for example, trimming the title) and calls the repository.
3. The repository is the only code that runs database queries.
4. The HTTP layer maps the result to the response shape and returns `201`.

Errors raised by services (such as "not found") are mapped to Problem Details in one place, so
every endpoint fails the same way.

## Data

- {{DATABASE}}
- Schema changes: {{SCHEMA_CHANGE}}

## Testing strategy

{{TESTING}}

The fixed check sequence (also run by `/verify` and CI):

{{VERIFY_LIST}}

## Adding a feature

{{ADD_FEATURE}}

## Decision log

Record significant decisions here, newest first. One short entry per decision.

| Date | Decision | Why | Alternatives considered |
| --- | --- | --- | --- |
| {{TODAY}} | {{ARCH_NAME}} architecture | Small project with a few people; clear boundaries without the cost of separate services. | Microservices (too much overhead), no structure (hard to split work). |
| {{TODAY}} | {{STACK_NAME}} | Chosen at project start with slash-scaffold. | |
