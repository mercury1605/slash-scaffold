---
id: PBI-0001
type: PBI
title: Show a task's owner on the web app
state: New
parent:
services: [orders-api, web]
contracts: [contracts/orders-api.openapi.json]
external:
---

# Show a task's owner on the web app

## Description

An example item: replace it with a real one. Users want to see who owns a task.

## Acceptance criteria

- `GET /api/tasks` returns an `owner` field, documented in the contract.
- The web app shows the owner next to each task.

## Tasks

- orders-api: add `owner` to the task model and the contract.
- web: show `owner`; update its tests.
