#!/usr/bin/env python3
"""Silent inspection for /scaffold (Step 0). Read-only: never writes inside the project.

    python3 inspect_project.py [<project-dir>] [--emit-harness <path>] [--blueprints-dir <dir>]

Prints one JSON object describing the folder:

  mode            greenfield | retrofit | already-scaffolded
  stack           detected stack: id, name, language, blueprint (matching blueprint id or null),
                  frameworkVersion, notes
  packageManager  npm | pnpm | yarn | bun | uv | poetry | pip | go | cargo | maven | gradle | null
  commands        {dev, install, format-check, lint, typecheck, test, build}: commands that already
                  exist in the project (from package.json scripts, pyproject tools, ...), or null
  verify          ordered list of {name, run} built from those commands
  architecture    {guess: modular-monolith | layered | unknown, evidence: [...]}
  harnessFiles    existing AI/team files (CLAUDE.md, AGENTS.md, .claude/settings.json, ...)
  tools           versions of git, node, npm, pnpm, python3, uv, docker (null when missing)
  tree            the top two levels of the project, without dependency and build folders and harness files

With --emit-harness, also writes a harness.json (same format as blueprints/<id>/harness.json) for
the existing project, so render_harness.py can generate a retrofit harness whose commands are the
project's real commands. Standard library only, Python 3.9+.
"""

from __future__ import annotations

import argparse
import json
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
    "CLAUDE.md", "AGENTS.md", ".claude/settings.json", ".claude/settings.local.json", ".claude/commands",
    ".claude/skills", ".claude/agents", ".claude/hooks", "docs/architecture.md", "specs", "intent", "REVIEW.md", ".github/workflows", ".github/pull_request_template.md",
    ".github/ISSUE_TEMPLATE", "CONTRIBUTING.md", ".cursorrules", ".github/copilot-instructions.md",
]
VERIFY_ORDER = ["format-check", "lint", "typecheck", "test", "build"]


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


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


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
    deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    scripts: dict[str, str] = pkg.get("scripts", {})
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
    req = (root / "requirements.txt").read_text(encoding="utf-8") if (root / "requirements.txt").exists() else ""
    if not pyproject and not req and not (root / "setup.py").exists():
        return None
    toml_text = pyproject["_raw"] if "_raw" in pyproject else json.dumps(pyproject)
    raw = toml_text.lower() + "\n" + req.lower()
    tool = pyproject.get("tool", {}) if "_raw" not in pyproject else {}

    def has(name: str) -> bool:
        return re.search(rf"(^|[\"'\s\[,]){re.escape(name)}([\]\"'\s<>=~!;,\[]|$)", raw, re.M) is not None

    if (root / "uv.lock").exists():
        pm, prefix, install = "uv", "uv run ", "uv sync"
    elif (root / "poetry.lock").exists() or "poetry" in tool:
        pm, prefix, install = "poetry", "poetry run ", "poetry install"
    else:
        pm, prefix, install = "pip", "python -m ", "pip install -r requirements.txt" if req else "pip install -e ."
    uses_ruff = "ruff" in tool or has("ruff")
    uses_mypy = "mypy" in tool or has("mypy")
    uses_pytest = has("pytest") or "pytest" in tool or (root / "tests").is_dir()
    commands = {
        "install": install,
        "dev": None,
        "format-check": f"{prefix}ruff format --check ." if uses_ruff else (f"{prefix}black --check ." if has("black") else None),
        "lint": f"{prefix}ruff check ." if uses_ruff else (f"{prefix}flake8" if has("flake8") else None),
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
    for wrapper, pm, cmds in (
        ("mvnw", "maven", {"test": "./mvnw test", "build": "./mvnw -DskipTests package"}),
        ("gradlew", "gradle", {"test": "./gradlew test", "build": "./gradlew build -x test"}),
    ):
        if (root / wrapper).exists() or (root / ("pom.xml" if pm == "maven" else "build.gradle")).exists() \
                or (pm == "gradle" and (root / "build.gradle.kts").exists()):
            return {"id": "java-" + pm, "name": f"Java ({pm.capitalize()})", "language": "Java", "packageManager": pm,
                    "devUrl": "", "commands": {"install": None, "dev": None, "format-check": None, "lint": None,
                                               "typecheck": None, **cmds}}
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
    verify = [{"name": name, "run": commands[name]} for name in VERIFY_ORDER if commands.get(name)]
    return {
        "mode": detect_mode(root),
        "stack": {k: stack[k] for k in ("id", "name", "language", "blueprint", "frameworkVersion", "notes")},
        "packageManager": stack["packageManager"],
        "commands": commands,
        "verify": verify,
        "devUrl": stack.get("devUrl", ""),
        "architecture": detect_architecture(root),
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
        "tree": tree(root),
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
        "deny": [],
        "secretFiles": [".env", ".env.*"],
        "database": {"existing": "Use the project's existing database setup and configuration."},
        "schemaChange": "Follow the migration approach already used in this repository; never change a production database by hand.",
        "testing": "Follow the existing test layout and tools. Every behaviour change needs a test that fails without it.",
        "gotchas": gotchas,
        "architectures": {
            "existing": {
                "name": text["name"],
                "tree": report["tree"],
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
            report["warnings"] = ["No lint, test or build commands found: the definition of done will be empty. "
                                  "Suggest adding them (quality gates scope) before relying on /verify."]
        args.emit_harness.parent.mkdir(parents=True, exist_ok=True)
        args.emit_harness.write_text(json.dumps(emit_harness(report, root, args.blueprints_dir), indent=2) + "\n",
                                     encoding="utf-8")
    json.dump(report, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
