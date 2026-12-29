#!/usr/bin/env python3
"""Silent inspection for /scaffold (Step 0). Read-only: never writes inside the project.

    python3 inspect_project.py [<project-dir>] [--emit-harness <path>] [--blueprints-dir <dir>]

Prints one JSON object describing the folder:

  mode            greenfield | retrofit | already-scaffolded
  stack           detected stack: id, name, language, blueprint (matching blueprint id or null),
                  frameworkVersion, notes
  packageManager  npm | pnpm | yarn | bun | uv | poetry | pip | go | cargo | maven | gradle | null
  commands        {dev, install, format-check, lint, typecheck, test, build}: commands that already
                  exist in the project (package.json scripts, pyproject tools, Makefile targets, GitHub Actions,
                  ...) or that the toolchain provides (go test), or null
  verify          ordered list of {name, run} built from those commands
  signals         configuration facts within a size limit: generatedDirs (generated, vendored and build
                  folders), envFiles (never their content), migrations, ciCommands (GitHub Actions `run`
                  lines), makeTargets, formatters, truncated (the lists cut to keep this report small)
  architecture    {guess: modular-monolith | layered | unknown, evidence: [...]}
  protectedPaths  globs for the committed vendored and generated folders, which the edit hook blocks
  worktreeInclude the git-ignored .env* files (.gitignore patterns), for a new .worktreeinclude
  github          true when a git remote is on github.com
  warnings        things to tell the user
  harnessFiles    existing AI/team files (CLAUDE.md, AGENTS.md, .claude/settings.json, ...)
  tools           versions of git, node, npm, pnpm, python3, uv, docker (null when missing)

With --emit-harness, also writes a harness.json (same format as blueprints/<id>/harness.json) for
the existing project, so render_harness.py can generate a retrofit harness whose commands are the
project's real commands. Standard library only, Python 3.9+.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.9/3.10
    tomllib = None

GREENFIELD_OK = {".git", "README.md", "README", "LICENSE", "LICENSE.md", "LICENSE.txt", ".gitignore", ".DS_Store"}
IGNORED_DIRS = {
    ".git", "node_modules", ".venv", "venv", "env", "__pycache__", ".next", "dist", "build", "out",
    "target", ".mypy_cache", ".ruff_cache", ".pytest_cache", ".turbo", "coverage", ".idea", ".vscode",
}
# Caches are left out: there is one in every Python package, and nobody edits them.
# `env` can be a source folder; a virtual environment is recognised by its pyvenv.cfg instead.
GENERATED_DIRS = {d for d in IGNORED_DIRS if "cache" not in d and d not in (".git", ".idea", ".vscode", "env")} | {
    "vendor", "third_party", "generated", "__generated__",
}
# The generated folders a repository can hold on purpose; the others are install or build output.
COMMITTED_DIRS = {"vendor", "third_party", "generated", "__generated__"}
ENV_TEMPLATES = (".example", ".sample", ".template")  # same as in protect_paths.py
MIGRATION_DIRS = {"migrations", "migrate", "alembic"}
SIGNAL_LIMIT = 15  # entries per list, so the report stays small in a large repository
SIGNAL_DEPTH = 4
HARNESS_DIR = Path(__file__).resolve().parent.parent / "harness"
# Files /scaffold itself writes: listing them as project structure would change the next run's output.
HARNESS_FILES = {"scaffold.lock.json"} | {
    path.relative_to(HARNESS_DIR / part).as_posix()
    for part in ("minimal", "standard", "full", "team", "review")
    for path in (HARNESS_DIR / part).rglob("*") if path.is_file()
}
MODULAR_DIRS = {"modules", "features", "domains", "slices"}
LAYERED_DIRS = {"controllers", "routes", "routers", "services", "repositories", "repository", "models", "handlers"}
HARNESS_CANDIDATES = [
    "CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".mcp.json", ".worktreeinclude",
    ".claude/rules", ".claude/settings.json", ".claude/settings.local.json", ".claude/commands",
    ".claude/skills", ".claude/agents", ".claude/hooks", "docs/architecture.md", "specs", "intent", "REVIEW.md", ".github/workflows", ".github/pull_request_template.md",
    ".github/ISSUE_TEMPLATE", "CONTRIBUTING.md", ".cursorrules", ".github/copilot-instructions.md",
]
SHELL_SYNTAX = re.compile(r"#|(?:for|while|do|done|if|then|elif|else|fi|case|esac|set|export|echo)\b|\w+=")
VERIFY_ORDER = ["format-check", "lint", "typecheck", "test", "build"]
MAKE_CHECKS = {
    "format-check": ("format-check", "fmt-check", "check-format"), "lint": ("lint",),
    "typecheck": ("typecheck", "type-check"), "test": ("test",), "build": ("build",),
}
# A CI command is pre-approved and run by /check, so only these exact forms count: a known checker with plain
# paths and harmless flags. Anything else is listed under signals and left for the user to decide.
CI_RUNNER = r"(?:(?:uv|poetry|pipenv) run |npx |pnpm exec |yarn |python3? -m )?"
CI_ARGS = (r"(?: +(?:(?!\S*\.\.)[\w.][\w./-]*|-[vqxst]+|--(?:check|diff|strict|noEmit|verbose|quiet|cov(?:=[\w./-]+)?"
           r"|cov-report=[\w-]+|max-warnings(?:=0)?)))*")
CI_CHECKS = {
    "format-check": r"(?=.* --check(?: |$))(?:ruff format|black|prettier)" + CI_ARGS,
    "lint": r"(?:ruff check|flake8|pylint|eslint)" + CI_ARGS,
    "typecheck": rf"(?:(?:mypy|pyright){CI_ARGS}|(?=.* --noEmit(?: |$))tsc(?: +-p +[\w][\w./-]*)?{CI_ARGS})",
    "test": rf"(?:(?:pytest|unittest){CI_ARGS}|tox)",
}
# Lines that may stand next to a check in the same step without changing what it means.
CI_SETUP = r"(?:python3? -m )?(?:(?:uv )?pip3?|uv|npm|pnpm|yarn|poetry|pipenv) (?:install|ci|sync)\b[^$&|;<>`\\]*|set -[\w -]+"
CI_SECRET = re.compile(r"(?i)(?:login|curl|mysql).*\s-[pu]|--pass[\s=]|passw|token|secret|(?:api|access).?key|authorization|bearer"
                       r"|://[^/\s]*@")


# ---------------------------------------------------------------- helpers

def tool_version(cmd: list[str]) -> str | None:
    if not shutil.which(cmd[0]):
        return None
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"\d+\.\d+(\.\d+)?", out.stdout + out.stderr)
    return m.group(0) if m else None


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def node_deps(pkg: dict) -> dict:
    return {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}


def read_toml(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    if tomllib is not None:
        try:
            return tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            return {}
    return {"_raw": text}  # Python < 3.11: fall back to substring checks


def major(version: str | None) -> int | None:
    m = re.search(r"\d+", version or "")
    return int(m.group(0)) if m else None


def is_harness(path: Path, root: Path) -> bool:
    """A file /scaffold writes, or a folder that holds nothing else."""
    if path == root / ".claude" or path.name.endswith(".scaffold-proposed"):
        return True
    if path.is_symlink() or not path.is_dir():
        return path.relative_to(root).as_posix() in HARNESS_FILES
    children = list(path.iterdir())
    return bool(children) and all(is_harness(child, root) for child in children)


def tree(root: Path, depth: int = 2, limit: int = 12) -> str:
    lines: list[str] = []

    def walk(directory: Path, prefix: str, level: int) -> None:
        entries = sorted(
            (p for p in directory.iterdir() if p.name not in IGNORED_DIRS and not is_harness(p, root)),
            key=lambda p: (not p.is_dir(), p.name.lower()),
        )
        shown = entries[:limit]
        for i, entry in enumerate(shown):
            last = i == len(shown) - 1 and len(entries) <= limit
            lines.append(f"{prefix}{'└── ' if last else '├── '}{entry.name}{'/' if entry.is_dir() else ''}")
            if entry.is_dir() and level < depth:
                walk(entry, prefix + ("    " if last else "│   "), level + 1)
        if len(entries) > limit:
            lines.append(f"{prefix}└── … ({len(entries) - limit} more)")

    walk(root, "", 1)
    return "\n".join(lines)


def source_root(root: Path) -> Path:
    for candidate in ("src", "app", "lib"):
        if (root / candidate).is_dir():
            return root / candidate
    return root


# ---------------------------------------------------------------- detection

def detect_mode(root: Path) -> str:
    if (root / "scaffold.lock.json").exists():
        return "already-scaffolded"
    names = {p.name for p in root.iterdir()}
    return "greenfield" if names <= GREENFIELD_OK else "retrofit"


def detect_node(root: Path) -> dict | None:
    pkg = read_json(root / "package.json")
    if not pkg:
        return None
    deps = node_deps(pkg)
    scripts: dict[str, str] = pkg.get("scripts") or {}
    if (root / "pnpm-lock.yaml").exists():
        pm = "pnpm"
    elif (root / "yarn.lock").exists():
        pm = "yarn"
    elif (root / "bun.lockb").exists() or (root / "bun.lock").exists():
        pm = "bun"
    else:
        pm = "npm"

    def run(script: str) -> str:
        if pm == "npm":
            return "npm test" if script == "test" else f"npm run {script}"
        return f"{pm} {script}" if pm in ("yarn", "pnpm") else f"bun run {script}"

    def first(*names: str) -> str | None:
        return next((run(n) for n in names if n in scripts), None)

    commands = {
        "install": {"npm": "npm install", "pnpm": "pnpm install", "yarn": "yarn install", "bun": "bun install"}[pm],
        "dev": first("dev", "start:dev", "start"),
        "format-check": first("format:check", "format-check", "fmt:check", "prettier:check"),
        "lint": first("lint"),
        "typecheck": first("typecheck", "type-check", "check-types", "tsc"),
        "test": first("test", "test:unit") if "no test specified" not in scripts.get("test", "") else None,
        "build": first("build"),
    }
    notes: list[str] = []
    dev_url = ""
    if "next" in deps:
        version = deps["next"]
        stack = {"id": "nextjs", "name": "Next.js", "frameworkVersion": version}
        version_major = major(version)
        if version_major is not None and version_major < 16:
            notes.append(f"Next.js {version}: the nextjs-fullstack blueprint targets Next.js 16, so its gotchas may not apply.")
        blueprint, dev_url = "nextjs-fullstack", "http://localhost:3000"
    elif "@nestjs/core" in deps:
        stack, blueprint = {"id": "nestjs", "name": "NestJS", "frameworkVersion": deps["@nestjs/core"]}, None
    elif "vite" in deps and "react" in deps:
        stack = {"id": "react-vite", "name": "React + Vite", "frameworkVersion": deps["vite"]}
        blueprint, dev_url = "react-spa", "http://localhost:5173"
        for label, dep, target in (("Vite", "vite", 8), ("React", "react", 19)):
            version_major = major(deps[dep])
            if version_major is not None and version_major < target:
                notes.append(f"{label} {deps[dep]}: the react-spa blueprint targets {label} {target}, so its gotchas may not apply.")
    elif "express" in deps:
        stack, blueprint = {"id": "express", "name": "Express", "frameworkVersion": deps["express"]}, None
    else:
        stack, blueprint = {"id": "node", "name": "Node.js", "frameworkVersion": None}, None
    language = "TypeScript" if "typescript" in deps or (root / "tsconfig.json").exists() else "JavaScript"
    return {**stack, "language": language, "blueprint": blueprint, "notes": notes, "packageManager": pm,
            "commands": commands, "devUrl": dev_url}


def detect_python(root: Path) -> dict | None:
    pyproject = read_toml(root / "pyproject.toml")
    req = read_text(root / "requirements.txt")
    if not pyproject and not req and not (root / "setup.py").exists():
        return None
    toml_text = pyproject["_raw"] if "_raw" in pyproject else json.dumps(pyproject)
    raw = toml_text.lower() + "\n" + req.lower()
    # Files that declare development tools. Not used to detect the stack: they also hold prose and docs dependencies.
    declared = [*(p for pattern in ("*requirements*", "requirements/*") for ext in (".txt", ".in")
                  for p in root.glob(pattern + ext)),
                *(root / name for name in ("setup.py", "setup.cfg", "tox.ini", "Pipfile"))]
    extra = re.sub(r"#.*", "", "\n".join(map(read_text, declared)).lower())
    extra = re.sub(r"^keywords\s*=.*(?:\n[ \t]+.*)*|\bkeywords\s*=\s*\[[^\]]*\]", "", extra, flags=re.M)
    tool = pyproject.get("tool", {}) if "_raw" not in pyproject else {}

    def has(name: str) -> bool:
        return re.search(rf"(^|[\"'\s\[,]){re.escape(name)}([\]\"'\s<>=~!;,\[]|$)", raw, re.M) is not None

    def uses(name: str) -> bool:
        """Configured, or declared as a requirement: `name`, `"name[extra]>=1"`, `name = "*"`, `deps = name`; never prose."""
        requirement = rf"(?:^|[\"';]|^[\w.-]+[ \t]*=)[ \t]*{name}(?:\[[^\]\n]*\])?[ \t]*(?:[<>=~!;][^\"'\n]*)?(?:[\"']|$)"
        return (name in tool or f"[tool.{name}" in raw or has(name)
                or re.search(rf"^\[(?:tool:)?{name}\]|{requirement}", extra, re.M) is not None)

    if (root / "uv.lock").exists():
        pm, prefix, install = "uv", "uv run ", "uv sync"
    elif (root / "poetry.lock").exists() or "poetry" in tool:
        pm, prefix, install = "poetry", "poetry run ", "poetry install"
    else:
        pm, prefix, install = "pip", "python -m ", "pip install -r requirements.txt" if req else "pip install -e ."
    uses_ruff = uses("ruff")
    uses_mypy = uses("mypy")
    uses_pytest = (uses("pytest")
                   or any((root / name).exists() for name in ("pytest.ini", "conftest.py"))
                   or any((root / "tests").rglob("conftest.py"))
                   or any(re.search(r"^(?:import|from) pytest\b", read_text(p), re.M)
                          for p in sorted((root / "tests").rglob("test_*.py"))[:20]))
    commands = {
        "install": install,
        "dev": None,
        "format-check": f"{prefix}ruff format --check ." if uses_ruff else (f"{prefix}black --check ." if uses("black") else None),
        "lint": f"{prefix}ruff check ." if uses_ruff else (f"{prefix}flake8" if uses("flake8") else None),
        "typecheck": f"{prefix}mypy ." if uses_mypy else None,
        "test": (f"{prefix}pytest" if pm != "pip" else "python -m pytest") if uses_pytest else None,
        "build": None,
    }
    if has("fastapi"):
        stack, blueprint, dev_url = {"id": "fastapi", "name": "FastAPI"}, "fastapi", "http://127.0.0.1:8000"
        for entry in ("app/main.py", "main.py", "src/main.py"):
            if (root / entry).exists():
                commands["dev"] = f"{prefix if pm != 'pip' else ''}fastapi dev {entry}"
                break
    elif has("django"):
        stack, blueprint, dev_url = {"id": "django", "name": "Django"}, None, "http://127.0.0.1:8000"
        if (root / "manage.py").exists():
            commands["dev"] = f"{prefix if pm != 'pip' else ''}python manage.py runserver"
            commands["test"] = commands["test"] or "python manage.py test"
    elif has("flask"):
        stack, blueprint, dev_url = {"id": "flask", "name": "Flask"}, None, "http://127.0.0.1:5000"
        commands["dev"] = f"{prefix if pm != 'pip' else ''}flask run"
    else:
        stack, blueprint, dev_url = {"id": "python", "name": "Python"}, None, ""
    return {**stack, "frameworkVersion": None, "language": "Python", "blueprint": blueprint, "notes": [],
            "packageManager": pm, "commands": commands, "devUrl": dev_url}


def detect_other(root: Path) -> dict | None:
    if (root / "go.mod").exists():
        return {"id": "go", "name": "Go", "language": "Go", "packageManager": "go", "devUrl": "",
                "commands": {"install": "go mod download", "dev": "go run .", "format-check": 'test -z "$(gofmt -l .)"',
                             "lint": "go vet ./...", "typecheck": None, "test": "go test ./...", "build": "go build ./..."}}
    if (root / "Cargo.toml").exists():
        return {"id": "rust", "name": "Rust", "language": "Rust", "packageManager": "cargo", "devUrl": "",
                "commands": {"install": "cargo fetch", "dev": "cargo run", "format-check": "cargo fmt --check",
                             "lint": "cargo clippy -- -D warnings", "typecheck": None, "test": "cargo test",
                             "build": "cargo build"}}
    for wrapper, pm, test, build in (
        ("mvnw", "maven", "test", "-DskipTests package"),
        ("gradlew", "gradle", "test", "build -x test"),
    ):
        if (root / wrapper).exists() or (root / ("pom.xml" if pm == "maven" else "build.gradle")).exists() \
                or (pm == "gradle" and (root / "build.gradle.kts").exists()):
            tool = f"./{wrapper}" if (root / wrapper).exists() else wrapper[:-1]  # mvn, gradle
            return {"id": "java-" + pm, "name": f"Java ({pm.capitalize()})", "language": "Java", "packageManager": pm,
                    "devUrl": "", "commands": {"install": None, "dev": None, "format-check": None, "lint": None,
                                               "typecheck": None, "test": f"{tool} {test}",
                                               "build": f"{tool} {build}"}}
    return None


def detect_stack(root: Path) -> dict:
    found = detect_node(root) or detect_python(root) or detect_other(root)
    if found is None:
        return {"id": None, "name": None, "language": None, "blueprint": None, "frameworkVersion": None, "notes": [],
                "packageManager": None, "commands": {k: None for k in ["install", "dev", *VERIFY_ORDER]}, "devUrl": ""}
    found.setdefault("blueprint", None)
    found.setdefault("frameworkVersion", None)
    found.setdefault("notes", [])
    return found


def make_targets(root: Path) -> list[str]:
    text = next((read_text(root / n) for n in ("GNUmakefile", "makefile", "Makefile") if (root / n).is_file()), "")
    text = re.sub(r"^[ \t]*(?:override[ \t]+)?define\b.*?^[ \t]*endef", "", text, flags=re.M | re.S)
    names = [name for line in re.findall(r"^(?!vpath\b)([^\s:#=$][^:=#\n]*)::?(?!=|:=)", text, re.M) for name in line.split()]
    return [name for name in dict.fromkeys(names) if re.fullmatch(r"[A-Za-z0-9][\w.-]*", name)]


def is_ci_check(command: str, name: str) -> bool:
    return len(command) <= 120 and re.fullmatch(CI_RUNNER + CI_CHECKS[name], command) is not None


def ci_commands(root: Path) -> list[tuple[str, bool]]:
    """(command, may be used as a check) for each `run:` line of the GitHub Actions workflows.

    A command may be used only when its whole step is checks and installs in the repository root: another line
    could change the folder, or put the command in a container, on another machine or behind a condition.

    ponytail: line-based, because the standard library has no YAML parser; other CI systems are not read.
    """
    found: dict[str, bool] = {}
    for path in sorted((root / ".github/workflows").glob("*.y*ml")):
        text = read_text(path)
        lines = text.splitlines()
        end = 0  # of the last block: a `run:` inside one is text, not a step
        for i, line in enumerate(lines):
            m = re.match(r"(\s*(?:-\s+)?)run:\s*(.*)$", line)
            if not m or i < end:
                continue
            script = m.group(2).strip()
            block = []
            for following in lines[i + 1:]:
                if following.strip() and len(following) - len(following.lstrip()) <= len(m.group(1)):
                    break
                block.append(following.strip())
            end = i + 1 + len(block)
            if script[:1] in ("|", ">"):
                script = (" " if script[0] == ">" else "\n").join(block).strip()
            elif any(block):  # a plain value continued on the next lines
                script = " ".join([script, *block]).strip()
            elif len(script) > 1 and script[0] == script[-1] and script[0] in "'\"":
                script = script[1:-1]
            script = re.sub(r"[ \t]*\\\n", " ", script)
            commands, heredoc = [], None
            for command in map(str.strip, script.split("\n")):
                if heredoc:  # file content, not commands
                    heredoc = None if command == heredoc else heredoc
                elif command and not command.startswith("#"):
                    commands.append(command)
                    opened = re.search(r"(?<!<)<<(?!<)-?\s*['\"]?([\w-]+)", command)
                    heredoc = opened.group(1) if opened else None
            checks = {c for c in commands if any(is_ci_check(c, name) for name in CI_CHECKS)}
            usable = "working-directory" not in text and all(c in checks or re.fullmatch(CI_SETUP, c) for c in commands)
            for command in commands:
                if command in checks or not (SHELL_SYNTAX.match(command) or CI_SECRET.search(command)):
                    found[command] = found.get(command, False) or usable
    return list(found.items())


def fill_commands(commands: dict, known_stack: bool, targets: list[str], ci: list[tuple[str, bool]]) -> None:
    """Take checks the stack's own files do not define from the Makefile, then from CI. Nothing is invented."""
    for name in VERIFY_ORDER:
        if commands.get(name):
            continue
        # `make build` often builds a container image, so it only counts when there is no other manifest.
        target = next((t for t in MAKE_CHECKS[name] if t in targets), None) if name != "build" or not known_stack else None
        in_ci = [c for c, usable in ci if usable and name in CI_CHECKS and is_ci_check(c, name)]
        # Several candidates (unit and smoke tests, say): do not guess, the user picks from signals.ciCommands.
        commands[name] = f"make {target}" if target else in_ci[0] if len(in_ci) == 1 else None


