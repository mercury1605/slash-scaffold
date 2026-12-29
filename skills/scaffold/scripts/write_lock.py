#!/usr/bin/env python3
"""Write scaffold.lock.json in the documented format (references/lockfile.md).

    python3 write_lock.py --out <project> < run.json

run.json (stdin) holds what /scaffold learned during the run; every key is optional except `choices`:

  {"mode": "greenfield|retrofit", "project": "my-app",
   "blueprint": {"id": "fastapi", "version": "1", "status": "stable", "source": "blueprint"},
   "choices": {"stack": "...", "architecture": "...", "team": "...", "database": "...",
               "packageManager": "...", "quality": "...", "depth": "...", "harness": "...", "extras": [], "skills": "...",
               "layout": "single|monorepo", "hooks": ["stop-verify", "guard-harness"], "roles": "none|review",
               "tools": ["jira", "github"]},  (tools: existing projects only)
   "apps": {"api": "fastapi", "web": "react-spa"},  (monorepo only)
   "toolchain": {"python": "3.13.1"}, "commands": {"dev": "..."},
   "verify": {"status": "passed|failed|skipped",
              "results": [{"step": "lint", "command": "...", "exitCode": 0, "attempts": 1}],
              "baseline": null},
   "files": {"created": [...], "proposed": [...]}}

The script adds lockVersion, generator, claudeCode.minVersion, generatedAt and files.hashes, fills missing optional keys with null/empty,
validates the shape, and never overwrites an existing lock file (it writes
scaffold.lock.json.scaffold-proposed instead). Standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

CHOICE_KEYS = ["stack", "architecture", "team", "database", "packageManager", "quality", "depth", "harness", "extras", "skills", "layout", "hooks", "roles", "tools"]
VERIFY_STATUS = {"passed", "failed", "skipped"}
# Oldest Claude Code the generated hooks and settings are documented for (docs/claude-code-paths.md).
MIN_CLAUDE_CODE = "2.1.295"
PLUGIN_JSON = Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"


def plugin_version() -> str:
    try:
        return json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "unknown"


def file_hashes(root: Path, rels: list[str]) -> dict[str, str]:
    """SHA-256 of each created file with LF endings, so a CRLF checkout on Windows gives the same value."""
    root, hashes = root.resolve(), {}
    for rel in rels:
        with contextlib.suppress(OSError):  # an unreadable file has no hash; the lock is still written
            if (root / rel).is_file() and (root / rel).resolve().is_relative_to(root):
                hashes[rel] = hashlib.sha256((root / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return hashes


def build(run: dict, now: str, root: Path) -> dict:
    problems: list[str] = []
    choices = run.get("choices")
    if not isinstance(choices, dict):
        raise SystemExit("run.json needs a 'choices' object")
    verify = run.get("verify") or {}
    status = verify.get("status", "skipped")
    if status not in VERIFY_STATUS:
        problems.append(f"verify.status must be one of {sorted(VERIFY_STATUS)}, got {status!r}")
    results = verify.get("results", [])
    for i, r in enumerate(results):
        for key in ("step", "command", "exitCode", "attempts"):
            if key not in r:
                problems.append(f"verify.results[{i}] is missing {key!r}")
    if status == "passed" and any(r.get("exitCode") != 0 for r in results):
        problems.append("verify.status is 'passed' but a result has a non-zero exitCode")
    files = run.get("files") or {}
    for key in ("created", "proposed"):
        if not isinstance(files.get(key, []), list) or not all(isinstance(rel, str) for rel in files.get(key, [])):
            problems.append(f"files.{key} must be a list of paths")
    if choices.get("roles") not in (None, "none", "review"):
        problems.append(f"choices.roles must be none or review, got {choices['roles']!r}")
    if choices.get("roles") == "review" and choices.get("harness") == "minimal":
        problems.append("choices.roles review needs harness standard or full, not minimal")
    mode = run.get("mode", "greenfield")
    if mode not in ("greenfield", "retrofit"):
        problems.append(f"mode must be greenfield or retrofit, got {mode!r}")
    if problems:
        raise SystemExit("invalid run.json:\n  - " + "\n  - ".join(problems))
    return {
        "lockVersion": 1,
        "generator": {"name": "slash-scaffold", "version": plugin_version()},
        "claudeCode": {"minVersion": MIN_CLAUDE_CODE},
        "generatedAt": now,
        "mode": mode,
        "project": {"name": run.get("project")},
        "blueprint": run.get("blueprint") or {"id": None, "version": None, "status": "experimental", "source": "fallback"},
        **({"apps": run["apps"]} if run.get("apps") else {}),
        "choices": {key: choices.get(key) for key in CHOICE_KEYS} | {k: v for k, v in choices.items() if k not in CHOICE_KEYS},
        "toolchain": run.get("toolchain") or {},
        "commands": run.get("commands") or {},
        "verify": {
            "status": status,
            "ranAt": verify.get("ranAt", now),
            "results": results,
            "baseline": verify.get("baseline"),
        },
        "files": {"created": files.get("created", []), "proposed": files.get("proposed", []),
                  "hashes": file_hashes(root, files.get("created", []))},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--now", default=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    args = parser.parse_args(argv)
    try:
        run = json.load(sys.stdin)
    except ValueError as exc:
        raise SystemExit(f"stdin is not valid JSON: {exc}") from exc
    lock = build(run, args.now, args.out)
    target = args.out / "scaffold.lock.json"
    if target.exists():
        target = target.with_name(target.name + ".scaffold-proposed")
    target.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    print(target.relative_to(args.out) if target.is_relative_to(args.out) else target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
