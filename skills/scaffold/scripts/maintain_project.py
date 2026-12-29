#!/usr/bin/env python3
"""Check or remove the harness that slash-scaffold added (`/scaffold doctor`, `/scaffold remove`).

    python3 maintain_project.py doctor [<project-dir>]
    python3 maintain_project.py remove [<project-dir>] [--apply]

Both read scaffold.lock.json and compare every created file with its recorded hash (LF line endings):

  unchanged   same content as when it was written
  edited      changed since then, by hand or by accepting a proposal
  missing     deleted
  noHash      created by a version that recorded no hash (up to 0.7.0), so nobody can tell

A project that slash-scaffold created itself (mode greenfield, up to 0.7.0) also has its application in
the lock. Only the harness files are looked at there.

doctor is read-only. `problems` holds what does not work: settings that do not parse, a registered hook without
its script, a hook of ours that is not registered, registered under another event or without its safety
fields, and a Claude Code older than claudeCode.minVersion. `suggestions` holds the rest.

remove prints the plan; only --apply deletes. It deletes unchanged files, then the folders this leaves empty, and
the lock file when nothing of ours is left. It never deletes or changes a file that is edited, has no
hash, or is a proposal. `held` lists hook files that a settings file still mentions: a registered hook without its script
blocks every edit, so the user takes the entries in `leftovers` out of the settings first and runs it again.

Prints one JSON object. Standard library only, Python 3.9+.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

import render_harness
import upgrade_project
import write_lock

SETTINGS = ".claude/settings.json"
SETTINGS_FILES = (SETTINGS, ".claude/settings.local.json")
HOOK_CONFIG = ".claude/hooks/config.json"
LOCK = "scaffold.lock.json"
# Script -> the event it belongs to.
EVENTS = {script: event for event, _, script in [
    *render_harness.HOOKS, *render_harness.TEAM_HOOKS, *render_harness.OPTIONAL_HOOKS.values(),
    *render_harness.ROLE_HOOKS.values()]}


def lock_paths(lock: dict, key: str) -> list[str]:
    paths = (lock.get("files") or {}).get(key) or []
    return [rel for rel in paths if isinstance(rel, str)]


def harness_files(lock: dict) -> list[str]:
    """The created files that belong to the harness, not to an application an old version generated."""
    created = lock_paths(lock, "created")
    if lock.get("mode", "greenfield") != "greenfield":
        return created
    parts = [*(render_harness.HARNESS_DIR / part for part in (*render_harness.LEVELS, "team", "review")),
             *(render_harness.TOOLS_DIR / tool for tool in render_harness.TOOLS)]
    shipped = {path.relative_to(part).as_posix() for part in parts for path in part.rglob("*") if path.is_file()}
    return [rel for rel in created if rel.startswith(".claude/") or rel in shipped | {".mcp.json", ".worktreeinclude"}]


def compare(project: Path, lock: dict) -> dict[str, list[str]]:
    recorded = (lock.get("files") or {}).get("hashes") or {}
    created = harness_files(lock)
    current = write_lock.file_hashes(project, created)
    states: dict[str, list[str]] = {"unchanged": [], "edited": [], "missing": [], "noHash": []}
    for rel in created:
        if not (project / rel).is_file():
            state = "missing"
        elif rel not in recorded:
            state = "noHash"
        else:  # a file we cannot read, or outside the project, has no current hash and counts as edited
            state = "unchanged" if current.get(rel) == recorded[rel] else "edited"
        states[state].append(rel)
    return states


def read_settings(project: Path, rel: str) -> dict:
    """{} when there is no such file; ValueError when it is not a JSON object."""
    path = project / rel
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return data


def registered_hooks(settings: dict) -> list[tuple[str, dict, str]]:
    """(event, hook, script) for every hook that runs a script in the project's .claude/hooks/."""
    found = []
    events = settings.get("hooks")
    for event, groups in events.items() if isinstance(events, dict) else []:
        for group in groups if isinstance(groups, list) else []:
            hooks = group.get("hooks") if isinstance(group, dict) else None
            for hook in hooks if isinstance(hooks, list) else []:
                command = str(hook.get("command", "")) if isinstance(hook, dict) else ""
                for script in re.findall(r"CLAUDE_PROJECT_DIR\}?\"?/(\.claude/hooks/[\w./-]+\.py)", command):
                    found.append((event, hook, script))
    return found