def find_formatters(root: Path, format_check: str | None) -> list[str]:
    deps = node_deps(read_json(root / "package.json"))
    found = [name for name, dep, config in (("prettier", "prettier", ".prettierrc*"), ("biome", "@biomejs/biome", "biome.json*"))
             if dep in deps or any(root.glob(config))]
    return found + [name for name in ("ruff", "black", "gofmt", "cargo fmt") if name in (format_check or "")]


RUFF_FORMAT = re.compile(r"ruff-format|\[(?:tool\.ruff\.)?format|\bruff format --check(?: \.)?$", re.M)
NODE_FORMAT = re.compile(r"(?:npx )?(?:(prettier) (?:(?:--check|-c) \.|\. (?:--check|-c))|(biome) (?:format|check|ci)(?: \.)?)")


def format_file(root: Path, format_check: str, ci: list[str]) -> dict | None:
    """The format hook's command, or None. The hook rewrites the whole edited file, so it needs a project that checks
    the format of everything, with nothing but the tool's own config: no other flags or folders."""
    python = re.fullmatch(r"((?:(?:uv|poetry|pdm|pipenv) run |python3? -m )?(ruff format|black)) --check(?: \.)?", format_check)
    if python and python[2] == "black":
        # Black formats a file named on the command line even when the config excludes it.
        return None if "exclude" in read_text(root / "pyproject.toml") else {"run": f"{python[1]} {{file}}", "extensions": [".py"]}
    if python:
        # The inspector suggests this check for every project with Ruff; many only lint with it.
        files = ("pyproject.toml", "ruff.toml", ".ruff.toml", ".pre-commit-config.yaml")
        used = RUFF_FORMAT.search("\n".join([read_text(root / name) for name in files] + ci))
        return {"run": f"{python[1]} --force-exclude {{file}}", "extensions": [".py"]} if used else None
    if "gofmt -l ." in format_check:
        return {"run": "gofmt -w {file}", "extensions": [".go"]}
    pkg = read_json(root / "package.json")
    if not format_check.startswith("make "):  # `npm run format:check`: look at the script itself
        format_check = str((pkg.get("scripts") or {}).get(format_check.split(" ")[-1], format_check))
    node = NODE_FORMAT.fullmatch(format_check)
    if node and ("prettier" if node[1] else "@biomejs/biome") in node_deps(pkg):
        tool = "prettier --write" if node[1] else "biome format --write"
        return {"run": f"npx --no-install {tool} {{file}}", "extensions": [".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"]}
    return None


