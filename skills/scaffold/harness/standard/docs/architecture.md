# Architecture

**{{PROJECT_NAME}}** is a {{STACK_NAME}} application. Architecture: **{{ARCH_NAME}}**.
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

These rules were inferred from the existing code when the harness was added. Correct them here if
they do not match how the team actually works.

These rules keep each part replaceable and testable on its own: business rules can be unit
tested without a database or HTTP, and the database can change without touching the API.

## Data

- {{DATABASE}}
- Schema changes: {{SCHEMA_CHANGE}}

## Testing strategy

{{TESTING}}

The fixed check sequence (also run by `/check` and CI):

{{VERIFY_LIST}}

## Adding a feature

{{ADD_FEATURE}}

## Decision log

Record significant decisions here, newest first. One short entry per decision.

| Date | Decision | Why | Alternatives considered |
| --- | --- | --- | --- |
| {{TODAY}} | Added a Claude Code harness with slash-scaffold | Shared rules and checks for people and Claude. | |
