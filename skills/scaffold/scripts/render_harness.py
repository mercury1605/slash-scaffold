#!/usr/bin/env python3
"""Render the AI-native harness (CLAUDE.md, docs, .claude/, specs/, team kit) for a scaffolded project.

Deterministic, standard library only, Python 3.9+. Used by the /scaffold skill when python3 is
available, and by scripts/verify-blueprint.sh in CI.

    python3 render_harness.py --blueprint-dir <skills/scaffold/blueprints/<id>> \
        --arch modular-monolith --db sqlite --level standard [--team] [--roles review] --name my-app --out <project>

    # retrofit or fallback: stack facts from a harness.json written by inspect_project.py or by Claude
    python3 render_harness.py --harness-file <harness.json> --arch existing --db existing --no-slice ...

Inputs:
  <blueprint-dir>/harness.json   stack facts (commands, verify steps, architecture, gotchas)
  ../harness/<part>/**           templates; parts: minimal, standard, full, team, review

An existing project (--arch existing) gets the instructions in .claude/rules/slash-scaffold.md, without the
architecture part, and no CLAUDE.md: Claude Code stops reading AGENTS.md once a CLAUDE.md exists, while rules
files load next to it. A project whose CLAUDE.md came from slash-scaffold keeps it (detected in --out, or named
with --claude-md), so the same text is never loaded twice.

Templates use {{PLACEHOLDER}} values and block conditionals on their own lines:
  <!-- if:standard --> ... <!-- endif -->   (tags: standard, full, team, review, slice, noslice, stopverify,
                                            guardharness, claudemd or rules, jira, github; may nest)
The `slice` tag is active unless --no-slice is given (then `noslice` is) (retrofit without the example slice), because
some text points at the generated `tasks` golden slice.

Roles: --roles review (standard or full level only) adds the read-only `reviewer` subagent, its Bash guard
hook (registered in settings.json; it acts only when the hook input's agent_type is `reviewer`, so it never
limits the main session) and a Review log section in the spec template. --roles none (the default) renders
exactly what it did before roles existed.

Default skills: unless --no-default-skills (or --skills none) is given, .claude/settings.json (written at
every level) also enables code-review, commit-commands, context7, skill-creator, ui-ux-pro-max and
impeccable (or only those named in --skills, a comma list) as project-scope plugins (`enabledPlugins` plus `extraKnownMarketplaces`). Nothing is written to the
user's global settings.

Opt-in hooks (standard and full only): --hooks stop-verify,guard-harness copies the scripts from
../harness/hooks/ and registers them. stop-verify runs the /check commands when Claude ends a turn that
changed files (and writes .claude/verify-on-stop.on, its on-switch, meant to be committed);
guard-harness blocks edits to .claude/settings*.json, hooks, agents, hook state and the verify gate
until a person creates .claude/harness-edit.on (git-ignored through .claude/.gitignore).
Without --hooks no hook file is added.

Team tools (existing projects, standard and full only): --tools jira,github adds the recipes of ../harness/tools/.
Both add permission rules (reading is allowed or follows the user's mode, changing something asks first). jira also
adds the Atlassian MCP server to .mcp.json and the /ticket skill. mcpAdds lists what .mcp.json needs. When the file exists
that is a proposal, or nothing at all when git ignores the file: the user then adds it by hand.

Retrofit safety: a file that already exists is never overwritten; the rendered version is written
next to it as <file>.scaffold-proposed. For .claude/settings.json the proposal is the existing file
with the new permission rules merged in. A file that already has the rendered content is left alone.
The script prints one JSON object listing created and proposed paths, for scaffold.lock.json, plus
unchanged paths when there are any. --dry-run prints the same lists without writing anything, plus
settingsDiff (what the settings.json proposal changes in the user's file) and the gotchas, ask and
protectedPaths of the harness.json, so the plan shows whether the user's answers are in it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import fnmatch
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

HARNESS_DIR = Path(__file__).resolve().parent.parent / "harness"
LEVELS = ("minimal", "standard", "full")
RULES_FILE = ".claude/rules/slash-scaffold.md"
IF_RE = re.compile(r"^\s*<!-- if:(\w+) -->\s*$")
ENDIF_RE = re.compile(r"^\s*<!-- endif -->\s*$")
PLACEHOLDER_RE = re.compile(r"\{\{([A-Z_]+)\}\}")


# In every CLAUDE.md we generated; two sentences, because the user may have edited one of them.
GENERATED_RE = re.compile(r"Set up with\s+\[slash-scaffold\]\(|Never make a check pass by deleting or skipping tests")


def generated_claude_md(project: Path) -> str | None:
    """The CLAUDE.md an earlier run left in use here, or None. A project with our rules file has moved on."""
    if (project / RULES_FILE).exists():
        return None
    try:
        created = json.loads((project / "scaffold.lock.json").read_text(encoding="utf-8"))["files"]["created"]
    except (OSError, ValueError, KeyError, TypeError):  # no lock, or not one of ours
        created = []
    for name in ("CLAUDE.md", ".claude/CLAUDE.md"):
        path = project / name
        if path.is_file() and (name in created or GENERATED_RE.search(path.read_text(encoding="utf-8", errors="replace"))):
            return name
    return None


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
# Existing projects only: "ask" [permission rules], "worktreeInclude" [lines for .worktreeinclude], "mcpIgnored" bool.
REQUIRED_ARCH_KEYS = {
    "name": str, "tree": str, "rules": list, "addFeature": str, "units": str, "unitList": list, "diagram": str,
}


def validate(data: dict, source: Path) -> None:
    """Fail with a readable message when a (possibly hand- or Claude-written) harness.json is incomplete."""
    problems = [f"missing or not a {t.__name__}: {k}" for k, t in REQUIRED_KEYS.items() if not isinstance(data.get(k), t)]
    fmt = data.get("formatFile")
    # One formatter, or a list of them (monorepo), each limited to its "cwd".
    formatters = fmt if isinstance(fmt, list) else [] if fmt is None else [fmt]
    if any(not (isinstance(f, dict) and "{file}" in str(f.get("run", "")) and isinstance(f.get("extensions"), list))
           for f in formatters):
        problems.append("formatFile needs 'run' (containing {file}) and an 'extensions' list")
    if not isinstance(data.get("protectedPaths", []), list):
        problems.append("protectedPaths must be a list of globs")
    if not isinstance(data.get("worktreeInclude", []), list):
        problems.append("worktreeInclude must be a list of .gitignore patterns")
    ask = data.get("ask", [])
    if not isinstance(ask, list) or not all(isinstance(r, str) and re.fullmatch(r"\w+\(.+\)", r) for r in ask):
        problems.append("ask must be a list of permission rules such as 'Bash(git push *)'")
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


APPS = ("api", "web")
APP_LABELS = {"api": "API", "web": "web app"}
APP_BLUEPRINTS = {"api": ("fastapi", "nestjs-api"), "web": ("react-spa",)}
# How each tool is pointed at an app folder without `cd`, so permission rules still match.
APP_FLAGS = {"uv": "--directory", "npm": "--prefix"}


def parse_apps(values: list[str]) -> dict[str, Path]:
    apps = dict(value.split("=", 1) for value in values if "=" in value)
    if len(values) != len(APPS) or set(apps) != set(APPS):
        raise SystemExit("--app is given twice, for api and web: api=<blueprint-dir> web=<blueprint-dir>")
    for folder in apps.values():
        if not (Path(folder) / "harness.json").is_file():
            raise SystemExit(f"{folder}: harness.json not found")
    if any(Path(apps[app]).resolve().name not in APP_BLUEPRINTS[app] for app in APPS):
        raise SystemExit("--app supported pairs: api=fastapi or api=nestjs-api, with web=react-spa")
    return {app: Path(apps[app]) for app in APPS}


def load_harness(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    validate(data, path)
    return data


def in_app(command: str, app: str) -> str | None:
    """`npm test` -> `npm --prefix apps/web test`; None for a tool we cannot point at a folder."""
    tool, _, rest = command.partition(" ")
    if command == "npm install":
        rest = "ci"  # npm ignores --prefix for a bare install (ENOENT on Windows); ci honours it
    return f"{tool} {APP_FLAGS[tool]} apps/{app} {rest}" if tool in APP_FLAGS else None


def permission_in_app(rule: str, app: str) -> str | None:
    command = in_app(rule[len("Bash("):-1], app) if rule.startswith("Bash(") else None
    return f"Bash({command})" if command else None


def compose(apps: dict[str, Path], arch_id: str) -> dict:
    """One harness description for the repository root, built from each app's harness.json."""
    parts = {app: load_harness(folder / "harness.json") for app, folder in apps.items()}
    api, web = parts["api"], parts["web"]
    commands, verify, allow, deny, secrets, protected, formatters, units = [], [], [], [], [], [], [], []
    for app, data in parts.items():
        if arch_id not in data["architectures"]:
            raise SystemExit(f"{apps[app]}: no architecture {arch_id!r}")
        for c in data["commands"]:
            run = in_app(c["run"], app) or f"cd apps/{app} && {c['run']}"
            commands.append({"name": f"{app}-{c['name']}", "run": run, "purpose": f"{app}: {c['purpose']}"})
        for s in data["verify"]:
            if not (run := in_app(s["run"], app)):
                raise SystemExit(f"{apps[app]}: verify command {s['run']!r} cannot run from the repository root")
            verify.append({**s, "name": f"{app}-{s['name']}", "run": run})
        # Anything not pointed at an app (git) stays as it is; other tools are not pre-approved.
        allow += [permission_in_app(rule, app) or (rule if rule.startswith("Bash(git ") else "")
                  for rule in data["allow"]]
        deny += data["deny"] + [p for rule in data["deny"] if (p := permission_in_app(rule, app))]
        secrets += data["secretFiles"] + [f"apps/{app}/{p}" for p in data["secretFiles"]]
        protected += [f"apps/{app}/{p.lstrip('/')}" for p in data.get("protectedPaths") or []]
        if data.get("formatFile"):
            formatters.append({**data["formatFile"], "cwd": f"apps/{app}"})
        units += [{"name": f"{app} {u['name']}", "paths": [f"apps/{app}/{p}" for p in u["paths"]]}
                  for u in data["architectures"][arch_id]["unitList"]]
    arch = {
        "name": api["architectures"][arch_id]["name"],
        "tree": (f"apps/\n├── api/    # {api['stackName']}; see apps/api/CLAUDE.md\n"
                 f"└── web/    # {web['stackName']}; see apps/web/CLAUDE.md"),
        "rules": ["`apps/web` and `apps/api` never import each other's code; they share only the HTTP API.",
                  "Each app follows the rules in its own `CLAUDE.md`."],
        "addFeature": ("Add it to the API (see `apps/api/CLAUDE.md`), then to the web app "
                       "(`apps/web/CLAUDE.md`), in one commit."),
        "units": "parts",
        "unitList": units,
        "diagram": ("flowchart LR\n  user([Browser]) --> web[apps/web]\n  web -->|HTTP /api| api[apps/api]\n"
                    "  api --> db[(SQLite)]"),
    }
    return {
        "stackName": f"{api['stackName']} + {web['stackName']}",
        "devUrl": api["devUrl"],
        "healthPath": api["healthPath"],
        "extraUrls": {"API health check": api["devUrl"] + api["healthPath"], "Web app": web["devUrl"],
                      **api.get("extraUrls", {})},
        "commands": commands,
        "verify": verify,
        "allow": [rule for rule in dict.fromkeys(allow) if rule],
        "deny": list(dict.fromkeys(deny)),
        "secretFiles": list(dict.fromkeys(secrets)),
        "protectedPaths": protected,
        "formatFile": formatters,
        "database": {"sqlite": api["database"]["sqlite"]},
        "schemaChange": ("See `apps/api/CLAUDE.md`; when the shape of a task changes, update the web app's "
                         "Zod schema in the same commit."),
        "testing": "Each app has its own tests; see the `CLAUDE.md` in its folder.",
        "gotchas": [
            "Read `apps/api/CLAUDE.md` or `apps/web/CLAUDE.md` before changing that app.",
            "The web app reaches the API only over HTTP (`/api/tasks`): change the API, `HttpTaskStore` and "
            "their tests together.",
            "Run commands from the repository root in the forms listed above, so permission rules match.",
        ],
        "architectures": {arch_id: arch},
    }


