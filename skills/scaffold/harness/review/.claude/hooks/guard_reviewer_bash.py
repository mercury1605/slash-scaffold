#!/usr/bin/env python3
"""PreToolUse hook (Bash): while the `reviewer` subagent runs, allow only read-only git commands.

Registered in .claude/settings.json for every Bash call (settings hooks also run in `-p` sessions and
inside subagents, unlike subagent frontmatter hooks). It acts only when the hook input's `agent_type`
is `reviewer`; every other Bash call, including the main session's, is left alone.

Allowed for the reviewer: `git diff`, `git log`, `git show`, `git status`, `git blame`, `git ls-files`,
`git rev-parse` and `git merge-base`, with plain arguments. Blocked: everything else, any shell
operator (`;`, `&&`, `|`, `>`, `<`, `$`, backticks, newlines), git global options such as `-c`, and
`--output`, which writes a file.

This is a safety hook, so it fails closed for the reviewer: input it cannot read blocks the command when
it mentions `reviewer`. Other unreadable input (empty or not UTF-8 included) is left alone, so a bad
payload cannot lock the main session out of Bash.
Exit code 2 blocks the command and sends stderr to Claude.
"""

from __future__ import annotations

import contextlib
import json
import shlex
import sys
from typing import NoReturn

REVIEWER = "reviewer"
READ_ONLY = {"diff", "log", "show", "status", "blame", "ls-files", "rev-parse", "merge-base"}
SHELL_OPERATORS = set(";&|<>`$\n\r")


def reason(command: object) -> str:
    """Why the reviewer may not run the command, or "" when it may."""
    if not isinstance(command, str) or not command.strip():
        return "no command found in the hook input"
    if SHELL_OPERATORS & set(command):
        return "shell operators (; & | < > $ ` or a newline) are not allowed; run one git command at a time"
    try:
        words = shlex.split(command)
    except ValueError:
        return "the command could not be parsed"
    if len(words) < 2 or words[0] != "git" or words[1] not in READ_ONLY:
        return "only read-only git commands are allowed: git " + ", git ".join(sorted(READ_ONLY))
    if any(word.startswith("--output") for word in words):
        return "--output writes a file"
    return ""


def log_block(hook: str, code: str) -> None:
    with contextlib.suppress(BaseException):  # logging must never change the decision, not even by exiting
        sys.dont_write_bytecode = True  # no __pycache__ in .claude/hooks
        import log_event

        log_event.append(event="Block", hook=hook, reason=code)


def block(message: str) -> NoReturn:
    log_block("guard_reviewer_bash", "reviewer-command")
    sys.stderr.write(message + "\n")
    sys.exit(2)


def main() -> None:
    with contextlib.suppress(AttributeError, OSError):
        sys.stderr.reconfigure(encoding="utf-8")
    # Lenient decoding: the `reviewer` check below must also work on input that is not valid UTF-8.
    raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("the hook input is not an object")
    except ValueError:
        if REVIEWER not in raw:
            return
        block("Blocked: guard_reviewer_bash could not read the hook input, so the command is not allowed.")
    if payload.get("agent_type") != REVIEWER:
        return  # not the reviewer: this guard does not apply
    tool_input = payload.get("tool_input")
    why = reason(tool_input.get("command") if isinstance(tool_input, dict) else None)
    if why:
        block(f"Blocked for the reviewer: {why}. The reviewer only reads; report the finding.")


if __name__ == "__main__":
    main()
