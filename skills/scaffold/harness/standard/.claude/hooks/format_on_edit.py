#!/usr/bin/env python3
"""PostToolUse hook: format the one file Claude just edited, so style drift never builds up.

Reads "formatFile" from .claude/hooks/config.json: {"run": "<command with {file}>", "extensions": [".py"]},
or a list of those with a "cwd" each (a monorepo): the one whose folder holds the file runs, inside it.
Does nothing when it is not configured, the file type does not match, or the formatter is missing.
It never fails the session: a formatter error is ignored (the Verify checks catch real problems).
"""

import contextlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> None:
    with contextlib.suppress(AttributeError, OSError):
        sys.stdin.reconfigure(encoding="utf-8")  # Windows defaults to a legacy code page
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return
    file_path = (payload.get("tool_input") or {}).get("file_path")
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".").resolve()
    config_file = project / ".claude/hooks/config.json"
    if not file_path or not config_file.exists():
        return
    try:
        fmt = json.loads(config_file.read_text(encoding="utf-8")).get("formatFile") or {}
    except ValueError:
        return
    target = Path(file_path)
    target = target if target.is_absolute() else project / target
    if not target.is_file():
        return
    for entry in fmt if isinstance(fmt, list) else [fmt]:
        folder = project / entry.get("cwd", ".")
        try:
            target.resolve().relative_to(folder.resolve())
        except ValueError:
            continue
        if entry.get("run") and target.suffix in entry.get("extensions", []):
            break
    else:
        return
    cmd = [part.replace("{file}", str(target)) for part in shlex.split(entry["run"])]
    # On Windows, tools such as npx are npx.cmd and subprocess only finds them by full path.
    cmd[0] = shutil.which(cmd[0]) or cmd[0]
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(cmd, cwd=folder, capture_output=True, timeout=30, check=False)


if __name__ == "__main__":
    main()
