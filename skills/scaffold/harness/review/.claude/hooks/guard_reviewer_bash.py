#!/usr/bin/env python3
"""PreToolUse hook (Bash) for the `reviewer` subagent: allow only read-only git commands.

Registered in the frontmatter of .claude/agents/reviewer.md, so it runs only while the reviewer is
active. Allowed: `git diff`, `git log`, `git show`, `git status`, `git blame`, `git ls-files`,
`git rev-parse` and `git merge-base`, with plain arguments. Blocked: everything else, any shell
operator (`;`, `&&`, `|`, `>`, `<`, `$`, backticks, newlines), git global options such as `-c`,
and `--output`, which writes a file. When the input cannot be read, the command is blocked.

Exit code 2 blocks the command and sends stderr to the reviewer.
"""

import json
import shlex
import sys

READ_ONLY = {"diff", "log", "show", "status", "blame", "ls-files", "rev-parse", "merge-base"}
SHELL_OPERATORS = set(";&|<>`$\n\r")


def reason(command: object) -> str:
    """Why the command is blocked, or "" when it is allowed."""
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


def main() -> None:
    try:
        command = (json.load(sys.stdin).get("tool_input") or {}).get("command")
    except (ValueError, AttributeError):
        command = None
    why = reason(command)
    if why:
        sys.stderr.write(f"Blocked for the reviewer: {why}. The reviewer only reads; report the finding.\n")
        sys.exit(2)


if __name__ == "__main__":
    main()