def version_tuple(text: str) -> tuple[int, ...]:
    match = re.search(r"\d+(?:\.\d+)+", text)
    return tuple(int(number) for number in match[0].split(".")) if match else ()


def installed_claude() -> str | None:
    claude = shutil.which("claude")
    if not claude:
        return None
    try:
        done = subprocess.run([claude, "--version"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"\d+(?:\.\d+)+", done.stdout)
    return match[0] if match else None


def hook_problems(project: Path, ours: list[str]) -> list[str]:
    problems: list[str] = []
    registered: list[tuple[str, dict, str]] = []
    readable = True
    for rel in SETTINGS_FILES:
        try:
            settings = read_settings(project, rel)
        except (OSError, ValueError) as exc:
            readable = False
            problems.append(f"{rel} cannot be read, so its permissions and hooks do not work: {exc}")
            continue
        registered += registered_hooks(settings)
        if settings.get("disableAllHooks") is True:
            problems.append(f"{rel} sets disableAllHooks, so no hook runs.")
    for script in sorted({script for _, _, script in registered}):
        if not (project / script).is_file():
            problems.append(f"A hook runs {script}, which does not exist: restore the file or remove the hook entry. "
                            "Until then it can block every tool call it matches.")
    mine = [script for script in ours if script in EVENTS and (project / script).is_file()]
    for script in mine:
        try:
            compile((project / script).read_bytes(), script, "exec")
        except (OSError, SyntaxError, ValueError) as exc:
            problems.append(f"{script} does not run: {exc}")
        entries = [(event, hook) for event, hook, name in registered if name == script]
        wrong = sorted({event for event, _ in entries if event != EVENTS[script]})
        if not entries:
            if readable:
                pending = f"{SETTINGS}.scaffold-proposed"
                hint = f"accept {pending}" if (project / pending).exists() else "run /scaffold upgrade for a proposal"
                problems.append(f"{script} is not registered in {SETTINGS}, so it never runs: {hint}, or delete the script.")
        elif len(wrong) == len({event for event, _ in entries}):
            problems.append(f"{script} is registered under {', '.join(wrong)} instead of {EVENTS[script]}, so it does not work.")
        elif script in render_harness.BLOCK_ON_FAILURE and any(
                hook.get("onFailure") != "block" or "timeout" not in hook for _, hook in entries):
            problems.append(f"{script} is registered without `onFailure: \"block\"` or a `timeout`, so a crash lets the call "
                            "through: run /scaffold upgrade for a proposal.")
    if (project / HOOK_CONFIG).is_file():
        try:
            read_settings(project, HOOK_CONFIG)
        except (OSError, ValueError) as exc:
            problems.append(f"{HOOK_CONFIG} cannot be read, so your protected paths are not protected: {exc}")
    return problems


def doctor(project: Path, claude_version: str | None) -> dict:
    lock = upgrade_project.read_lock(project)
    files = compare(project, lock)
    ours = harness_files(lock)
    problems = hook_problems(project, ours)
    suggestions: list[str] = []

    minimum = (lock.get("claudeCode") or {}).get("minVersion")  # not in locks of 0.1.x
    if minimum and claude_version and version_tuple(claude_version) < version_tuple(str(minimum)):
        problems.append(f"Claude Code {claude_version} is older than {minimum}, which the hooks and settings need: update it.")
    elif minimum and not claude_version:
        suggestions.append(f"Could not run `claude --version`; the harness needs Claude Code {minimum} or later.")

    generator = str((lock.get("generator") or {}).get("version", "unknown"))
    plugin = write_lock.plugin_version()
    if version_tuple(generator) < version_tuple(plugin):
        suggestions.append(f"The harness is from {generator} and the plugin is {plugin}: /scaffold upgrade shows what is new.")
    elif version_tuple(generator) > version_tuple(plugin):
        suggestions.append(f"The harness is from {generator}, newer than this plugin ({plugin}): update the plugin.")
    proposals = [rel for rel in lock_paths(lock, "proposed") if (project / rel).is_file()]
    if proposals:
        suggestions.append("Proposals are still waiting: merge what you want, then delete them.")
    return {"generator": generator, "plugin": plugin,
            "claudeCode": {"installed": claude_version, "minVersion": minimum},
            "problems": problems, "suggestions": suggestions,
            "files": {**files, "unchanged": len(files["unchanged"]), "proposals": proposals}}


def leftovers(project: Path, lock: dict, deleted: list[str]) -> dict:
    """What stays in config files that are not ours to change. A rule can be the user's own: we also add the same one."""
    found: dict = {}
    if SETTINGS not in deleted and (project / SETTINGS).is_file():
        try:
            settings = read_settings(project, SETTINGS)
            with tempfile.TemporaryDirectory() as tmp:
                ours = set(lock_paths(lock, "created")) | set(lock_paths(lock, "proposed"))
                out = upgrade_project.plan_render(lock, project, ours, Path(tmp), None, False)["out"]
                fresh = read_settings(out, SETTINGS)
        except (OSError, ValueError, SystemExit) as exc:
            found["warning"] = f"could not compare {SETTINGS} with ours: {exc}"
        else:
            created = set(harness_files(lock))
            hooks = [f"{event}: {script}" for event, _, script in registered_hooks(settings) if script in created]
            rules = settings.get("permissions") if isinstance(settings.get("permissions"), dict) else {}
            same = {f"permissions.{key}": [rule for rule in rules.get(key) or [] if rule in new]
                    for key, new in fresh.get("permissions", {}).items()}
            for key in ("enabledPlugins", "extraKnownMarketplaces"):
                same[key] = [name for name in settings.get(key) or {} if name in fresh.get(key, {})]
            found.update({key: value for key, value in {"hooks": hooks, **same}.items() if value})
    if ".mcp.json" not in deleted and "jira" in (lock["choices"].get("tools") or []):
        recipe = json.loads((render_harness.TOOLS_DIR / "jira/recipe.json").read_text(encoding="utf-8"))
        with contextlib.suppress(OSError, SystemExit):  # the user's own file, in whatever state
            config = render_harness.read_object(project / ".mcp.json", ("mcpServers",))
            if names := render_harness.servers_of(config, recipe["mcp"]["server"]["url"]):
                found["mcpServers"] = names
    return found


def remove(project: Path, apply: bool) -> dict:
    lock = upgrade_project.read_lock(project)
    files = compare(project, lock)
    delete = files["unchanged"]
    text = "".join(upgrade_project.read_loose(project / rel) for rel in SETTINGS_FILES
                   if rel not in delete and (project / rel).is_file())  # as text: broken JSON counts too
    in_use = [rel for rel in harness_files(lock) if re.fullmatch(r"\.claude/hooks/.+\.py", rel)
              and PurePosixPath(rel).name in text and (project / rel).is_file()]
    # A hook that stays, also one the user edited, reads the config.
    held = [rel for rel in delete if rel in in_use or (in_use and rel == HOOK_CONFIG)]
    # Settings first: if a later step fails, no hook is registered without its script.
    delete = sorted((rel for rel in delete if rel not in held), key=lambda rel: (rel != SETTINGS, rel))
    proposals = [rel for rel in lock_paths(lock, "proposed") if (project / rel).is_file()]
    kept = {"edited": files["edited"], "noHash": files["noHash"], "held": held, "proposals": proposals}
    result = {"applied": apply, "deleted" if apply else "delete": delete, **kept,
              "lockDeleted" if apply else "deleteLock": not any(kept.values()),
              "leftovers": leftovers(project, lock, delete), "hub": lock["choices"].get("hub")}
    if apply:
        for rel in delete + ([] if any(kept.values()) else [LOCK]):
            try:
                (project / rel).unlink()
            except OSError as exc:
                raise SystemExit(f"stopped: could not delete {rel} ({exc}). Fix that and run it again; the files "
                                 "before it in the plan are already deleted.") from exc
            for folder in list(PurePosixPath(rel).parents)[:-1]:
                with contextlib.suppress(OSError):  # not empty: something of the user's is in it
                    (project / folder).rmdir()
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("doctor", "remove"):
        command = commands.add_parser(name)
        command.add_argument("project", nargs="?", default=".", type=Path)
    command.add_argument("--apply", action="store_true", help="delete the files; without it only the plan is printed")
    args = parser.parse_args(argv)
    result = remove(args.project, args.apply) if args.command == "remove" else doctor(args.project, installed_claude())
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
