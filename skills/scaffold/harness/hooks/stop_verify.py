#!/usr/bin/env python3
"""Stop hook (opt-in): run the /verify checks before Claude ends a turn that changed files.

On only while .claude/verify-on-stop.on exists; delete that file to turn it off.
The commands are the ones /verify runs: the `Bash(...)` entries under `allowed-tools` in
.claude/skills/verify/SKILL.md, in order, stopping at the first failure.

- Skipped when no file changed since the last run (a hash of `git status --porcelain` and
  `git diff`, kept in .claude/state/verify.stamp), or, before the first run, since the last commit.
  Outside a git repository it runs at every stop.
- When Claude is already continuing because of this hook (`stop_hook_active`) and the same check
  fails with the same output, it lets Claude stop instead of looping.
- A run longer than VERIFY_ON_STOP_TIMEOUT seconds (default 280, under the 300 s hook timeout) is
  skipped, as is a check whose tool is missing.
- A failure blocks the stop (exit code 2) and sends the last 40 lines of output to Claude.

This is a quality hook, so it fails open: anything unexpected lets Claude stop.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

FLAG = ".claude/verify-on-stop.on"
SKILL = ".claude/skills/verify/SKILL.md"
STAMP = ".claude/state/verify.stamp"
TAIL_LINES = 40
CLEAN_TREE = hashlib.sha256().hexdigest()  # no output from either git command


def verify_commands(project: Path) -> list[str]:
    """`Bash(<cmd>)` entries of the /verify skill's allowed-tools, so both run the same checks."""
    try:
        text = (project / SKILL).read_text(encoding="utf-8")
    except OSError:
        return []
    commands = []
    for line in text.split("---")[1].splitlines() if text.startswith("---") else []:
        item = line.strip()
        if item.startswith("- "):
            item = item[2:].strip()
            with contextlib.suppress(ValueError):
                item = json.loads(item) if item.startswith('"') else item
            if item.startswith("Bash(") and item.endswith(")"):
                commands.append(item[len("Bash(") : -1])
    return commands


def tree_hash(project: Path) -> str | None:
    """Hash of the working tree's changes, without our own state folder; None without git."""
    git = shutil.which("git")
    if not git:
        return None
    digest = hashlib.sha256()
    for args in (["status", "--porcelain"], ["diff"]):
        try:
            done = subprocess.run(
                [git, *args, "--", ".", ":(exclude).claude/state"],
                cwd=project,
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=30,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if done.returncode != 0:
            return None
        digest.update(done.stdout)
    return digest.hexdigest()


def read_stamp(project: Path) -> dict:
    try:
        stamp = json.loads((project / STAMP).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return stamp if isinstance(stamp, dict) else {}


def write_stamp(project: Path, tree: str | None, failure: str | None) -> None:
    folder = project / STAMP
    with contextlib.suppress(OSError):
        folder.parent.mkdir(parents=True, exist_ok=True)
        ignore = folder.parent / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n", encoding="utf-8")
        folder.write_text(json.dumps({"tree": tree, "failure": failure}) + "\n", encoding="utf-8")


def run_checks(project: Path, commands: list[str], deadline: float) -> tuple[str, str] | None:
    """(command, output) of the first failing check, None when all pass; raises TimeoutError."""
    for command in commands:
        cmd = shlex.split(command)
        # On Windows, tools such as npm are npm.cmd and subprocess only finds them by full path.
        cmd[0] = shutil.which(cmd[0]) or cmd[0]
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        try:
            done = subprocess.run(
                cmd,
                cwd=project,
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=remaining,
            )
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError from exc
        if done.returncode != 0:
            output = (done.stdout + done.stderr).decode("utf-8", errors="replace")
            return command, output
    return None


def main() -> None:
    with contextlib.suppress(AttributeError, OSError):
        sys.stdin.reconfigure(encoding="utf-8")  # Windows defaults to a legacy code page
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        payload = json.load(sys.stdin)
        project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".").resolve()
        active = payload.get("stop_hook_active") is True
    except (ValueError, AttributeError):
        return  # not our input; never break the session
    if not (project / FLAG).exists():
        return
    commands = verify_commands(project)
    if not commands:
        return
    tree = tree_hash(project)
    stamp = read_stamp(project)
    if tree is not None and stamp.get("tree", CLEAN_TREE) == tree:
        return  # nothing changed since the last run (or, before the first run, since the last commit)
    try:
        timeout = float(os.environ.get("VERIFY_ON_STOP_TIMEOUT") or 280)
        failed = run_checks(project, commands, time.monotonic() + timeout)
    except (TimeoutError, ValueError, OSError):
        return  # too slow, a tool is missing, or a bad setting: skip rather than block
    if failed is None:
        write_stamp(project, tree, None)
        return
    command, output = failed
    tail = "\n".join(output.rstrip().splitlines()[-TAIL_LINES:])
    failure = hashlib.sha256(f"{command}\n{tail}".encode()).hexdigest()
    if active and stamp.get("failure") == failure:
        return  # the same failure again: let Claude stop and report it
    write_stamp(project, tree, failure)
    sys.stderr.write(
        f"Verify failed at `{command}` (last {TAIL_LINES} lines below). Fix the code, not the check, "
        f"then finish. The user can turn this off by deleting {FLAG}.\n{tail}\n"
    )
    sys.exit(2)


if __name__ == "__main__":
    main()