def app_context_files(apps: dict[str, Path], arch_id: str, db: str, name: str, today: str,
                      tags: set[str]) -> dict[str, str]:
    """`apps/<app>/CLAUDE.md`: what only matters inside that app."""
    template = HARNESS_DIR / "partials/app-claude.md"
    files = {}
    for app, folder in apps.items():
        data = load_harness(folder / "harness.json")
        app_db = db if db in data["database"] else next(iter(data["database"]))
        values = build_values(data, arch_id, app_db, name, today) | {"APP": APP_LABELS[app]}
        files[f"apps/{app}/CLAUDE.md"] = render(template.read_text(encoding="utf-8"), values, tags, template)
    return files


def compose_ci(apps: dict[str, Path]) -> str:
    """One workflow from each blueprint's `verify` job, run inside its app folder.

    No path filters: a required check skipped by a filter stays pending and blocks the pull request.
    """
    header, jobs = "", []
    for app, folder in apps.items():
        source = folder / "ci/.github/workflows/ci.yml"
        head, _, job = source.read_text(encoding="utf-8").partition("\njobs:\n")
        if not job.startswith("  verify:\n"):
            raise SystemExit(f"{source}: expected a single `verify` job")
        header = header or head
        job = job.replace("  verify:\n", f"  {app}:\n    defaults:\n      run:\n        working-directory: apps/{app}\n", 1)
        job = job.replace("cache: npm\n", f"cache: npm\n          cache-dependency-path: apps/{app}/package-lock.json\n")
        jobs.append(job.rstrip("\n") + "\n")
    return f"{header}\njobs:\n" + "\n".join(jobs)


