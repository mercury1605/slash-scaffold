# Contracts

- `<service>.openapi.json` (or `.yaml`): the HTTP API a service serves, OpenAPI 3. FastAPI serves it at
  `/openapi.json`; NestJS with `@nestjs/swagger` can write it out.
- `events/<event>.json`: messages one service publishes for others, as JSON Schema.

`python3 scripts/setup.py check` parses every `.json` contract (and `.yaml` ones when PyYAML is installed).