def walk_signals(root: Path) -> tuple[list[str], list[str], list[str]]:
    """Paths of the generated folders, `.env*` files and migration folders."""
    generated, env_files, migrations = [], [], []
    for folder, dirs, files in os.walk(root):
        here = Path(folder)
        # `vendor` deeper in the tree can be a feature (suppliers) unless a package manager works there.
        third_party = here == root or not {"go.mod", "composer.json", "Gemfile"}.isdisjoint(files)
        skipped = [d for d in dirs if d in GENERATED_DIRS and (d != "vendor" or third_party)
                   or (here / d / "pyvenv.cfg").is_file()]
        generated += [rel(here / d, root) for d in skipped]
        migrations += [rel(here / d, root) for d in dirs if d in MIGRATION_DIRS]
        env_files += [rel(here / f, root) for f in files if f == ".env" or f.startswith(".env.")]
        deep = len(here.relative_to(root).parts) >= SIGNAL_DEPTH
        # .claude can hold worktrees: whole copies of the repository
        dirs[:] = [] if deep else [d for d in dirs if d not in skipped and d not in (IGNORED_DIRS - GENERATED_DIRS - {"env"}) | {".claude"}]
    return sorted(generated), sorted(env_files), sorted(migrations)


def find_signals(root: Path, commands: dict, targets: list[str], ci: list[tuple[str, bool]]) -> dict:
    generated, env_files, migrations = walk_signals(root)
    lists = {
        "generatedDirs": generated, "envFiles": env_files, "migrations": migrations,
        "ciCommands": [c for c, _ in ci], "makeTargets": targets,
        "formatters": find_formatters(root, commands["format-check"]),
    }
    return {**{key: [v if len(v) <= 120 else v[:119] + "…" for v in values[:SIGNAL_LIMIT]] for key, values in lists.items()},
            "truncated": [key for key, values in lists.items() if len(values) > SIGNAL_LIMIT]}