REVIEW_GUARD = ".claude/hooks/guard_reviewer_bash.py"
ROLES = ("none", "review")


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
        " in `.claude/skills/check/SKILL.md` and in `.claude/settings.json`._"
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
        "VERIFY_ALLOWED_TOOLS": "\n".join(f"  - {json.dumps(t, ensure_ascii=False)}" for t in verify_tools) or "  []",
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


FORMAT_HOOK = ".claude/hooks/format_on_edit.py"
HOOKS = [
    ("PreToolUse", "Edit|Write|MultiEdit", ".claude/hooks/protect_paths.py"),
    ("PostToolUse", "Edit|Write|MultiEdit", FORMAT_HOOK),  # only with a "formatFile"
]

TEAM_HOOKS = [("PreToolUse", "Bash", ".claude/hooks/block_deploy.py")]
ROLE_HOOKS = {"review": ("PreToolUse", "Bash", REVIEW_GUARD)}

# Opt-in hooks (--hooks), copied from ../harness/hooks/. stop-verify also writes its on-switch file.
OPTIONAL_HOOKS = {
    "stop-verify": ("Stop", "", ".claude/hooks/stop_verify.py"),
    "guard-harness": ("PreToolUse", "Edit|Write|MultiEdit", ".claude/hooks/guard_harness.py"),
}
VERIFY_ON_STOP_FLAG = ".claude/verify-on-stop.on"
# Seconds; safety hooks get one so a hung hook cannot stall the session (scripts/check_harness.py warns).
HOOK_TIMEOUTS = {
    ".claude/hooks/protect_paths.py": 30,
    ".claude/hooks/block_deploy.py": 30,
    ".claude/hooks/guard_harness.py": 30,
    REVIEW_GUARD: 30,
    ".claude/hooks/stop_verify.py": 300,
}
# Safety hooks: a crash or a timeout blocks the call instead of letting it through (Stop hooks ignore this field).
BLOCK_ON_FAILURE = (".claude/hooks/protect_paths.py", ".claude/hooks/block_deploy.py", ".claude/hooks/guard_harness.py", REVIEW_GUARD)


