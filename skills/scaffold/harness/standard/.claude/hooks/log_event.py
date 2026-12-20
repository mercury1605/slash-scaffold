#!/usr/bin/env python3
"""Append one line per hook event to .claude/logs/hooks.jsonl, which /metrics reads.

Registered for PostToolUse (async), SubagentStop, StopFailure and SessionEnd; the blocking hooks
call append() to record a block. The log stays on this machine (the folder ignores itself in git).

Never logged: prompts, commands, tool results or error messages. Only the event, tool and agent
names, the duration, short codes and the path of a file inside the project that a tool read or edited.
To turn logging off, create .claude/hook-log.off. Above 5 MB the log moves to hooks.jsonl.1,
replacing the one before.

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
OFF = ".claude/hook-log.off"  # covers every caller, and an upgrade leaves it alone
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S+00:00"  # git_metrics.py compares these as text
MAX_BYTES = 5_000_000
LOCK_WAIT = 2.0  # seconds; a blocking hook calls us before it decides, so never wait near its timeout
CODE_RE = re.compile(r"^[a-z_-]{1,40}$")  # a code such as rate_limit, never free text


def project_dir(cwd: str | None = None) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd or ".").resolve()


@contextlib.contextmanager
def locked(path: Path):
    """One writer at a time: hooks run in parallel, and Windows appends are not atomic.

    Raises OSError after LOCK_WAIT seconds, so a stuck writer costs a log line, not a hook decision.
    """
    with path.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            def take() -> None:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)

        else:
            import fcntl

            def take() -> None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

        deadline = time.monotonic() + LOCK_WAIT
        while True:
            try:
                take()
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.01)
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def append(cwd: str | None = None, **fields: object) -> None:
    with contextlib.suppress(Exception):
        project = project_dir(cwd)
        if not (project / ".claude").is_dir() or (project / OFF).exists():
            return
        log = project / LOG
        log.parent.mkdir(exist_ok=True)
        ignore = log.parent / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n", encoding="utf-8")
        record = {"time": time.strftime(TIME_FORMAT, time.gmtime()), **fields}
        line = json.dumps({k: v for k, v in record.items() if v is not None}) + "\n"
        with locked(log.with_name("hooks.lock")):
            with contextlib.suppress(OSError):  # no log yet, or open elsewhere: rotate next time
                if log.stat().st_size > MAX_BYTES:
                    os.replace(log, log.with_name(log.name + ".1"))
            with log.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line)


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
