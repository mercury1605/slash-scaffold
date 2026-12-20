#!/usr/bin/env python3
"""PreToolUse hook: block edits to files that should only change through their own tool.

Blocked: secret env files (.env, .env.local; .env.example is allowed), lockfiles (change them
with the package manager) and anything listed in .claude/hooks/config.json under "protected".
Also blocks edits to test files while `.claude/guard-tests.on` exists (opt-in, for fix tasks).

Exit code 2 blocks the action and sends stderr to Claude, so the message says what to do instead.
"""

import contextlib
import fnmatch
import json
import os
import sys
from pathlib import Path

LOCKFILES = {
    "uv.lock",
    "poetry.lock",
    "Pipfile.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lock",
    "bun.lockb",
    "Cargo.lock",
    "Gemfile.lock",
    "composer.lock",
    "go.sum",
}
TEST_GLOBS = [
    "tests/*",
    "test/*",
    "__tests__/*",
    "*/tests/*",
    "*/__tests__/*",
    "test_*.py",
    "*_test.py",
    "*.test.ts",
    "*.test.tsx",
    "*.test.js",
    "*.spec.ts",
    "*.spec.tsx",
    "*.spec.js",
]


def log_block(hook: str, code: str) -> None:
    with contextlib.suppress(BaseException):  # logging must never change the decision, not even by exiting
        sys.dont_write_bytecode = True  # no __pycache__ in .claude/hooks
        import log_event

        log_event.append(event="Block", hook=hook, reason=code)


def block(message: str, code: str) -> None:
    log_block("protect_paths", code)
    sys.stderr.write(message + "\n")
    sys.exit(2)


def main() -> None:
    with contextlib.suppress(AttributeError, OSError):
        sys.stdin.reconfigure(encoding="utf-8")  # Windows defaults to a legacy code page
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return  # not our input; never break the session
    file_path = (payload.get("tool_input") or {}).get("file_path")
    if not file_path:
        return
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".").resolve()
    target = Path(file_path)
    target = (target if target.is_absolute() else project / target).resolve()
    try:
        rel = target.relative_to(project).as_posix()
    except ValueError:
        return  # outside the project: not ours to judge
    rel_lower = rel.lower()  # Windows and macOS file systems ignore case
    name = target.name.lower()

    if (name == ".env" or name.startswith(".env.")) and not name.endswith(
        (".example", ".sample", ".template")
    ):
        block(
            f"Blocked: {rel} holds secrets. Edit .env.example for new settings and ask the user to "
            "change their real .env themselves.",
            "secrets-file",
        )
    if name in {lock.lower() for lock in LOCKFILES}:
        block(
            f"Blocked: {rel} is a lockfile. Change dependencies with the package manager "
            "(for example `uv add`, `npm install`) and let it rewrite the lockfile.",
            "lockfile",
        )

    config_file = project / ".claude/hooks/config.json"
    if config_file.exists():
        try:
            protected = json.loads(config_file.read_text(encoding="utf-8")).get("protected", [])
        except ValueError:
            protected = []
        for pattern in protected:
            if fnmatch.fnmatchcase(rel_lower, pattern.lower()):
                block(
                    f"Blocked: {rel} matches the protected path {pattern!r} in .claude/hooks/config.json. "
                    "Ask the user to approve the change or edit that list.",
                    "protected-path",
                )

    if (project / ".claude/guard-tests.on").exists() and any(
        fnmatch.fnmatchcase(rel_lower, g) or fnmatch.fnmatchcase(name, g) for g in TEST_GLOBS
    ):
        block(
            f"Blocked: {rel} is a test file and the test guard is on (.claude/guard-tests.on exists). "
            "Fix the code, not the test. If the test itself is wrong, ask the user to delete "
            ".claude/guard-tests.on first.",
            "test-guard",
        )


if __name__ == "__main__":
    main()