RULES_FILE = ".claude/rules/slash-scaffold.md"  # same as in render_harness.py

# What Claude Code does not treat as an import: fenced blocks, HTML comments and code spans.
NOT_IMPORTS = re.compile(r"(?ms)^ {0,3}(```|~~~).*?^ {0,3}\1|<!--.*?-->|(`+)(?!`).*?(?<!`)\2(?!`)")


def hidden_agents_md(root: Path) -> tuple[Path | None, list[str]]:
    """(file, names): the CLAUDE.md that makes Claude Code skip this project's AGENTS.md files, and those it skips."""
    def claude_files(folder: Path) -> list[Path]:
        paths = [folder / "CLAUDE.md", folder / ".claude/CLAUDE.md"]
        # The user's own ~/.claude/CLAUDE.md hides nothing; CLAUDE.local.md matters when there is no other.
        found = [path for path in paths if path.is_file() and path != Path.home() / ".claude/CLAUDE.md"]
        return found or [path for path in [folder / "CLAUDE.local.md"] if path.is_file()]

    hiding = claude_files(root) or [path for folder in root.parents for path in claude_files(folder)]
    if not hiding:
        return None, []

    def includes(path: Path, agents: Path) -> bool:
        refs = re.findall(r"(?:^|\s)@([^\s`\0]*AGENTS\.md)(?!\S)", NOT_IMPORTS.sub(" ", read_text(path)))
        return (path.resolve() == agents.resolve()  # one is a symlink to the other
                or os.path.normpath(agents) in [os.path.normpath(path.parent / ref) for ref in refs])

    return hiding[0], [name for name in ("AGENTS.md", ".claude/AGENTS.md") if (root / name).is_file()
                       and not any(includes(path, root / name) for path in [*hiding, root / RULES_FILE])]


