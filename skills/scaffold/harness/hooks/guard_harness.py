#!/usr/bin/env python3
"""PreToolUse hook: keep Claude from editing its own harness (settings, hooks, agents, hook state).

Blocked: .claude/settings*.json, .claude/hooks/**, .claude/agents/**, .claude/state/**, what the
Stop verify gate runs (.claude/skills/verify/SKILL.md, .claude/verify-on-stop.on) and the unlock
file .claude/harness-edit.on itself. A person unlocks edits by creating .claude/harness-edit.on
(git-ignored) and deletes it when done.

It sees only the Edit, Write and MultiEdit tools: a speed bump, not a security boundary, until a
Bash guard covers shell commands too.

This is a safety hook, so it fails closed: input it cannot read blocks the edit.
Exit code 2 blocks the action and sends stderr to Claude, so the message says what to do instead.
"""

from __future__ import annotations

import contextlib
import fnmatch
import json
import os
import sys
from pathlib import Path

GUARDED = [
    ".claude/settings*.json",
    ".claude/hooks/*",
    ".claude/agents/*",
    ".claude/state/*",
    ".claude/skills/verify/skill.md",
    ".claude/verify-on-stop.on",
    ".claude/harness-edit.on",
]
UNLOCK = ".claude/harness-edit.on"


def log_block(hook: str, code: str) -> None:
    with contextlib.suppress(BaseException):  # logging must never change the decision, not even by exiting
        sys.dont_write_bytecode = True  # no __pycache__ in .claude/hooks
        import log_event

        log_event.append(event="Block", hook=hook, reason=code)


def block(message: str, code: str = "unreadable-input") -> None:
    log_block("guard_harness", code)
    sys.stderr.write(message + "\n")
    sys.exit(2)


def relative_to_project(target: Path, project: Path) -> str | None:
    """Path inside the project, also for other spellings of it (UNC, case); None when outside."""
    try:
        return target.relative_to(project).as_posix()
    except ValueError:
        pass
    for parent in target.parents:
        with contextlib.suppress(OSError):
            if parent.exists() and os.path.samefile(parent, project):
                return target.relative_to(parent).as_posix()
    return None


def main() -> None:
    with contextlib.suppress(AttributeError, OSError):
        sys.stdin.reconfigure(encoding="utf-8")  # Windows defaults to a legacy code page
        sys.stderr.reconfigure(encoding="utf-8")
    unreadable = "Blocked: guard_harness could not read the hook input, so the edit is not allowed."
    try:
        payload = json.load(sys.stdin)
        tool_input = payload.get("tool_input") or {}
        if not isinstance(tool_input, dict):
            raise ValueError("tool_input is not an object")
        file_path = tool_input.get("file_path")
    except (ValueError, AttributeError):
        block(unreadable)
    if file_path is None or file_path == "":
        return  # a tool without a file path
    if not isinstance(file_path, str):
        block(unreadable)
    # Windows extended-length prefixes name the same file: \\?\C:\x and \\?\UNC\server\share\x.
    if file_path.startswith("\\\\?\\UNC\\"):
        file_path = "\\\\" + file_path[len("\\\\?\\UNC\\") :]
    elif file_path.startswith("\\\\?\\"):
        file_path = file_path[len("\\\\?\\") :]
    try:
        project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".").resolve()
        target = Path(file_path)
        target = (target if target.is_absolute() else project / target).resolve()
        rel = relative_to_project(target, project)
    except (TypeError, ValueError, OSError):
        block(unreadable)
    if rel is None:
        return  # outside the project: not ours to judge
    rel = rel.lower()  # Windows and macOS ignore case
    if not any(fnmatch.fnmatchcase(rel, pattern) for pattern in GUARDED):
        return
    if rel != UNLOCK and (project / UNLOCK).exists():
        return
    block(
        f"Blocked: {rel} is part of the Claude Code harness (settings, hooks, agents, hook state). "
        f"Tell the user what you want to change and why; they can allow harness edits by creating "
        f"{UNLOCK} and deleting it afterwards.",
        "harness-file",
    )


if __name__ == "__main__":
    main()
