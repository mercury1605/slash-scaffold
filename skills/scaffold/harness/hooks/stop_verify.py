#!/usr/bin/env python3
"""Stop hook (opt-in): run the /verify checks before Claude ends a turn that changed files.

On only while .claude/verify-on-stop.on exists; delete that file to turn it off.
The commands are the ones /verify runs: the `Bash(...)` entries under `allowed-tools` in
.claude/skills/verify/SKILL.md, in order, stopping at the first failure.

- Skipped when no file changed since the last run (a hash of `git status`, the staged and unstaged
  diffs and the contents of untracked files, kept in .claude/state/verify.stamp), or, before the
  first run, since the last commit. Outside a git repository it runs at every new turn.
- When Claude is already continuing because of this hook (`stop_hook_active`) and the same check
  fails again (output compared with numbers such as timings masked), or there is no git to tell
  whether anything changed, it lets Claude stop instead of looping.
- A run longer than VERIFY_ON_STOP_TIMEOUT seconds (default 280, under the 300 s hook timeout,
  git included) is skipped and its whole process tree stopped, as is a check whose tool is missing.
- A failure blocks the stop (exit code 2) and sends the last 40 lines of output to Claude.

This is a quality hook, so it fails open: anything unexpected lets Claude stop.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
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


def tree_hash(project: Path, deadline: float) -> str | None:
    """Hash of the working tree's changes, without our own state folder; None without git."""
    git = shutil.which("git")
    if not git:
        return None
    digest = hashlib.sha256()
    untracked = b""
    for args in (
        ["status", "--porcelain"],
        ["diff", "--binary"],
        ["diff", "--cached", "--binary"],
        ["ls-files", "--others", "--exclude-standard", "-z"],
    ):
        try:
            done = subprocess.run(
                [git, *args, "--", ".", ":(exclude).claude/state"],
                cwd=project,
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=max(deadline - time.monotonic(), 0.1),
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if done.returncode != 0:
            return None
        digest.update(done.stdout)
        untracked = done.stdout  # after the loop: the ls-files output
    # git status lists an untracked file by name only, so a later edit to it needs its bytes.
    for name in untracked.split(b"\0"):
        if name:
            with contextlib.suppress(OSError):
                digest.update(hashlib.sha256((project / os.fsdecode(name)).read_bytes()).digest())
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


def kill_tree(proc: subprocess.Popen) -> None:
    """Stop a check and everything it started (npm, uv run and npx start grandchildren)."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=10,
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        proc.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        proc.communicate(timeout=5)


def run_checks(project: Path, commands: list[str], deadline: float) -> tuple[str, str] | None:
    """(command, output) of the first failing check, None when all pass; raises TimeoutError."""
    for command in commands:
        cmd = shlex.split(command)
        # On Windows, tools such as npm are npm.cmd and subprocess only finds them by full path.
        cmd[0] = shutil.which(cmd[0]) or cmd[0]
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        # Own process group, so a timeout can stop the whole tree.
        group = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        proc = subprocess.Popen(
            cmd,
            cwd=project,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            **group,
        )
        try:
            stdout, stderr = proc.communicate(timeout=remaining)
        except subprocess.TimeoutExpired as exc:
            kill_tree(proc)
            raise TimeoutError from exc
        if proc.returncode != 0:
            return command, (stdout + stderr).decode("utf-8", errors="replace")
    return None


def log_verify(result: str) -> None:
    with contextlib.suppress(BaseException):  # a foreign log_event.py must not decide for us
        sys.dont_write_bytecode = True  # no __pycache__ in .claude/hooks
        import log_event

        log_event.append(event="Verify", hook="stop_verify", result=result)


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
    try:
        deadline = time.monotonic() + float(os.environ.get("VERIFY_ON_STOP_TIMEOUT") or 280)
    except ValueError:
        return  # a bad setting: skip rather than block
    tree = tree_hash(project, deadline)
    if tree is None and active:
        return  # without git we cannot tell whether Claude changed anything: one block per turn
    stamp = read_stamp(project)
    if tree is not None and stamp.get("tree", CLEAN_TREE) == tree:
        return  # nothing changed since the last run (or, before the first run, since the last commit)
    try:
        failed = run_checks(project, commands, deadline)
    except (TimeoutError, OSError):
        return  # too slow or a tool is missing: skip rather than block
    log_verify("pass" if failed is None else "fail")
    if failed is None:
        write_stamp(project, tree, None)
        return
    command, output = failed
    tail = "\n".join(output.rstrip().splitlines()[-TAIL_LINES:])
    # Timings, counts and log file names change on every run; the failure is the same.
    failure = hashlib.sha256(f"{command}\n{re.sub(r'[0-9]+', '0', tail)}".encode()).hexdigest()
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