def git(root: Path, *args: str) -> tuple[int, str]:
    """(exit code, output); a code other than 0 or 1 also without git or outside a repository."""
    if not shutil.which("git"):
        return 127, ""
    done = subprocess.run(["git", *args], cwd=root, capture_output=True)
    return done.returncode, done.stdout.decode("utf-8", errors="replace").strip()


def is_ignored(root: Path, path: str) -> bool:
    # One call per path: with --stdin, a single file in a submodule stops the whole list.
    return git(root, "check-ignore", "-q", "--", path)[0] == 0


def git_facts(root: Path) -> dict:
    """What depends on git: the committed generated folders, the ignored env files, and warnings."""
    code, prefix = git(root, "rev-parse", "--show-prefix")
    if code != 0:
        broken = shutil.which("git") and any((path / ".git").exists() for path in (root, *root.parents))
        return {"protectedPaths": [], "worktreeInclude": [], "warnings": [
            "Git cannot read this repository, so committed generated folders and ignored .env files were not detected. "
            "`git status` shows why."] if broken else []}
    generated, env_files, _ = walk_signals(root)
    committed = [path for path in generated if path.split("/")[-1] in COMMITTED_DIRS and git(root, "--literal-pathspecs", "ls-files", "--", path)[1]]
    ignored = [path for path in env_files if not path.endswith(ENV_TEMPLATES) and is_ignored(root, path)]
    include = ["/" + (prefix + path).replace("[", "[[]") for path in ignored]
    warnings = []
    if include and prefix:  # Claude Code reads .worktreeinclude only in the top folder of the repository
        warnings.append("New Claude Code worktrees start without the ignored .env files. Suggest adding these lines to "
                        f".worktreeinclude in the top folder of the git repository: {' '.join(include)}")
    return {"protectedPaths": [path.replace("[", "[[]") + "/*" for path in committed],
            # An existing .worktreeinclude is the user's own list.
            "worktreeInclude": [] if prefix or (root / ".worktreeinclude").exists() else include, "warnings": warnings}