def parse_names(value: str, known: list[str] | dict, kind: str) -> list[str]:
    """Comma list of known names; `none` or empty -> []."""
    names = [n.strip().lower() for n in value.split(",") if n.strip() and n.strip().lower() != "none"]
    unknown = [n for n in names if n not in known]
    if unknown:
        raise SystemExit(f"unknown {kind} {unknown[0]!r}; choose from: {', '.join(known)}, or none")
    return list(dict.fromkeys(names))


# What a safety hook does when no Python runs. Default: skip with a warning, so a teammate without Python can still work.
NO_PYTHON = {
    # The reviewer guard fails closed for the reviewer only: plain sh finds its agent_type in the input,
    # so the main session keeps working on a machine without Python.
    REVIEW_GUARD: ('IN=$(cat); case "$IN" in *\'"agent_type"\'*reviewer*) echo "Blocked for the reviewer: '
                   'Python 3 not found, so its Bash guard cannot run" >&2; exit 2;; esac; exit 0'),
}


SKIPPED = 'echo "slash-scaffold hook skipped: Python 3 not found" >&2; exit 1'  # not a block, except with onFailure


def hook_command(script: str, fallback: str = "") -> str:
    """Run a hook script with whichever Python launcher works.

    Claude Code runs hook commands through a POSIX shell on every OS (Git Bash on Windows), where
    `python3` is often missing or a Microsoft Store stub. Try python3, python, then py, using the
    first one that really runs. When none does, the hook is skipped with a warning instead of
    breaking the session, unless NO_PYTHON says otherwise for that script.
    """
    if not fallback and script in BLOCK_ON_FAILURE:  # exit 1 would block here, so warn with exit 0
        warning = json.dumps({"systemMessage": f"Python 3 not found, so {script} did not run"})
        fallback = NO_PYTHON.get(script, f"echo '{warning}'; exit 0")
    fallback = fallback or SKIPPED
    return (
        'PY=$(for p in python3 python py; do "$p" -c "" >/dev/null 2>&1 && echo "$p" && break; done); '
        f'if [ -n "$PY" ]; then "$PY" "$CLAUDE_PROJECT_DIR/{script}"; '
        f'else {fallback}; fi'
    )


