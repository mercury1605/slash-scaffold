#!/usr/bin/env python3
"""Append one line per hook event to .claude/logs/hooks.jsonl, which /metrics reads.

Registered for PostToolUse (async), SubagentStop, StopFailure and SessionEnd; the blocking hooks
call append() to record a block. The log stays on this machine (the folder ignores itself in git).

Never logged: prompts, commands, tool results or error messages. Only the event, tool and agent
names, the duration, short codes and the path of an edited file inside the project.

Logging never gets in the way: any problem is ignored and the hook exits 0.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import time
from pathlib import Path

LOG = ".claude/logs/hooks.jsonl"
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S+00:00"  # git_metrics.py compares these as text
CODE_RE = re.compile(r"^[a-z_-]{1,40}$")  # a code such as rate_limit, never free text


def project_dir(cwd: str | None = None) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd or ".").resolve()


def append(cwd: str | None = None, **fields: object) -> None:
    with contextlib.suppress(Exception):
        project = project_dir(cwd)
        if not (project / ".claude").is_dir():
            return
        log = project / LOG
        log.parent.mkdir(exist_ok=True)
        ignore = log.parent / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n", encoding="utf-8")
        record = {"time": time.strftime(TIME_FORMAT, time.gmtime()), **fields}
        with log.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps({k: v for k, v in record.items() if v is not None}) + "\n")


def event_fields(payload: dict) -> dict:
    """What we keep of a hook payload."""
    fields = {
        "event": payload.get("hook_event_name"),
        "tool": payload.get("tool_name"),
        "agent": payload.get("agent_type"),
        "duration_ms": payload.get("duration_ms"),
    }
    for key in ("reason", "error"):  # SessionEnd and StopFailure send short codes here
        value = payload.get(key)
        if isinstance(value, str) and CODE_RE.match(value):
            fields[key] = value
    file_path = (payload.get("tool_input") or {}).get("file_path")
    if file_path:
        project = project_dir(payload.get("cwd"))
        with contextlib.suppress(ValueError, OSError):  # outside the project: leave it out
            fields["path"] = (project / file_path).resolve().relative_to(project).as_posix()
    return fields


def main() -> None:
    with contextlib.suppress(Exception):
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        append(payload.get("cwd"), **event_fields(payload))


if __name__ == "__main__":
    main()