def find_warnings(root: Path) -> list[str]:
    hiding, names = hidden_agents_md(root)
    # A CLAUDE.md above the project belongs to something bigger: the import goes in our own rules file.
    target = hiding if hiding and root in hiding.parents else root / RULES_FILE
    warnings = [f"{Path(os.path.relpath(hiding, root)).as_posix()} exists, so Claude Code does not read {name}. Suggest "
                f"adding the line `@{Path(os.path.relpath(root / name, target.parent)).as_posix()}` to {rel(target, root)}."
                for name in names]
    if is_ignored(root, RULES_FILE):
        warnings.append("Git ignores .claude/, so teammates and fresh clones do not get the rules, settings and hooks "
                        "there. Suggest ignoring only .claude/settings.local.json.")
    return warnings


def detect_architecture(root: Path) -> dict:
    src = source_root(root)
    names: set[str] = set()
    for path in [src, *(p for p in src.iterdir() if p.is_dir() and p.name not in IGNORED_DIRS)]:
        if path.is_dir():
            names |= {p.name.lower() for p in path.iterdir() if p.is_dir()}
    modular = sorted(names & MODULAR_DIRS)
    layered = sorted(names & LAYERED_DIRS)
    if modular:
        return {"guess": "modular-monolith", "evidence": [f"folder '{n}'" for n in modular], "sourceRoot": rel(src, root)}
    if len(layered) >= 2:
        return {"guess": "layered", "evidence": [f"folder '{n}'" for n in layered], "sourceRoot": rel(src, root)}
    return {"guess": "unknown", "evidence": [], "sourceRoot": rel(src, root)}


def rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix() or "."


def inspect(root: Path) -> dict:
    stack = detect_stack(root)
    commands = stack.pop("commands")
    targets, ci = make_targets(root), ci_commands(root)
    fill_commands(commands, stack["id"] is not None, targets, ci)
    verify = [{"name": name, "run": commands[name]} for name in VERIFY_ORDER if commands.get(name)]
    facts = git_facts(root)
    return {
        "mode": detect_mode(root),
        "stack": {k: stack[k] for k in ("id", "name", "language", "blueprint", "frameworkVersion", "notes")},
        "packageManager": stack["packageManager"],
        "commands": commands,
        "verify": verify,
        "signals": find_signals(root, commands, targets, ci),
        "devUrl": stack.get("devUrl", ""),
        "architecture": detect_architecture(root),
        "protectedPaths": facts["protectedPaths"],
        "worktreeInclude": facts["worktreeInclude"],
        "github": bool(re.search(r"[@/.]github\.com[:/]", git(root, "remote", "-v")[1])),
        "warnings": find_warnings(root) + facts["warnings"],
        "harnessFiles": [p for p in HARNESS_CANDIDATES if (root / p).exists()],
        "tools": {
            "git": tool_version(["git", "--version"]),
            "node": tool_version(["node", "--version"]),
            "npm": tool_version(["npm", "--version"]),
            "pnpm": tool_version(["pnpm", "--version"]),
            "python3": tool_version(["python3", "--version"]),
            "uv": tool_version(["uv", "--version"]),
            "docker": tool_version(["docker", "--version"]),
        },
    }


# ---------------------------------------------------------------- retrofit harness.json

