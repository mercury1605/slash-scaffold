#!/usr/bin/env python3
"""PostToolUse hook: format the one file Claude just edited, so style drift never builds up.

Reads "formatFile" from .claude/hooks/config.json: {"run": "<command with {file}>", "extensions": [".py"]}.
Does nothing when it is not configured, the file type does not match, or the formatter is missing.
It never fails the session: a formatter error is ignored (the Verify checks catch real problems).
"""

import contextlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path


def main() -> None:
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
    if not fmt.get("run") or not target.is_file() or target.suffix not in fmt.get("extensions", []):
        return
    try:
        target.resolve().relative_to(project)
    except ValueError:
        return
    cmd = [part.replace("{file}", str(target)) for part in shlex.split(fmt["run"])]
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(cmd, cwd=project, capture_output=True, timeout=30, check=False)


if __name__ == "__main__":
    main()
