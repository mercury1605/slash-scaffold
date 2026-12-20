#!/usr/bin/env python3
"""PreToolUse hook (Bash): block deploy, release and database-migration commands.

Claude may write and test migrations, but a person runs anything that changes a shared or
production system. Exit code 2 blocks the command and sends stderr to Claude.

Extend the list in .claude/hooks/config.json under "blockedCommands" (regular expressions matched
against the whole command). Opt out for one command by running it yourself in your own terminal.
"""

import contextlib
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_PATTERNS = [
    r"\bgh\s+(release|workflow\s+run)\b",
    r"\bnpm\s+publish\b",
    r"\b(uv|poetry)\s+publish\b",
    r"\btwine\s+upload\b",
    r"\b(vercel|netlify|flyctl|fly|heroku|firebase|wrangler|serverless|sls|railway)\s+(.*\s)?(deploy|release|publish|up)\b",
    r"\bvercel\s+--prod\b",
    r"\bkubectl\s+(apply|delete|rollout|set|patch|replace)\b",
    r"\bhelm\s+(install|upgrade|uninstall|rollback)\b",
    r"\bterraform\s+(apply|destroy|import)\b",
    r"\bdocker\s+push\b",
    r"\balembic\s+(upgrade|downgrade|stamp)\b",
    r"\bprisma\s+(migrate\s+(deploy|reset|dev)|db\s+push)\b",
    r"\bdrizzle-kit\s+(migrate|push)\b",
    r"\b(knex|sequelize|typeorm)\b.*\bmigrate\b",
    r"\bdjango-admin\s+migrate\b|\bmanage\.py\s+migrate\b",
    r"\brails\s+db:(migrate|rollback|reset)\b",
    r"\bflyway\s+migrate\b",
]


def log_block(hook: str, code: str) -> None:
    with contextlib.suppress(BaseException):  # logging must never change the decision, not even by exiting
        sys.dont_write_bytecode = True  # no __pycache__ in .claude/hooks
        import log_event

        log_event.append(event="Block", hook=hook, reason=code)


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return  # not our input; never break the session
    command = (payload.get("tool_input") or {}).get("command")
    if not isinstance(command, str):
        return
    # A monorepo runs tools as `npm --prefix apps/web publish`; match without the folder flag.
    command = re.sub(r"\s+--(prefix|directory)(=|\s+)\S+", "", command)
    patterns = list(DEFAULT_PATTERNS)
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".")
    config_file = project / ".claude/hooks/config.json"
    if config_file.exists():
        try:
            extra = json.loads(config_file.read_text(encoding="utf-8")).get("blockedCommands", [])
            patterns += [p for p in extra if isinstance(p, str)]
        except ValueError:
            pass
    for pattern in patterns:
        try:
            matched = re.search(pattern, command)
        except re.error:
            continue
        if matched:
            log_block("block_deploy", "deploy-command")
            sys.stderr.write(
                f"Blocked: `{matched.group(0)}` deploys, publishes or migrates a shared system. "
                "Prepare the change (code, migration file, tests) and tell the user the exact "
                "command to run themselves after review.\n"
            )
            sys.exit(2)


if __name__ == "__main__":
    main()