ARCH_TEXT = {
    "modular-monolith": {
        "name": "Modular monolith (detected)",
        "units": "modules",
        "rules": [
            "Each feature lives in its own module folder with everything it needs.",
            "Modules talk to each other only through a module's public entry point, never through its internals.",
            "Shared code never imports from feature modules.",
        ],
        "addFeature": "Create a new module folder next to the existing ones and copy the structure of the most complete existing module, including its tests.",
    },
    "layered": {
        "name": "Layered (detected)",
        "units": "layers",
        "rules": [
            "Requests flow from the HTTP/UI layer to services to data access; lower layers never import upper ones.",
            "Business rules live in services, not in routes, controllers or components.",
            "Only the data-access layer talks to the database.",
        ],
        "addFeature": "Add one file per layer, following the naming of the existing files in each layer, plus tests.",
    },
    "unknown": {
        "name": "Existing layout",
        "units": "areas",
        "rules": [
            "Follow the structure and naming of the surrounding code; do not introduce a new layout without agreeing on it first.",
            "Keep business rules out of HTTP handlers and UI components where the code already separates them.",
        ],
        "addFeature": "Find the most similar existing feature and follow its structure, naming and tests.",
    },
}

GENERIC_GOTCHAS = [
    "Match the style, naming and patterns of the existing code; do not reformat or refactor unrelated files.",
    "Run the definition-of-done checks before calling a change done; if a check already failed before your change, say so instead of hiding it.",
    "Do not add dependencies without saying why and checking the existing ones first.",
]


def emit_harness(report: dict, root: Path, blueprints_dir: Path | None) -> dict:
    stack = report["stack"]
    commands = report["commands"]
    arch_guess = report["architecture"]["guess"]
    text = ARCH_TEXT[arch_guess]
    src = root / report["architecture"]["sourceRoot"]
    unit_dirs = sorted(p for p in src.iterdir() if p.is_dir() and p.name not in IGNORED_DIRS and not p.name.startswith(".")
                       and not is_harness(p, root))
    if arch_guess == "modular-monolith":
        holders = [p for p in unit_dirs if p.name.lower() in MODULAR_DIRS]
        unit_dirs = sorted(q for h in holders for q in h.iterdir() if q.is_dir()) or unit_dirs
    unit_list = [{"name": p.name, "paths": [rel(p, root) + "/"]} for p in unit_dirs[:12]] or [
        {"name": "everything", "paths": ["./"]}
    ]

    gotchas = list(GENERIC_GOTCHAS)
    if stack["blueprint"] and blueprints_dir and not stack["notes"]:
        bp = read_json(blueprints_dir / stack["blueprint"] / "harness.json")
        # A blueprint whose gotchas describe its own template lists the portable ones separately.
        gotchas = bp.get("retrofitGotchas", bp.get("gotchas", [])) + gotchas[:1]

    named = [
        ("install", "Install dependencies"),
        ("dev", "Start the dev server"),
    ]
    stack_label = " ".join(x for x in [stack["name"], f"({stack['language']})" if stack["language"] else ""] if x)
    return {
        "stackName": stack_label or "Existing project",
        "devUrl": report["devUrl"],
        "healthPath": "",
        "extraUrls": {},
        "commands": [{"name": n, "run": commands[n], "purpose": p} for n, p in named if commands.get(n)],
        "verify": report["verify"],
        "allow": ["Bash(git status)", "Bash(git diff *)", "Bash(git log *)"],
        "ask": ["Bash(git push *)"],
        # A bare name matches at any depth; `!` reopens the templates and has to come last.
        "deny": ["Read(.env)", "Read(.env.*)", *(f"Read(!.env{suffix})" for suffix in ENV_TEMPLATES)],
        "secretFiles": [],
        "formatFile": format_file(root, commands["format-check"] or "", report["signals"]["ciCommands"]),
        "protectedPaths": report["protectedPaths"],
        "worktreeInclude": report["worktreeInclude"],
        "mcpIgnored": is_ignored(root, ".mcp.json"),
        "database": {"existing": "Use the project's existing database setup and configuration."},
        "schemaChange": "Follow the migration approach already used in this repository; never change a production database by hand.",
        "testing": "Follow the existing test layout and tools. Every behaviour change needs a test that fails without it.",
        "gotchas": gotchas,
        "architectures": {
            "existing": {
                "name": text["name"],
                "tree": tree(root),
                "rules": text["rules"],
                "addFeature": text["addFeature"],
                "units": text["units"],
                "unitList": unit_list,
                "diagram": "flowchart LR\n  user([User or client]) --> app[" + (stack["name"] or "Application") + "]\n  app --> data[(Data)]",
            }
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", nargs="?", default=".", type=Path)
    parser.add_argument("--emit-harness", type=Path, help="write a harness.json for the existing project here")
    parser.add_argument("--blueprints-dir", type=Path, default=Path(__file__).resolve().parent.parent / "blueprints")
    args = parser.parse_args(argv)

    root = args.project.resolve()
    report = inspect(root)
    if args.emit_harness:
        if not report["verify"]:
            report["warnings"].append("No lint, test or build commands found: the definition of done will be empty. "
                                      "Suggest adding them before relying on /check.")
        args.emit_harness.parent.mkdir(parents=True, exist_ok=True)
        args.emit_harness.write_text(json.dumps(emit_harness(report, root, args.blueprints_dir), indent=2) + "\n",
                                     encoding="utf-8")
    json.dump(report, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
