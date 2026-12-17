#!/usr/bin/env python3
"""PreToolUse hook: keep Claude from editing its own harness (settings, hooks, agents, hook state).

Blocked: .claude/settings*.json, .claude/hooks/**, .claude/agents/**, .claude/state/** and the
unlock file .claude/harness-edit.on itself. A person unlocks edits by creating
.claude/harness-edit.on and deletes it when done.

This is a safety hook, so it fails closed: input it cannot read blocks the edit.
Exit code 2 blocks the action and sends stderr to Claude, so the message says what to do instead.
"""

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
    ".claude/harness-edit.on",
]
UNLOCK = ".claude/harness-edit.on"


def block(message: str) -> None:
    sys.stderr.write(message + "\n")
    sys.exit(2)


def main() -> None:
    with contextlib.suppress(AttributeError, OSError):
        sys.stdin.reconfigure(encoding="utf-8")  # Windows defaults to a legacy code page
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        payload = json.load(sys.stdin)
        tool_input = payload.get("tool_input") or {}
    except (ValueError, AttributeError):
        block("Blocked: guard_harness could not read the hook input, so the edit is not allowed.")
    file_path = tool_input.get("file_path")
    if not isinstance(file_path, str) or not file_path:
        return
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".").resolve()
    target = Path(file_path)
    target = (target if target.is_absolute() else project / target).resolve()
    try:
        rel = target.relative_to(project).as_posix().lower()  # Windows and macOS ignore case
    except ValueError:
        return  # outside the project: not ours to judge
    if not any(fnmatch.fnmatchcase(rel, pattern) for pattern in GUARDED):
        return
    if rel != UNLOCK and (project / UNLOCK).exists():
        return
    block(
        f"Blocked: {rel} is part of the Claude Code harness (settings, hooks, agents, hook state). "
        f"Tell the user what you want to change and why; they can allow harness edits by creating "
        f"{UNLOCK} and deleting it afterwards."
    )


if __name__ == "__main__":
    main()