# The team's tools (--tools): one folder each in ../harness/tools/, with a recipe.json (permission rules, MCP server,
# the date it was checked) and the files to copy.
TOOLS_DIR = HARNESS_DIR / "tools"
TOOLS = sorted(p.parent.name for p in TOOLS_DIR.glob("*/recipe.json"))


def read_object(path: Path, sections: tuple[str, ...]) -> dict:
    """A JSON config file of the user, or {} when there is none. These sections must be objects when present."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise SystemExit(f"{path}: not valid JSON ({exc}); fix it first") from exc
    if not isinstance(data, dict) or any(not isinstance(data.get(key, {}), dict) for key in sections):
        raise SystemExit(f"{path}: expected a JSON object, with objects for {', '.join(sections)}; fix it first")
    return data


def servers_of(config: dict, url: str) -> list[str]:
    """Names of the MCP servers that reach the site of this url, also through a proxy command or a variable's default."""
    site = re.compile(rf"//{re.escape(urlsplit(url).netloc)}(?![\w.-])", re.I)
    return [name for name, server in config.get("mcpServers", {}).items() if site.search(json.dumps(server))]


def load_tools(tools: list[str], out: Path) -> tuple[dict, dict[str, str], dict, str | None]:
    """For these tools: the permission rules, the template values, what .mcp.json needs, and its new content (None when
    no tool has a server)."""
    rules: dict = {"allow": [], "ask": []}
    values: dict[str, str] = {}
    adds: dict = {}
    path = out / ".mcp.json"
    recipes = {tool: json.loads((TOOLS_DIR / tool / "recipe.json").read_text(encoding="utf-8")) for tool in tools}
    wants_server = any("mcp" in recipe for recipe in recipes.values())
    config = read_object(path, ("mcpServers",)) if wants_server else {}
    for tool, recipe in recipes.items():
        names = [""]
        if "mcp" in recipe:
            servers = config.setdefault("mcpServers", {})
            wanted = recipe["mcp"]["server"]
            names = servers_of(config, wanted["url"])
            for name in names:
                if isinstance(servers[name], dict) and "url" in servers[name] and "type" not in servers[name]:
                    adds[name] = {"type": wanted["type"]}  # Claude Code skips a server with a url and no type
            if not names:
                base = recipe["mcp"]["name"]
                names = [next(n for n in (base, *(f"{base}-{i}" for i in range(2, len(servers) + 3))) if n not in servers)]
                adds[names[0]] = wanted
            for name, fields in adds.items():
                servers[name] = {**servers.get(name, {}), **fields}
            # Claude Code replaces other characters with `_` in tool names.
            names = [re.sub(r"[^A-Za-z0-9_-]", "_", name) for name in names]
            values[f"{tool.upper()}_SERVER"] = names[0]
        for key in rules:
            rules[key] += [rule.replace("{server}", name) for name in names for rule in recipe[key]]
    if not wants_server:
        return rules, values, adds, None
    if not adds:
        return rules, values, adds, path.read_text(encoding="utf-8")  # keep the user's formatting
    return rules, values, adds, json.dumps(config, indent=2, ensure_ascii=False) + "\n"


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


def hook_entry(script: str) -> dict:
    hook = {"type": "command", "command": hook_command(script)}
    if script in HOOK_TIMEOUTS:
        hook["timeout"] = HOOK_TIMEOUTS[script]
    if script in BLOCK_ON_FAILURE:
        hook["onFailure"] = "block"
    return hook


