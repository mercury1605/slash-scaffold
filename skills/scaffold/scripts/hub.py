#!/usr/bin/env python3
"""Create a context hub, or register a service repository in one (experimental layout).

Standard library only, Python 3.9+. Used by /scaffold in hub mode and with `hub=<path>`.

    # /scaffold hub, run in the parent folder that will hold the hub and the service repositories
    python3 hub.py init --name shop --out hub

    # /scaffold hub=../hub, run in a service repository that sits next to the hub
    python3 hub.py register --hub ../hub --role api [--url <git url>] [--branch main] \
        [--service-dir .] [--claude-md CLAUDE.md]

init copies ../harness/hub/** into --out (never overwriting: an existing file gets a
<file>.scaffold-proposed sibling), then runs the hub's scripts/setup.py --no-git to write the parent
CLAUDE.md. register adds the service (named after its folder) to workspace.json, writes
knowledge/services/<name>.md from the hub's template if it is missing, appends one import line to the
--claude-md file (only pass a file this run created), and regenerates the parent CLAUDE.md. It only adds:
an existing entry or file is never changed. Both print one JSON object with what they wrote.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from render_harness import write, write_lf

HUB_TEMPLATES = Path(__file__).resolve().parent.parent / "harness" / "hub"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")  # same rule as the hub's setup.py


def run_setup(hub: Path) -> None:
    done = subprocess.run([sys.executable, str(hub / "scripts/setup.py"), "--no-git"], capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"setup.py --no-git failed: {(done.stderr or done.stdout).strip()}")


def init(name: str, out: Path) -> dict:
    if not NAME_RE.match(name):
        raise SystemExit(f"project name {name!r} must be kebab-case")
    result: dict[str, list[str]] = {"created": [], "proposed": []}
    for src in sorted(p for p in HUB_TEMPLATES.rglob("*") if p.is_file()):
        rel = src.relative_to(HUB_TEMPLATES).as_posix()
        text = src.read_text(encoding="utf-8")
        if src.suffix != ".py":  # setup.py fills placeholders itself, so its own must stay
            text = text.replace("{{PROJECT_NAME}}", name)
        target = out / rel
        if target.exists() and target.read_text(encoding="utf-8") == text:
            continue  # running init again on an unchanged hub proposes nothing
        write(out, rel, text, result)
    run_setup(out)
    return result


def register(hub: Path, role: str, url: str, branch: str, service_dir: Path, claude_md: Path | None) -> dict:
    hub, service_dir = hub.resolve(), service_dir.resolve()
    name = service_dir.name
    if not (hub / "workspace.json").is_file():
        raise SystemExit(f"{hub} is not a context hub (no workspace.json); create it with /scaffold hub")
    if service_dir.parent != hub.parent:
        raise SystemExit(f"the service folder must sit next to the hub, in {hub.parent}")
    if not NAME_RE.match(name) or name == hub.name:
        raise SystemExit(f"folder name {name!r} cannot be a repository name in workspace.json (use kebab-case)")
    if not re.match(r"^[a-z][a-z-]*$", role):
        raise SystemExit(f"role {role!r} must be a lowercase word such as api or web")
    workspace = json.loads((hub / "workspace.json").read_text(encoding="utf-8"))
    result: dict = {"service": name, "created": [], "updated": []}
    existing = next((r for r in workspace["repos"] if r.get("name") == name), None)
    if existing and existing.get("role") != role:
        raise SystemExit(f"{name} is already registered with role {existing.get('role')!r}")
    if not existing:
        workspace["repos"].append({"name": name, "url": url, "branch": branch, "role": role, "calls": []})
        write_lf(hub / "workspace.json", json.dumps(workspace, indent=2) + "\n")
        result["updated"].append("workspace.json")
    service_md = hub / "knowledge/services" / f"{name}.md"
    if not service_md.exists():
        template = (hub / "templates/service.md").read_text(encoding="utf-8")
        service_md.parent.mkdir(parents=True, exist_ok=True)
        write_lf(service_md, template.replace("{{SERVICE}}", name).replace("{{ROLE}}", role))
        result["created"].append(f"knowledge/services/{name}.md")
    if claude_md:
        line = "@" + Path(os.path.relpath(service_md, claude_md.resolve().parent)).as_posix()
        text = claude_md.read_text(encoding="utf-8")
        if line not in text.split():
            note = "## Shared context\n\nThis service's page in the context hub (approve the import when asked):\n\n"
            write_lf(claude_md, text.rstrip("\n") + f"\n\n{note}{line}\n")
            result["updated"].append(claude_md.name)
    run_setup(hub)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p_init = sub.add_parser("init", help="create a hub")
    p_init.add_argument("--name", required=True)
    p_init.add_argument("--out", type=Path, required=True)
    p_reg = sub.add_parser("register", help="add a service repository to a hub")
    p_reg.add_argument("--hub", type=Path, required=True)
    p_reg.add_argument("--role", required=True)
    p_reg.add_argument("--url", default="")
    p_reg.add_argument("--branch", default="main")
    p_reg.add_argument("--service-dir", type=Path, default=Path("."))
    p_reg.add_argument("--claude-md", type=Path)
    args = parser.parse_args(argv)
    if args.command == "init":
        result = init(args.name, args.out)
    else:
        result = register(args.hub, args.role, args.url, args.branch, args.service_dir, args.claude_md)
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
