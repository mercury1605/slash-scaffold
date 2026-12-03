#!/usr/bin/env python3
"""Render the AI-native harness (CLAUDE.md, docs, .claude/, specs/, team kit) for a scaffolded project.

Deterministic, standard library only, Python 3.9+. Used by the /scaffold skill when python3 is
available, and by scripts/verify-blueprint.sh in CI.

    python3 render_harness.py --blueprint-dir <skills/scaffold/blueprints/<id>> \
        --arch modular-monolith --db sqlite --level standard [--team] --name my-app --out <project>

Inputs:
  <blueprint-dir>/harness.json   stack facts (commands, verify steps, architecture, gotchas)
  ../harness/<part>/**           templates; parts: minimal, standard, full, team

Templates use {{PLACEHOLDER}} values and block conditionals on their own lines:
  <!-- if:standard --> ... <!-- endif -->   (tags: standard, full, team; blocks may nest)

Retrofit safety: a file that already exists is never overwritten; the rendered version is written
next to it as <file>.scaffold-proposed. The script prints one JSON object listing created and
proposed paths, for scaffold.lock.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent.parent / "harness"
LEVELS = ("minimal", "standard", "full")
IF_RE = re.compile(r"^\s*<!-- if:(\w+) -->\s*$")
ENDIF_RE = re.compile(r"^\s*<!-- endif -->\s*$")
PLACEHOLDER_RE = re.compile(r"\{\{([A-Z_]+)\}\}")


def bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def numbered_commands(steps: list[dict[str, str]]) -> str:
    return "\n".join(f"{i}. **{s['name']}**: `{s['run']}`" for i, s in enumerate(steps, 1))


def commands_table(commands: list[dict[str, str]], verify: list[dict[str, str]]) -> str:
    rows = ["| Task | Command |", "| --- | --- |"]
    rows += [f"| {c['purpose']} | `{c['run']}` |" for c in commands]
    rows += [f"| Check: {s['name']} | `{s['run']}` |" for s in verify]
    return "\n".join(rows)


def ownership_table(arch: dict, units_title: str) -> str:
    rows = [f"| {units_title} | Paths | Owner | Backup |", "| --- | --- | --- | --- |"]
    for unit in arch["unitList"]:
        paths = ", ".join(f"`{path}`" for path in unit["paths"])
        rows.append(f"| {unit['name']} | {paths} | _(name)_ | _(name)_ |")
    return "\n".join(rows)


def build_values(data: dict, arch_id: str, db: str, name: str, today: str) -> dict[str, str]:
    arch = data["architectures"][arch_id]
    dev = next((c["run"] for c in data["commands"] if c["name"] == "dev"), "")
    units = arch["units"]  # "modules" or "layers"
    unit = units[:-1]
    verify_tools = [f"Bash({s['run']})" for s in data["verify"]]
    return {
        "PROJECT_NAME": name,
        "STACK_NAME": data["stackName"],
        "ARCH_NAME": arch["name"],
        "DATABASE": data["database"][db],
        "DEV_COMMAND": dev,
        "DEV_URL": data["devUrl"],
        "HEALTH_URL": data["devUrl"] + data["healthPath"],
        "EXTRA_URLS": "\n".join(f"- {label}: {url}" for label, url in data.get("extraUrls", {}).items()),
        "COMMANDS_TABLE": commands_table(data["commands"], data["verify"]),
        "VERIFY_LIST": numbered_commands(data["verify"]),
        "VERIFY_NAMES": ", ".join(s["name"] for s in data["verify"]),
        "VERIFY_ALLOWED_TOOLS": "\n".join(f'  - "{t}"' for t in verify_tools),
        "ARCH_TREE": arch["tree"],
        "ARCH_RULES": bullets(arch["rules"]),
        "ADD_FEATURE": arch["addFeature"],
        "ARCH_DIAGRAM": arch["diagram"],
        "GOTCHAS": bullets(data["gotchas"]),
        "SCHEMA_CHANGE": data["schemaChange"],
        "TESTING": data["testing"],
        "UNITS": units,
        "UNIT_SINGULAR": unit,
        "UNIT_SINGULAR_TITLE": unit.capitalize(),
        "UNIT_PATH_EXAMPLE": "/" + arch["unitList"][0]["paths"][0],
        "OWNERSHIP_TABLE": ownership_table(arch, unit.capitalize()),
        "TODAY": today,
    }


def apply_conditionals(text: str, tags: set[str], source: Path) -> str:
    out: list[str] = []
    stack: list[bool] = []
    for line in text.splitlines(keepends=True):
        if m := IF_RE.match(line):
            stack.append(m.group(1) in tags)
            continue
        if ENDIF_RE.match(line):
            if not stack:
                raise SystemExit(f"{source}: <!-- endif --> without <!-- if -->")
            stack.pop()
            continue
        if all(stack):
            out.append(line)
    if stack:
        raise SystemExit(f"{source}: unclosed <!-- if --> block")
    return "".join(out)


def render(text: str, values: dict[str, str], tags: set[str], source: Path) -> str:
    text = apply_conditionals(text, tags, source)

    def sub(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in values:
            raise SystemExit(f"{source}: unknown placeholder {{{{{key}}}}}")
        return values[key]

    text = PLACEHOLDER_RE.sub(sub, text)
    # Drop blank lines left by empty values (e.g. EXTRA_URLS) and collapse runs of blank lines.
    return re.sub(r"\n{3,}", "\n\n", text).rstrip("\n") + "\n"


def settings_json(data: dict) -> str:
    verify_tools = [f"Bash({s['run']})" for s in data["verify"]]
    allow = list(dict.fromkeys(verify_tools + data["allow"]))
    deny = list(dict.fromkeys(data["deny"] + [f"Read(./{p})" for p in data["secretFiles"]]))
    settings = {
        "$schema": "https://json.schemastore.org/claude-code-settings.json",
        "permissions": {"allow": allow, "deny": deny},
    }
    return json.dumps(settings, indent=2) + "\n"


def write(out: Path, rel: str, content: str, result: dict[str, list[str]]) -> None:
    target = out / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        proposed = target.with_name(target.name + ".scaffold-proposed")
        proposed.write_text(content, encoding="utf-8")
        result["proposed"].append(str(proposed.relative_to(out)))
    else:
        target.write_text(content, encoding="utf-8")
        result["created"].append(rel)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--blueprint-dir", required=True, type=Path)
    parser.add_argument("--arch", required=True)
    parser.add_argument("--db", default="sqlite")
    parser.add_argument("--level", choices=LEVELS, default="standard")
    parser.add_argument("--team", action="store_true", help="add the team kit (docs/team.md, GitHub templates)")
    parser.add_argument("--name", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--today", default=dt.date.today().isoformat())
    args = parser.parse_args(argv)

    data = json.loads((args.blueprint_dir / "harness.json").read_text(encoding="utf-8"))
    if args.arch not in data["architectures"]:
        parser.error(f"architecture {args.arch!r} not in {sorted(data['architectures'])}")
    if args.db not in data["database"]:
        parser.error(f"database {args.db!r} not in {sorted(data['database'])}")

    level_index = LEVELS.index(args.level)
    tags = {lvl for lvl in LEVELS[1 : level_index + 1]} | ({"team"} if args.team else set())
    parts = list(LEVELS[: level_index + 1]) + (["team"] if args.team else [])
    values = build_values(data, args.arch, args.db, args.name, args.today)

    result: dict[str, list[str]] = {"created": [], "proposed": []}
    for part in parts:
        root = HARNESS_DIR / part
        for src in sorted(p for p in root.rglob("*") if p.is_file()):
            rel = src.relative_to(root).as_posix()
            write(args.out, rel, render(src.read_text(encoding="utf-8"), values, tags, src), result)
    if level_index >= 1:
        write(args.out, ".claude/settings.json", settings_json(data), result)

    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