def refresh_hooks(events: dict) -> None:
    """Bring the hooks an earlier version registered up to date. Only commands we wrote are recognised."""
    known = {}
    for _, _, script in [*HOOKS, *TEAM_HOOKS, *OPTIONAL_HOOKS.values(), *ROLE_HOOKS.values()]:
        entry = hook_entry(script)
        # 0.2.0 wrote a plain python3 command; 0.3.0 to 0.7.0 ended every command with SKIPPED.
        for command in (f'python3 "$CLAUDE_PROJECT_DIR/{script}"', hook_command(script, SKIPPED), entry["command"]):
            known[command] = entry
    for hook in (h for groups in events.values() for g in groups for h in g.get("hooks", [])):
        if hook.get("command") in known:
            entry = known[hook["command"]]
            hook["command"] = entry["command"]
            for key, value in entry.items():
                hook.setdefault(key, value)


def merge_hooks(settings: dict, team: bool = False, extra: list[str] | None = None,
                roles: list[str] | None = None, formatter: bool = True) -> None:
    """Add our hooks; a hook command that is already registered is not added twice."""
    events = settings.setdefault("hooks", {})
    refresh_hooks(events)
    chosen = [h for h in HOOKS if formatter or h[2] != FORMAT_HOOK]
    chosen += (TEAM_HOOKS if team else []) + [OPTIONAL_HOOKS[n] for n in extra or []]
    for event, matcher, script in chosen + [ROLE_HOOKS[r] for r in roles or [] if r in ROLE_HOOKS]:
        hook = hook_entry(script)
        groups = events.setdefault(event, [])
        if any(h.get("command") == hook["command"] for g in groups for h in g.get("hooks", [])):
            continue
        groups.append({"matcher": matcher, "hooks": [hook]} if matcher else {"hooks": [hook]})


def merge_rules(current: list[str], new: list[str]) -> list[str]:
    """The user's rules, then ours. A `Read(!...)` of ours is left out when it would reopen what a rule of theirs blocks."""
    legacy = re.compile(r"Read\(\./(apps/(api|web)/)?\.env(\.\*)?\)")  # ours, up to 0.7.0
    theirs = [r for r in current if r.startswith("Read(") and ".env" in r and r not in new and not legacy.fullmatch(r)
              and fnmatch.fnmatchcase(".env.example", r[5:-1].split("/")[-1])]
    return list(dict.fromkeys(current + [r for r in new if not (theirs and r.startswith("Read(!"))]))


def settings_json(data: dict, existing: Path | None = None, team: bool = False,
                  plugins: list[str] | None = None, harness: bool = True, hooks: list[str] | None = None,
                  roles: list[str] | None = None) -> str:
    """New settings, or the existing file with our rules merged in (nothing of the user's is removed)."""
    verify_tools = [f"Bash({s['run']})" for s in data["verify"]]
    allow = verify_tools + data["allow"]
    deny = data["deny"] + [f"Read(./{p})" for p in data["secretFiles"]]
    before = text = None
    settings: dict = {"$schema": "https://json.schemastore.org/claude-code-settings.json"}
    if existing is not None and existing.exists():
        settings = read_object(existing, ("permissions", "hooks", "extraKnownMarketplaces", "enabledPlugins"))
        text = existing.read_text(encoding="utf-8")
        before = json.loads(text)
    if harness:
        permissions = settings.setdefault("permissions", {})
        permissions["allow"] = merge_rules(permissions.get("allow", []), allow)
        permissions["deny"] = merge_rules(permissions.get("deny", []), deny)
        if data.get("ask"):
            # On Windows Claude can also run a command through the PowerShell tool.
            ask = [r for rule in data["ask"] for r in (rule, re.sub(r"^Bash\(", "PowerShell(", rule))]
            permissions["ask"] = merge_rules(permissions.get("ask", []), ask)
        merge_hooks(settings, team, hooks, roles, bool(data.get("formatFile")))
    if plugins:
        merge_plugins(settings, plugins)
    if settings == before:
        return text  # nothing to add: keep the user's formatting
    return json.dumps(settings, indent=2) + "\n"


def write_lf(path: Path, content: str) -> None:
    """Write UTF-8 with LF endings on every OS (Path.write_text has no newline argument before 3.10)."""
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def settings_diff(existing: Path, content: str) -> str:
    """Only the keys and rules that change: the user's own formatting does not show up."""
    current = json.dumps(json.loads(existing.read_text(encoding="utf-8")), indent=2)
    return "\n".join(difflib.unified_diff(current.splitlines(), content.splitlines(), "current", "proposed", lineterm=""))


