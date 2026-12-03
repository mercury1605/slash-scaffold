"""Structural checks for a rendered harness. Run with: uv run --with pyyaml python scripts/check_harness.py <project>

In a retrofit, files that already existed were written as `<file>.scaffold-proposed`; those are
checked in place of the originals.

Checks: no template markers left, SKILL.md frontmatter is valid YAML with name and description,
.claude/settings.json is valid and pre-approves every verify command, and every command that
/verify runs is also listed in CLAUDE.md.
"""

import json
import re
import sys
from pathlib import Path

import yaml

root = Path(sys.argv[1])
errors: list[str] = []


def resolve(rel: str) -> Path:
    """The file the harness wrote: the proposal when the project already had its own."""
    proposed = root / (rel + ".scaffold-proposed")
    return proposed if proposed.exists() else root / rel


harness_files = [resolve("CLAUDE.md"), *root.glob(".claude/**/*"), *root.glob("docs/*.md"),
                 *root.glob("specs/*.md"), *root.glob(".github/**/*.md")]

for f in (p for p in harness_files if p.is_file()):
    text = f.read_text(encoding="utf-8")
    if re.search(r"\{\{[A-Z_]+\}\}|<!-- (if:\w+|endif) -->", text):
        errors.append(f"{f}: template marker left")

claude_md = resolve("CLAUDE.md").read_text(encoding="utf-8")

for skill in root.glob(".claude/skills/*/SKILL.md"):
    text = skill.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        errors.append(f"{skill}: missing frontmatter")
        continue
    meta = yaml.safe_load(m.group(1))
    for key in ("name", "description"):
        if not isinstance(meta.get(key), str) or not meta[key]:
            errors.append(f"{skill}: frontmatter needs a string {key!r}")
    if meta.get("name") != skill.parent.name:
        errors.append(f"{skill}: name {meta.get('name')!r} != folder {skill.parent.name!r}")
    if skill.parent.name == "verify":
        tools = meta.get("allowed-tools") or []
        settings = json.loads(resolve(".claude/settings.json").read_text(encoding="utf-8"))
        allow = settings["permissions"]["allow"]
        for tool in tools:
            cmd = re.fullmatch(r"Bash\((.*)\)", tool)
            if not cmd:
                errors.append(f"{skill}: unexpected allowed tool {tool!r}")
                continue
            if tool not in allow:
                errors.append(f"settings.json does not pre-approve {tool}")
            if f"`{cmd.group(1)}`" not in claude_md:
                errors.append(f"CLAUDE.md does not list the verify command `{cmd.group(1)}`")

if errors:
    print("\n".join(errors))
    sys.exit(1)
print(f"harness ok: {root}")
