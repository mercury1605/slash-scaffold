"""Structural checks for a rendered harness. Run with: uv run --with pyyaml python scripts/check_harness.py <project>

In a retrofit, files that already existed were written as `<file>.scaffold-proposed`; those are
checked in place of the originals.

Checks: no template markers left, agents and hooks are well formed (hook scripts compile and block or
allow sample edits correctly, settings.json only points at hook scripts that exist), the
instructions file (CLAUDE.md, or .claude/rules/slash-scaffold.md in an existing project) stays short, a
full harness has its intent skill and files, SKILL.md frontmatter is valid YAML with name and description,
.claude/settings.json is valid and pre-approves every verify command, and every command that
/verify runs is also listed there.

Hook config lint (warnings only, the exit code is unchanged): settings.json parses, hook events are
known Claude Code events, there are no `prompt` or `agent` hooks, safety hooks have a `timeout`,
commands use no `jq` or bash-only syntax, and the number of hooks stays small. The event list and
docs links are in docs/claude-code-paths.md.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

root = Path(sys.argv[1])
errors: list[str] = []
warnings: list[str] = []


def resolve(rel: str) -> Path:
    """The file the harness wrote: the proposal when the project already had its own."""
    proposed = root / (rel + ".scaffold-proposed")
    return proposed if proposed.exists() else root / rel


MAX_CLAUDE_MD_LINES = 150  # the playbook's rule: keep it under a page; stale lines cost context

harness_files = [resolve("CLAUDE.md"), *root.glob(".claude/**/*"), *root.glob("docs/*.md"),
                 *root.glob("specs/*.md"), *root.glob("intent/*.md"), resolve("REVIEW.md"),
                 *root.glob(".github/**/*.md")]

for f in (p for p in harness_files if p.is_file()):
    text = f.read_text(encoding="utf-8")
    if re.search(r"\{\{[A-Z_]+\}\}|<!-- (if:\w+|endif) -->", text):
        errors.append(f"{f}: template marker left")

rules_file = resolve(".claude/rules/slash-scaffold.md")
instructions = rules_file if rules_file.exists() else resolve("CLAUDE.md")
claude_md = instructions.read_text(encoding="utf-8")
if len(claude_md.splitlines()) > MAX_CLAUDE_MD_LINES:
    errors.append(f"{instructions.name} is {len(claude_md.splitlines())} lines; keep it under {MAX_CLAUDE_MD_LINES}")

for agent in root.glob(".claude/agents/*.md"):
    m = re.match(r"^---\n(.*?)\n---\n", agent.read_text(encoding="utf-8"), re.S)
    meta = yaml.safe_load(m.group(1)) if m else None
    if not isinstance(meta, dict):
        errors.append(f"{agent}: missing frontmatter")
        continue
    for key in ("name", "description", "tools"):
        if not isinstance(meta.get(key), str) or not meta[key]:
            errors.append(f"{agent}: frontmatter needs a string {key!r}")
    if meta.get("name") != agent.name.removesuffix(".md").removesuffix(".scaffold-proposed"):
        errors.append(f"{agent}: name {meta.get('name')!r} does not match the file name")

if (root / "intent").exists() and not (root / ".claude/skills/capture-intent/SKILL.md").exists():
    errors.append("intent/ exists but .claude/skills/capture-intent/SKILL.md is missing")


def run_hook(script: str, file_path: str) -> int:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(root)}
    payload = json.dumps({"tool_input": {"file_path": file_path}})
    return subprocess.run([sys.executable, str(resolve(script)), ], input=payload, text=True,
                          capture_output=True, env=env, cwd=root).returncode


# Keep in step with docs/claude-code-paths.md (from https://code.claude.com/docs/en/hooks).
HOOK_EVENTS = {
    "SessionStart", "Setup", "UserPromptSubmit", "UserPromptExpansion", "PreSkillShellCommand", "PreToolUse",
    "PermissionRequest", "PermissionDenied", "PostToolUse", "PostToolUseFailure", "PostToolBatch", "Notification",
    "MessageDisplay", "SubagentStart", "SubagentStop", "TaskCreated", "TaskCompleted", "Stop", "StopFailure",
    "Interrupt", "TeammateIdle", "InstructionsLoaded", "ConfigChange", "CwdChanged", "DirectoryAdded",
    "FileChanged", "WorktreeCreate", "WorktreeRemove", "PreCompact", "PostCompact", "PreModelSwitch",
    "PostModelSwitch", "Elicitation", "ElicitationResult", "SessionEnd",
}
# They block, so cap their run time.
SAFETY_HOOKS = ("protect_paths.py", "block_deploy.py", "guard_harness.py", "guard_reviewer_bash.py")
MAX_HOOKS = 10
BASHISM = re.compile(r"\bjq\b|\[\[|<<<|&>|\bsource\s|\bfunction\s+\w")


def lint_hooks(hooks: object) -> None:
    if not isinstance(hooks, dict):
        warnings.append("settings.json: hooks must be an object of event names")
        return
    count = 0
    for event, groups in hooks.items():
        if event not in HOOK_EVENTS:
            warnings.append(f"settings.json: unknown hook event {event!r}")
        for group in groups if isinstance(groups, list) else []:
            for hook in group.get("hooks", []) if isinstance(group, dict) else []:
                count += 1
                command = str(hook.get("command", ""))
                m = re.search(r"\$CLAUDE_PROJECT_DIR/(\S+?\.py)", command)
                label = m.group(1) if m else command[:60]
                if hook.get("type") in ("prompt", "agent"):
                    warnings.append(f"settings.json: {event} has a {hook['type']!r} hook; use command hooks")
                if any(name in command for name in SAFETY_HOOKS) and "timeout" not in hook:
                    warnings.append(f"settings.json: {event} safety hook has no timeout: {label}")
                if BASHISM.search(command):
                    warnings.append(f"settings.json: {event} hook uses jq or bash-only syntax: {label}")
                if m and not resolve(m.group(1)).exists():
                    errors.append(f"settings.json hook points at a missing script: {m.group(1)}")
    if count > MAX_HOOKS:
        warnings.append(f"settings.json: {count} hooks; keep it at {MAX_HOOKS} or fewer, each one slows every session")


settings_path = resolve(".claude/settings.json")
settings: dict = {}
if settings_path.exists():
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
        lint_hooks(settings.get("hooks", {}))
    except (ValueError, AttributeError) as exc:
        settings = {}
        warnings.append(f"settings.json is not a valid JSON object: {exc}")
if (root / ".claude/hooks/protect_paths.py").exists() or (root / ".claude/hooks/protect_paths.py.scaffold-proposed").exists():
    for script in sorted(root.glob(".claude/hooks/*.py*")):
        try:
            compile(script.read_text(encoding="utf-8"), str(script), "exec")
        except SyntaxError as exc:
            errors.append(f"{script}: {exc}")
    metrics = resolve(".claude/scripts/git_metrics.py")
    if metrics.exists():
        if subprocess.run([sys.executable, str(metrics), "--json"], cwd=root, capture_output=True).returncode != 0:
            errors.append("git_metrics.py fails")
    if run_hook(".claude/hooks/protect_paths.py", ".env") != 2:
        errors.append("protect_paths hook does not block editing .env")
    if run_hook(".claude/hooks/protect_paths.py", ".env.example") != 0:
        errors.append("protect_paths hook blocks editing .env.example")
    if run_hook(".claude/hooks/protect_paths.py", "README.md") != 0:
        errors.append("protect_paths hook blocks an ordinary file")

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
        allow = (settings.get("permissions") or {}).get("allow", [])
        for tool in tools:
            cmd = re.fullmatch(r"Bash\((.*)\)", tool)
            if not cmd:
                errors.append(f"{skill}: unexpected allowed tool {tool!r}")
                continue
            if tool not in allow:
                errors.append(f"settings.json does not pre-approve {tool}")
            if f"`{cmd.group(1)}`" not in claude_md:
                errors.append(f"{instructions.name} does not list the verify command `{cmd.group(1)}`")

for warning in warnings:
    print(f"warning: {warning}")
if errors:
    print("\n".join(errors))
    sys.exit(1)
print(f"harness ok: {root}")