def write(out: Path, rel: str, content: str, result: dict[str, list[str]], dry_run: bool = False) -> None:
    target = out / rel
    parent = next(path for path in target.parents if path.exists())
    if not parent.is_dir():
        raise SystemExit(f"{parent} is a file, but {rel} needs a folder there; rename it or leave this part out")
    proposed = target.with_name(target.name + ".scaffold-proposed")
    same = target.is_file() and target.read_text(encoding="utf-8", errors="replace") == content
    if same and not proposed.exists():  # a proposal from an earlier run is refreshed below, never left stale
        result.setdefault("unchanged", []).append(rel)
    elif target.exists():
        if not dry_run:
            write_lf(proposed, content)
        result["proposed"].append(proposed.relative_to(out).as_posix())
    else:
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            write_lf(target, content)
        result["created"].append(rel)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--blueprint-dir", type=Path, help="blueprint folder containing harness.json")
    source.add_argument("--harness-file", type=Path, help="any harness.json (retrofit or fallback)")
    source.add_argument("--app", action="append", metavar="NAME=BLUEPRINT_DIR",
                        help="monorepo layout: give twice, api=<dir> and web=<dir>")
    parser.add_argument("--ci", action="store_true", help="monorepo layout: also write the GitHub Actions workflow")
    parser.add_argument("--arch", required=True)
    parser.add_argument("--db", default=None, help="database id (default: sqlite, or the only one the stack offers)")
    parser.add_argument("--level", choices=LEVELS, default="standard")
    parser.add_argument("--team", action="store_true", help="add the team kit (docs/team.md, GitHub templates)")
    parser.add_argument("--roles", choices=ROLES, default="none",
                        help="review: add the read-only reviewer subagent (standard or full level only)")
    parser.add_argument("--skills", default="default",
                        help="project-scope plugins to enable: default, none, or a comma list of "
                             "code-review, commit-commands, context7, skill-creator, ui-ux-pro-max, impeccable")
    parser.add_argument("--no-default-skills", action="store_true", help="same as --skills none")
    parser.add_argument("--hooks", default="none",
                        help="opt-in hooks (standard and full): none, or a comma list of " + ", ".join(OPTIONAL_HOOKS))
    parser.add_argument("--tools", default="none",
                        help="existing project (standard and full): none, or a comma list of " + ", ".join(TOOLS))
    parser.add_argument("--no-slice", action="store_true", help="the project has no generated tasks golden slice")
    parser.add_argument("--claude-md", choices=("CLAUDE.md", ".claude/CLAUDE.md"),
                        help=f"existing project: keep the instructions in this file instead of {RULES_FILE}")
    parser.add_argument("--name", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    parser.add_argument("--today", default=dt.date.today().isoformat())
    args = parser.parse_args(argv)

    apps = parse_apps(args.app) if args.app else {}
    if apps:
        if args.db not in (None, "sqlite"):
            raise SystemExit("--app (monorepo layout) supports SQLite only; use --db sqlite")
        data = compose(apps, args.arch)
    else:
        data = load_harness(args.harness_file or args.blueprint_dir / "harness.json")
    if args.arch not in data["architectures"]:
        parser.error(f"architecture {args.arch!r} not in {sorted(data['architectures'])}")
    if args.db is None:
        if "sqlite" not in data["database"] and len(data["database"]) != 1:
            parser.error(f"--db is required: choose from {sorted(data['database'])}")
        args.db = "sqlite" if "sqlite" in data["database"] else next(iter(data["database"]))
    if args.db not in data["database"]:
        parser.error(f"database {args.db!r} not in {sorted(data['database'])}")

    level_index = LEVELS.index(args.level)
    hooks = parse_names(args.hooks, OPTIONAL_HOOKS, "hook")
    tools = parse_names(args.tools, TOOLS, "tool")
    if tools and (level_index == 0 or args.arch != "existing"):
        parser.error("--tools needs an existing project (--arch existing) and the standard or full harness")
    if hooks and level_index == 0:
        parser.error("--hooks needs the standard or full harness")
    if args.roles == "review" and level_index == 0:
        parser.error("--roles review needs --level standard or full (it uses specs/ and the verifier)")
    review = ["review"] if args.roles == "review" else []
    tags = set(LEVELS[1 : level_index + 1]) | ({"team"} if args.team else set()) | ({"noslice"} if args.no_slice else {"slice"})
    tags |= {name.replace("-", "") for name in hooks}  # stopverify, guardharness
    tags |= set(review) | set(tools) | ({"formatter"} if data.get("formatFile") else set())
    tags.add("health" if data["devUrl"] else "nohealth")
    parts = list(LEVELS[: level_index + 1]) + (["team"] if args.team else []) + review
    parts += [f"tools/{tool}" for tool in tools]
    values = build_values(data, args.arch, args.db, args.name, args.today)
    claude_md = "CLAUDE.md" if args.arch != "existing" else args.claude_md or generated_claude_md(args.out)
    tool_rules, tool_values, mcp_adds, mcp_json = load_tools(tools, args.out) if tools else ({}, {}, {}, None)
    values.update(tool_values)
    tags.add("claudemd" if claude_md else "rules")
    if claude_md:
        values.update(INSTRUCTIONS_FILE=claude_md, ARCH_RULES_FILE=claude_md, SCHEMA_HEADING="Database changes")
    else:
        values.update(INSTRUCTIONS_FILE=RULES_FILE, ARCH_RULES_FILE="docs/architecture.md", SCHEMA_HEADING="Data")

    result: dict = {"created": [], "proposed": []}

    def put(rel: str, content: str) -> None:
        write(args.out, rel, content, result, args.dry_run)

    for part in parts:
        root = HARNESS_DIR / part
        for src in sorted(p for p in root.rglob("*") if p.is_file()):
            rel = src.relative_to(root).as_posix()
            if rel == "recipe.json":
                continue
            if rel == "CLAUDE.md":
                rel = values["INSTRUCTIONS_FILE"]
            if part == "team" and level_index == 0 and rel.startswith(".claude/"):
                continue  # hooks and skills need the standard harness (settings.json registers them)
            if rel == FORMAT_HOOK and not data.get("formatFile"):
                continue
            text = src.read_text(encoding="utf-8")
            # Python hooks are copied verbatim: render() would collapse the blank lines ruff format expects.
            put(rel, text if src.suffix == ".py" else render(text, values, tags, src))
    for rel, content in (app_context_files(apps, args.arch, args.db, args.name, args.today, tags) if apps else {}).items():
        put(rel, content)
    for name in hooks:
        script = OPTIONAL_HOOKS[name][2]
        put(script, (HARNESS_DIR / "hooks" / Path(script).name).read_text(encoding="utf-8"))
    if "guard-harness" in hooks:  # the unlock switch must never reach a commit (stop-verify's is committed)
        put(".claude/.gitignore", "harness-edit.on\n")
    if "stop-verify" in hooks:
        put(VERIFY_ON_STOP_FLAG, "Delete this file to stop running the /check commands when Claude "
            "ends a turn (.claude/hooks/stop_verify.py).\n")
    if apps and args.ci:
        put(".github/workflows/ci.yml", compose_ci(apps))
    plugins = [] if args.no_default_skills else parse_skills(args.skills)
    if data.get("worktreeInclude") and level_index >= 1:
        put(".worktreeinclude", "# Git-ignored files that Claude Code copies into each new worktree (.gitignore syntax).\n"
            + "".join(f"{line}\n" for line in data["worktreeInclude"]))
    if level_index >= 1 or plugins:
        if mcp_adds:
            result["mcpAdds"] = mcp_adds
        # A git-ignored .mcp.json can hold tokens, and git would not ignore a copy of it.
        if mcp_json and not (data.get("mcpIgnored") and (args.out / ".mcp.json").exists()):
            put(".mcp.json", mcp_json)
        with_tools = {**data, **{key: data.get(key, []) + rules for key, rules in tool_rules.items()}}
        settings = settings_json(with_tools, args.out / ".claude/settings.json", args.team, plugins,
                                 harness=level_index >= 1, hooks=hooks, roles=review)
        put(".claude/settings.json", settings)
        if args.dry_run and ".claude/settings.json.scaffold-proposed" in result["proposed"]:
            result["settingsDiff"] = settings_diff(args.out / ".claude/settings.json", settings)
    if level_index >= 1:
        hook_config = {"formatFile": data.get("formatFile") or {}, "protected": data.get("protectedPaths") or []}
        put(".claude/hooks/config.json", json.dumps(hook_config, indent=2) + "\n")

    if args.dry_run:
        result.update(dryRun=True, tools=tools, gotchas=data["gotchas"], ask=data.get("ask", []), protectedPaths=data.get("protectedPaths") or [])
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
