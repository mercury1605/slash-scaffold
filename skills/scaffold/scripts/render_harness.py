#!/usr/bin/env python3
"""Render the AI-native harness (CLAUDE.md, docs, .claude/, specs/, team kit) for a scaffolded project.

Deterministic, standard library only, Python 3.9+. Used by the /scaffold skill when python3 is
available, and by scripts/verify-blueprint.sh in CI.

    python3 render_harness.py --blueprint-dir <skills/scaffold/blueprints/<id>> \
        --arch modular-monolith --db sqlite --level standard [--team] --name my-app --out <project>

    # retrofit or fallback: stack facts from a harness.json written by inspect_project.py or by Claude
    python3 render_harness.py --harness-file <harness.json> --arch existing --db existing --no-slice ...

Inputs:
  <blueprint-dir>/harness.json   stack facts (commands, verify steps, architecture, gotchas)
  ../harness/<part>/**           templates; parts: minimal, standard, full, team

Templates use {{PLACEHOLDER}} values and block conditionals on their own lines:
  <!-- if:standard --> ... <!-- endif -->   (tags: standard, full, team, slice, noslice; may nest)
The `slice` tag is active unless --no-slice is given (then `noslice` is) (retrofit without the example slice), because
some text points at the generated `tasks` golden slice.

Default skills: unless --no-default-skills (or --skills none) is given, .claude/settings.json (written at
every level) also enables code-review, commit-commands, context7, skill-creator, ui-ux-pro-max and
impeccable (or only those named in --skills, a comma list) as project-scope plugins (`enabledPlugins` plus `extraKnownMarketplaces`). Nothing is written to the
user's global settings.

Retrofit safety: a file that already exists is never overwritten; the rendered version is written
next to it as <file>.scaffold-proposed. For .claude/settings.json the proposal is the existing file
with the new permission rules merged in. The script prints one JSON object listing created and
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


def numbered_commands(steps: list[dict[str, str]], with_healthy: bool = False) -> str:
    """One numbered line per check; with_healthy appends what a passing run looks like, when known."""
    lines = []
    for i, s in enumerate(steps, 1):
        healthy = f" (healthy output: {s['healthy']})" if with_healthy and s.get("healthy") else ""
        lines.append(f"{i}. **{s['name']}**: `{s['run']}`{healthy}")
    return "\n".join(lines)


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


REQUIRED_KEYS = {
    "stackName": str, "devUrl": str, "healthPath": str, "commands": list, "verify": list, "allow": list,
    "deny": list, "secretFiles": list, "database": dict, "schemaChange": str, "testing": str, "gotchas": list,
    "architectures": dict,
}
# Optional keys: "formatFile" {"run": "<cmd with {file}>", "extensions": [..]}, "protectedPaths" [globs].
REQUIRED_ARCH_KEYS = {
    "name": str, "tree": str, "rules": list, "addFeature": str, "units": str, "unitList": list, "diagram": str,
}


def validate(data: dict, source: Path) -> None:
    """Fail with a readable message when a (possibly hand- or Claude-written) harness.json is incomplete."""
    problems = [f"missing or not a {t.__name__}: {k}" for k, t in REQUIRED_KEYS.items() if not isinstance(data.get(k), t)]
    fmt = data.get("formatFile")
    if fmt is not None and not (isinstance(fmt, dict) and "{file}" in str(fmt.get("run", ""))
                                and isinstance(fmt.get("extensions"), list)):
        problems.append("formatFile needs 'run' (containing {file}) and an 'extensions' list")
    if not isinstance(data.get("protectedPaths", []), list):
        problems.append("protectedPaths must be a list of globs")
    for i, step in enumerate(data.get("verify") or []):
        if not (isinstance(step, dict) and step.get("name") and step.get("run")):
            problems.append(f"verify[{i}] needs 'name' and 'run'")
    for i, step in enumerate(data.get("verify") or []):
        if "healthy" in step and not isinstance(step["healthy"], str):
            problems.append(f"verify[{i}].healthy must be a string")
    for i, cmd in enumerate(data.get("commands") or []):
        if not (isinstance(cmd, dict) and cmd.get("name") and cmd.get("run") and cmd.get("purpose")):
            problems.append(f"commands[{i}] needs 'name', 'run' and 'purpose'")
    for arch_id, arch in (data.get("architectures") or {}).items():
        problems += [f"architectures.{arch_id}: missing or not a {t.__name__}: {k}"
                     for k, t in REQUIRED_ARCH_KEYS.items() if not isinstance(arch.get(k), t)]
        if not arch.get("units", "").endswith("s"):
            problems.append(f"architectures.{arch_id}.units must be a plural noun such as 'modules' or 'layers'")
        for j, unit in enumerate(arch.get("unitList") or []):
            if not (isinstance(unit, dict) and unit.get("name") and isinstance(unit.get("paths"), list)):
                problems.append(f"architectures.{arch_id}.unitList[{j}] needs 'name' and a 'paths' list")
    if problems:
        raise SystemExit(f"{source}: invalid harness data:\n  - " + "\n  - ".join(problems))


def build_values(data: dict, arch_id: str, db: str, name: str, today: str) -> dict[str, str]:
    arch = data["architectures"][arch_id]
    dev = next((c["run"] for c in data["commands"] if c["name"] == "dev"), "")
    if dev:
        dev_line = f"- Dev server: `{dev}`" + (f" → {data['devUrl']}" if data["devUrl"] else "")
        if data["devUrl"] and data["healthPath"]:
            dev_line += f" (health check: {data['devUrl']}{data['healthPath']})"
    else:
        dev_line = ""
    verify_list = numbered_commands(data["verify"]) or (
        "_No checks are configured yet. Add lint and test commands to the project, then list them here,"
        " in `.claude/skills/verify/SKILL.md` and in `.claude/settings.json`._"
    )
    units = arch["units"]  # "modules" or "layers"
    unit = units[:-1]
    verify_tools = [f"Bash({s['run']})" for s in data["verify"]]
    return {
        "PROJECT_NAME": name,
        "STACK_NAME": data["stackName"],
        "ARCH_NAME": arch["name"],
        "DATABASE": data["database"][db],
        "DEV_LINE": dev_line,
        "DEV_URL": data["devUrl"],
        "HEALTH_URL": data["devUrl"] + data["healthPath"],
        "EXTRA_URLS": "\n".join(f"- {label}: {url}" for label, url in data.get("extraUrls", {}).items()),
        "COMMANDS_TABLE": commands_table(data["commands"], data["verify"]),
        "VERIFY_LIST": verify_list,
        "VERIFY_LIST_HEALTHY": numbered_commands(data["verify"], with_healthy=True) or verify_list,
        "VERIFY_NAMES": ", ".join(s["name"] for s in data["verify"]) or "none configured yet",
        "VERIFY_ALLOWED_TOOLS": "\n".join(f'  - "{t}"' for t in verify_tools) or "  []",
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
        "CODEOWNERS_LINES": "\n".join(
            f"/{path.lstrip('/')} @github-username" for unit in arch["unitList"] for path in unit["paths"]
        ),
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


HOOKS = [
    ("PreToolUse", "Edit|Write|MultiEdit", ".claude/hooks/protect_paths.py"),
    ("PostToolUse", "Edit|Write|MultiEdit", ".claude/hooks/format_on_edit.py"),
]


TEAM_HOOKS = [("PreToolUse", "Bash", ".claude/hooks/block_deploy.py")]


def hook_command(script: str) -> str:
    """Run a hook script with whichever Python launcher works.

    Claude Code runs hook commands through a POSIX shell on every OS (Git Bash on Windows), where
    `python3` is often missing or a Microsoft Store stub. Try python3, python, then py, using the
    first one that really runs. When none does, the hook is skipped with a warning (exit 1 is not
    a block) instead of breaking the session.
    """
    return (
        'PY=$(for p in python3 python py; do "$p" -c "" >/dev/null 2>&1 && echo "$p" && break; done); '
        f'if [ -n "$PY" ]; then "$PY" "$CLAUDE_PROJECT_DIR/{script}"; '
        'else echo "slash-scaffold hook skipped: Python 3 not found" >&2; exit 1; fi'
    )


# Default project-scope plugins. Declared in .claude/settings.json (never in the user's global
# settings); Claude Code asks each collaborator to install them when they trust the folder.
# The official marketplace is built in, so only third-party ones need extraKnownMarketplaces.
DEFAULT_PLUGINS = [
    "code-review@claude-plugins-official",
    "commit-commands@claude-plugins-official",
    "context7@claude-plugins-official",
    "skill-creator@claude-plugins-official",
    "ui-ux-pro-max@ui-ux-pro-max-skill",
    "impeccable@impeccable",
]
DEFAULT_MARKETPLACES = {
    "ui-ux-pro-max-skill": "nextlevelbuilder/ui-ux-pro-max-skill",
    "impeccable": "pbakaus/impeccable",
}


def parse_skills(value: str) -> list[str]:
    """`default` -> all default plugins, `none` -> [], else a comma list of plugin names (e.g. context7)."""
    value = value.strip().lower()
    if value in ("", "default", "all"):
        return list(DEFAULT_PLUGINS)
    if value == "none":
        return []
    chosen = []
    for name in (n.strip() for n in value.split(",") if n.strip()):
        match = [p for p in DEFAULT_PLUGINS if p.split("@")[0] == name or p == name]
        if not match:
            known = ", ".join(p.split("@")[0] for p in DEFAULT_PLUGINS)
            raise SystemExit(f"unknown skill {name!r}; choose from: {known}, or use default / none")
        if match[0] not in chosen:
            chosen.append(match[0])
    return chosen


EXTRA_AGENTS = ("codex", "antigravity")


def parse_agents(value: str) -> list[str]:
    """The agents to support besides Claude Code, which is always included (`claude` is accepted)."""
    names = {n.strip() for n in value.lower().split(",") if n.strip()} - {"claude"}
    unknown = sorted(names - set(EXTRA_AGENTS))
    if unknown:
        raise SystemExit(f"unknown agent {unknown[0]!r}; choose from: claude, {', '.join(EXTRA_AGENTS)}")
    return [name for name in EXTRA_AGENTS if name in names]


def agent_skill(text: str) -> str:
    """A harness skill for other agents: only `name` and `description` frontmatter, no Claude variables."""
    _, head, body = text.split("---\n", 2)
    kept = "".join(line for line in head.splitlines(keepends=True) if line.startswith(("name:", "description:")))
    text = f"---\n{kept}---\n{body}".replace("$ARGUMENTS", "the user's request")
    return SLASH_SKILL_RE.sub(r"the `\1` skill", text)


# `/name` is a slash command only in Claude Code.
SLASH_SKILL_RE = re.compile(r"`/(plan-feature|verify|capture-intent|metrics|postmortem)`")


# The verifier is a Claude subagent; other agents get it as a skill, without its context isolation.
FRESH_SESSION = ("\nIf you cannot verify with a clean context, ask the person to run this skill in a new session "
                 "before trusting the result.\n")


def disconnected_rules(out: Path) -> list[str]:
    """What the user must merge before the agents can see the shared rules (their files are never edited)."""
    notes = []
    # Every AGENTS.md we render names slash-scaffold, so a rerun over our own file stays quiet.
    if "slash-scaffold" not in (out / "AGENTS.md").read_text(encoding="utf-8"):
        notes.append("AGENTS.md already exists, so no agent sees the new rules until you merge "
                     "AGENTS.md.scaffold-proposed into it.")
    if "@AGENTS.md" not in (out / "CLAUDE.md").read_text(encoding="utf-8"):
        notes.append("Your CLAUDE.md does not import the shared rules: add a `@AGENTS.md` line to it "
                     "(see CLAUDE.md.scaffold-proposed).")
    return notes


def merge_plugins(settings: dict, plugins: list[str] | None = None) -> None:
    """Add the chosen plugins (default: all) and their marketplaces; anything the user already set is left alone."""
    plugins = DEFAULT_PLUGINS if plugins is None else plugins
    if not plugins:
        return
    markets = settings.setdefault("extraKnownMarketplaces", {})
    for name, repo in DEFAULT_MARKETPLACES.items():
        if any(p.endswith("@" + name) for p in plugins):
            markets.setdefault(name, {"source": {"source": "github", "repo": repo}})
    if not markets:
        del settings["extraKnownMarketplaces"]
    enabled = settings.setdefault("enabledPlugins", {})
    for plugin in plugins:
        enabled.setdefault(plugin, True)


def merge_hooks(settings: dict, team: bool = False) -> None:
    """Add our hooks; a hook command that is already registered is not added twice."""
    events = settings.setdefault("hooks", {})
    for event, matcher, script in HOOKS + (TEAM_HOOKS if team else []):
        command = hook_command(script)
        groups = events.setdefault(event, [])
        if any(h.get("command") == command for g in groups for h in g.get("hooks", [])):
            continue
        groups.append({"matcher": matcher, "hooks": [{"type": "command", "command": command}]})


def settings_json(data: dict, existing: Path | None = None, team: bool = False,
                  plugins: list[str] | None = None, harness: bool = True) -> str:
    """New settings, or the existing file with our rules merged in (nothing of the user's is removed)."""
    verify_tools = [f"Bash({s['run']})" for s in data["verify"]]
    allow = verify_tools + data["allow"]
    deny = data["deny"] + [f"Read(./{p})" for p in data["secretFiles"]]
    settings: dict = {"$schema": "https://json.schemastore.org/claude-code-settings.json"}
    if existing is not None and existing.exists():
        try:
            settings = json.loads(existing.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise SystemExit(f"{existing}: not valid JSON ({exc}); fix it before merging permissions") from exc
    if harness:
        permissions = settings.setdefault("permissions", {})
        permissions["allow"] = list(dict.fromkeys(permissions.get("allow", []) + allow))
        permissions["deny"] = list(dict.fromkeys(permissions.get("deny", []) + deny))
        merge_hooks(settings, team)
    if plugins:
        merge_plugins(settings, plugins)
    return json.dumps(settings, indent=2) + "\n"


def write_lf(path: Path, content: str) -> None:
    """Write UTF-8 with LF endings on every OS (Path.write_text has no newline argument before 3.10)."""
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def write(out: Path, rel: str, content: str, result: dict[str, list[str]]) -> None:
    target = out / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        proposed = target.with_name(target.name + ".scaffold-proposed")
        write_lf(proposed, content)
        result["proposed"].append(proposed.relative_to(out).as_posix())
    else:
        write_lf(target, content)
        result["created"].append(rel)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--blueprint-dir", type=Path, help="blueprint folder containing harness.json")
    source.add_argument("--harness-file", type=Path, help="any harness.json (retrofit or fallback)")
    parser.add_argument("--arch", required=True)
    parser.add_argument("--db", default=None, help="database id (default: sqlite, or the only one the stack offers)")
    parser.add_argument("--level", choices=LEVELS, default="standard")
    parser.add_argument("--team", action="store_true", help="add the team kit (docs/team.md, GitHub templates)")
    parser.add_argument("--skills", default="default",
                        help="project-scope plugins to enable: default, none, or a comma list of "
                             "code-review, commit-commands, context7, skill-creator, ui-ux-pro-max, impeccable")
    parser.add_argument("--agents", default="claude",
                        help="coding agents: claude (always included), plus codex and/or antigravity")
    parser.add_argument("--no-default-skills", action="store_true", help="same as --skills none")
    parser.add_argument("--no-slice", action="store_true", help="the project has no generated tasks golden slice")
    parser.add_argument("--name", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--today", default=dt.date.today().isoformat())
    args = parser.parse_args(argv)

    harness_file = args.harness_file or args.blueprint_dir / "harness.json"
    data = json.loads(harness_file.read_text(encoding="utf-8"))
    validate(data, harness_file)
    if args.arch not in data["architectures"]:
        parser.error(f"architecture {args.arch!r} not in {sorted(data['architectures'])}")
    if args.db is None:
        if "sqlite" not in data["database"] and len(data["database"]) != 1:
            parser.error(f"--db is required: choose from {sorted(data['database'])}")
        args.db = "sqlite" if "sqlite" in data["database"] else next(iter(data["database"]))
    if args.db not in data["database"]:
        parser.error(f"database {args.db!r} not in {sorted(data['database'])}")

    level_index = LEVELS.index(args.level)
    tags = set(LEVELS[1 : level_index + 1]) | ({"team"} if args.team else set()) | ({"noslice"} if args.no_slice else {"slice"})
    parts = list(LEVELS[: level_index + 1]) + (["team"] if args.team else [])
    agents = parse_agents(args.agents)
    tags |= set(agents) | {"agents" if agents else "claude"}
    values = build_values(data, args.arch, args.db, args.name, args.today)
    values["CONTEXT_FILE"] = "AGENTS.md" if agents else "CLAUDE.md"
    workflow = HARNESS_DIR / "partials/claude-workflow.md"
    values["CLAUDE_WORKFLOW"] = render(workflow.read_text(encoding="utf-8"), values, tags, workflow).rstrip("\n")

    result: dict[str, list[str]] = {"created": [], "proposed": []}
    for part in parts:
        root = HARNESS_DIR / part
        for src in sorted(p for p in root.rglob("*") if p.is_file()):
            rel = src.relative_to(root).as_posix()
            if part == "team" and level_index == 0 and rel.startswith(".claude/"):
                continue  # hooks and skills need the standard harness (settings.json registers them)
            if agents and rel == "CLAUDE.md":
                rel = "AGENTS.md"  # shared by every agent; the thin CLAUDE.md below imports it
            text = src.read_text(encoding="utf-8")
            # Python hooks are copied verbatim: render() would collapse the blank lines ruff format expects.
            content = text if src.suffix == ".py" else render(text, values, tags, src)
            write(args.out, rel, content, result)
            if not agents:
                continue
            if rel.startswith(".claude/skills/"):
                write(args.out, rel.replace(".claude/", ".agents/", 1), agent_skill(content), result)
            elif rel == ".claude/agents/verifier.md":
                write(args.out, ".agents/skills/verifier/SKILL.md", agent_skill(content) + FRESH_SESSION, result)
    if agents:
        for rel, partial in (("CLAUDE.md", "claude-wrapper.md"), ("docs/agents.md", "agents-doc.md")):
            src = HARNESS_DIR / "partials" / partial
            write(args.out, rel, render(src.read_text(encoding="utf-8"), values, tags, src), result)
    plugins = [] if args.no_default_skills else parse_skills(args.skills)
    if level_index >= 1 or plugins:
        settings = settings_json(data, args.out / ".claude/settings.json", args.team, plugins, harness=level_index >= 1)
        write(args.out, ".claude/settings.json", settings, result)
    if level_index >= 1:
        hook_config = {"formatFile": data.get("formatFile") or {}, "protected": data.get("protectedPaths") or []}
        write(args.out, ".claude/hooks/config.json", json.dumps(hook_config, indent=2) + "\n", result)

    if agents and (notes := disconnected_rules(args.out)):
        result["notes"] = notes
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
