"""Offline tests for `/scaffold upgrade` (upgrade_project.py). Standard library only.

Run: python3 -m unittest discover -s tests -v
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills/scaffold/scripts"
HARNESS_FILE = ROOT / "tests/fixtures/harness.json"
NEW_IN_020 = [".claude/hooks/protect_paths.py", ".claude/hooks/format_on_edit.py", ".claude/hooks/config.json",
              ".claude/agents/verifier.md", "REVIEW.md", "specs/README.md", "specs/_template.md"]


def snapshot(base: Path) -> dict:
    return {p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(base.rglob("*")) if p.is_file()}


def upgrade(project: Path, *args: str) -> dict:
    out = subprocess.run([sys.executable, str(SCRIPTS / "upgrade_project.py"), str(project), *args],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def make_old_project(base: Path, level: str = "standard") -> Path:
    """A project as 0.1.x left it: today's harness minus the 0.2.0 additions, hook-less settings."""
    subprocess.run([sys.executable, str(SCRIPTS / "render_harness.py"), "--harness-file", str(HARNESS_FILE),
                    "--claude-md", "CLAUDE.md", "--skills", "default", "--level", level, "--name", "demo", "--out", str(base)],
                   check=True, capture_output=True, text=True)
    for rel in NEW_IN_020:
        (base / rel).unlink(missing_ok=True)
    settings = json.loads((base / ".claude/settings.json").read_text(encoding="utf-8"))
    settings.pop("hooks")
    (base / ".claude/settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    created = [rel for rel in snapshot(base)]
    lock = {"lockVersion": 1, "generator": {"name": "slash-scaffold", "version": "0.1.1"},
            "generatedAt": "2026-12-03T00:00:00Z", "mode": "greenfield", "project": {"name": "demo"},
            "blueprint": {"id": "fastapi", "version": "1", "status": "stable", "source": "blueprint"},
            "choices": {"stack": "fastapi", "architecture": "layered", "team": "solo", "database": "sqlite",
                        "harness": level, "extras": []},
            "files": {"created": created, "proposed": []}}
    (base / "scaffold.lock.json").write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    return base


class OldReleaseTests(unittest.TestCase):
    """Projects that the released versions really rendered: {path: content} in tests/fixtures/old-projects/."""

    def test_projects_of_old_releases_upgrade(self) -> None:
        for source in sorted((ROOT / "tests/fixtures/old-projects").glob("*.json")):
            with self.subTest(project=source.stem), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp)
                for rel, content in json.loads(source.read_text(encoding="utf-8")).items():
                    (project / rel).parent.mkdir(parents=True, exist_ok=True)
                    (project / rel).write_text(content, encoding="utf-8")
                before = snapshot(project)
                result = upgrade(project)
                self.assertIn(".claude/skills/check/SKILL.md", result["created"])
                self.assertIn(".claude/settings.json.scaffold-proposed", result["proposed"])
                after = snapshot(project)
                self.assertEqual({rel for rel in before if after[rel] != before[rel]}, {"scaffold.lock.json"})
                checks = [re.findall(r"^\d+\. .*", (project / f".claude/skills/{name}/SKILL.md").read_text(encoding="utf-8"), re.M)
                          for name in ("verify", "check")]
                self.assertTrue(checks[0])
                self.assertEqual(checks[0], checks[1])
                again = upgrade(project)
                self.assertEqual((again["created"], again["proposed"]), ([], []))


class UpgradeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = make_old_project(Path(self._tmp.name) / "demo")

    def test_adds_missing_files_and_never_touches_existing_ones(self) -> None:
        (self.project / "CLAUDE.md").write_text("my own notes\n", encoding="utf-8")
        before = snapshot(self.project)
        result = upgrade(self.project)
        for rel in NEW_IN_020:
            self.assertIn(rel, result["created"])
            self.assertTrue((self.project / rel).exists())
        after = snapshot(self.project)
        for rel, digest in before.items():
            if rel not in ("scaffold.lock.json", ".claude/settings.json.scaffold-proposed"):
                self.assertEqual(after[rel], digest, f"{rel} changed")
        self.assertEqual((self.project / "CLAUDE.md").read_text(encoding="utf-8"), "my own notes\n")
        self.assertFalse((self.project / "CLAUDE.md.scaffold-proposed").exists())

    def test_settings_become_a_merged_proposal(self) -> None:
        settings = self.project / ".claude/settings.json"
        data = json.loads(settings.read_text(encoding="utf-8"))
        data["permissions"]["allow"].append("Bash(make mine)")
        settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        original = settings.read_text(encoding="utf-8")
        result = upgrade(self.project)
        self.assertIn(".claude/settings.json.scaffold-proposed", result["proposed"])
        self.assertEqual(settings.read_text(encoding="utf-8"), original)
        proposal = json.loads((self.project / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
        self.assertIn("Bash(make mine)", proposal["permissions"]["allow"])
        self.assertIn("PreToolUse", proposal["hooks"])

    def test_old_python3_hook_commands_are_replaced_not_duplicated(self) -> None:
        settings = self.project / ".claude/settings.json"
        data = json.loads(settings.read_text(encoding="utf-8"))
        data["hooks"] = {"PreToolUse": [{"matcher": "Edit|Write|MultiEdit", "hooks": [
            {"type": "command", "command": 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/protect_paths.py"'},
            {"type": "command", "command": "echo mine"}]}]}
        settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        result = upgrade(self.project)
        self.assertIn(".claude/settings.json.scaffold-proposed", result["proposed"])
        proposal = json.loads((self.project / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
        commands = [h["command"] for g in proposal["hooks"]["PreToolUse"] for h in g["hooks"]]
        self.assertEqual(len([c for c in commands if "protect_paths.py" in c]), 1)
        self.assertFalse(any(c.startswith('python3 "$CLAUDE_PROJECT_DIR') for c in commands))
        self.assertIn("echo mine", commands)

    def test_user_file_that_is_not_in_the_lock_becomes_a_proposal(self) -> None:
        (self.project / "REVIEW.md").write_text("our review rules\n", encoding="utf-8")
        result = upgrade(self.project)
        self.assertIn("REVIEW.md.scaffold-proposed", result["proposed"])
        self.assertEqual((self.project / "REVIEW.md").read_text(encoding="utf-8"), "our review rules\n")

    def test_deleted_files_from_the_lock_are_respected(self) -> None:
        (self.project / "docs/architecture.md").unlink()
        result = upgrade(self.project)
        self.assertIn("docs/architecture.md", result["skipped"])
        self.assertFalse((self.project / "docs/architecture.md").exists())

    def test_lock_is_updated_and_second_run_is_a_no_op(self) -> None:
        upgrade(self.project)
        lock = json.loads((self.project / "scaffold.lock.json").read_text(encoding="utf-8"))
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["generator"]["version"], plugin["version"])
        self.assertEqual(lock["upgrades"][0]["from"], "0.1.1")
        for rel in NEW_IN_020:
            self.assertIn(rel, lock["files"]["created"])
            self.assertEqual(lock["files"]["hashes"][rel],
                             hashlib.sha256((self.project / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest())
        again = upgrade(self.project)
        self.assertEqual((again["created"], again["proposed"]), ([], []))

    def test_changed_generated_scripts_become_proposals(self) -> None:
        format_hook = self.project / ".claude/hooks/format_on_edit.py"
        format_hook.parent.mkdir(parents=True, exist_ok=True)
        format_hook.write_text("# old version\n", encoding="utf-8")
        opt_in = self.project / ".claude/hooks/stop_verify.py"
        shipped = (ROOT / "skills/scaffold/harness/hooks/stop_verify.py").read_text(encoding="utf-8")
        old = "".join(shipped.splitlines(keepends=True)[:2]) + "# old version\n"
        opt_in.write_text(old, encoding="utf-8")
        own = opt_in.with_name("guard_harness.py")  # same name, not ours
        own.write_text("# my own guard\n", encoding="utf-8")
        (self.project / "CLAUDE.md").write_bytes(b"caf\xe9\n")  # not UTF-8, and ours: kept unread
        result = upgrade(self.project)
        self.assertFalse(own.with_name(own.name + ".scaffold-proposed").exists())
        for path, text in ((format_hook, "# old version\n"), (opt_in, old)):
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            self.assertTrue(path.with_name(path.name + ".scaffold-proposed").is_file())
        self.assertIn(".claude/hooks/stop_verify.py.scaffold-proposed", result["proposed"])
        self.assertEqual(upgrade(self.project)["proposed"], [])

    def test_upgrade_warns_when_claude_md_hides_agents_md(self) -> None:
        self.assertEqual(upgrade(self.project, "--dry-run")["warnings"], [])
        (self.project / "AGENTS.md").write_text("team rules\n", encoding="utf-8")
        self.assertIn("does not read AGENTS.md", " ".join(upgrade(self.project, "--dry-run")["warnings"]))

    def test_check_is_added_and_the_old_verify_skill_stays(self) -> None:
        old, new = (self.project / f".claude/skills/{name}/SKILL.md" for name in ("verify", "check"))
        old.parent.mkdir(parents=True)
        new.replace(old)
        (self.project / "CLAUDE.md").write_text("Run them with `/verify`.\n", encoding="utf-8")
        hook = self.project / ".claude/hooks/stop_verify.py"  # starts as 0.7.0 shipped it
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text('#!/usr/bin/env python3\n"""Stop hook (opt-in): run the /verify checks before Claude ends a turn that '
                        'changed files.\n"""\nSKILL = ".claude/skills/verify/SKILL.md"\n', encoding="utf-8")
        lock_file = self.project / "scaffold.lock.json"
        lock = json.loads(lock_file.read_text(encoding="utf-8"))
        lock["files"]["created"] = [rel.replace("skills/check/", "skills/verify/") for rel in lock["files"]["created"]]
        lock["files"]["created"].append(".claude/hooks/stop_verify.py")
        lock_file.write_text(json.dumps(lock), encoding="utf-8")
        before = old.read_bytes()
        result = upgrade(self.project)
        self.assertIn(".claude/skills/check/SKILL.md", result["created"])
        self.assertEqual(old.read_bytes(), before)
        self.assertIn("You can delete .claude/skills/verify/", result["warnings"][0])
        self.assertIn("`/check` in: CLAUDE.md. Accept the proposed hooks first", result["warnings"][0])
        self.assertIn(".claude/hooks/stop_verify.py.scaffold-proposed", result["proposed"])
        self.assertNotIn("First merge", result["warnings"][0])
        new.write_text("my own check skill\n", encoding="utf-8")
        lock = json.loads(lock_file.read_text(encoding="utf-8"))
        lock["files"]["created"].remove(".claude/skills/check/SKILL.md")
        lock_file.write_text(json.dumps(lock), encoding="utf-8")
        self.assertIn("First merge .claude/skills/check/SKILL.md.scaffold-proposed", upgrade(self.project)["warnings"][0])
        shutil.rmtree(old.parent)
        self.assertEqual(upgrade(self.project)["warnings"], [])

    def test_dry_run_changes_nothing(self) -> None:
        before = snapshot(self.project)
        result = upgrade(self.project, "--dry-run")
        self.assertTrue(result["dryRun"])
        self.assertIn("REVIEW.md", result["created"])
        self.assertEqual(snapshot(self.project), before)

    def test_level_and_team_can_be_raised(self) -> None:
        result = upgrade(self.project, "--level", "full", "--team")
        self.assertIn("intent/_template.md", result["created"])
        self.assertIn("docs/team.md", result["created"])
        lock = json.loads((self.project / "scaffold.lock.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["choices"]["harness"], "full")

    def edit_lock(self, **choices) -> None:
        path = self.project / "scaffold.lock.json"
        lock = json.loads(path.read_text(encoding="utf-8"))
        lock["choices"].update(choices)
        path.write_text(json.dumps(lock), encoding="utf-8")

    def test_edited_check_commands_are_kept(self) -> None:
        check = self.project / ".claude/skills/check/SKILL.md"
        check.write_text(check.read_text(encoding="utf-8").replace("mypy app tests", "mypy --strict app"), encoding="utf-8")
        (self.project / ".claude/settings.json").write_text("{}", encoding="utf-8")
        upgrade(self.project)
        proposal = json.loads((self.project / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
        self.assertIn("Bash(uv run mypy --strict app)", proposal["permissions"]["allow"])

    def test_only_the_check_list_becomes_checks(self) -> None:
        """These commands are approved in advance, so a release list must never end up there."""
        claude_md = self.project / "CLAUDE.md"
        release = "\n## Release\n\n1. **Deploy**: `./deploy.sh production`\n"
        text = claude_md.read_text(encoding="utf-8")
        done = "## Definition of done\n"
        self.assertIn(done, text)
        text = text.replace(done, release + "\n" + done).replace("4. **test**: `uv run pytest`", '4. **test**: `uv run pytest -k "a b"`\n\n5. e2e: `make e2e`\n\n1. **Publish**: `./deploy.sh`')
        claude_md.write_text(text + release, encoding="utf-8")
        shutil.rmtree(self.project / ".claude")
        lock_file = self.project / "scaffold.lock.json"
        lock = json.loads(lock_file.read_text(encoding="utf-8"))
        lock["files"]["created"] = ["CLAUDE.md"]
        lock_file.write_text(json.dumps(lock), encoding="utf-8")
        result = upgrade(self.project)
        check = (self.project / ".claude/skills/check/SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^\d+\. ", check, re.M)), 4)
        self.assertIn(r'  - "Bash(uv run pytest -k \"a b\")"', check)
        self.assertNotIn("deploy.sh", check + (self.project / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertIn("5. e2e: `make e2e`", " ".join(result["warnings"]))
        self.assertIn("http://127.0.0.1:8000/api/health", (self.project / ".claude/agents/verifier.md").read_text(encoding="utf-8"))

    def test_a_check_skill_that_is_not_ours_is_not_read(self) -> None:
        (self.project / ".claude/skills/check/SKILL.md").write_text("1. **deploy**: `./deploy.sh`\n", encoding="utf-8")
        (self.project / ".claude/settings.json").write_text("{}", encoding="utf-8")
        lock_file = self.project / "scaffold.lock.json"
        lock = json.loads(lock_file.read_text(encoding="utf-8"))
        lock["files"]["created"].remove(".claude/skills/check/SKILL.md")
        lock_file.write_text(json.dumps(lock), encoding="utf-8")
        upgrade(self.project)
        self.assertNotIn("deploy.sh", (self.project / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))

    def test_a_deleted_claude_md_stays_deleted(self) -> None:
        (self.project / "CLAUDE.md").unlink()
        result = upgrade(self.project)
        self.assertIn("CLAUDE.md", result["skipped"])
        self.assertFalse((self.project / ".claude/rules").exists())

    def test_the_format_hook_is_updated_without_a_known_formatter(self) -> None:
        check = self.project / ".claude/skills/check/SKILL.md"
        check.write_text("1. **test**: `uv run pytest`\n", encoding="utf-8")
        shipped = (ROOT / "skills/scaffold/harness/standard/.claude/hooks/format_on_edit.py").read_text(encoding="utf-8")
        hook = self.project / ".claude/hooks/format_on_edit.py"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text(shipped + "# old\n", encoding="utf-8")
        self.assertIn(".claude/hooks/format_on_edit.py.scaffold-proposed", upgrade(self.project)["proposed"])

    def test_an_unreadable_manifest_is_explained(self) -> None:
        (self.project / "pyproject.toml").write_text("[project]\n", encoding="utf-16")
        done = subprocess.run([sys.executable, str(SCRIPTS / "upgrade_project.py"), str(self.project)], capture_output=True, text=True)
        self.assertIn("could not inspect the project", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_a_check_skill_without_commands_is_reported(self) -> None:
        shutil.rmtree(self.project / ".claude")
        (self.project / "CLAUDE.md").write_text("no list here\n", encoding="utf-8")
        lock_file = self.project / "scaffold.lock.json"
        lock = json.loads(lock_file.read_text(encoding="utf-8"))
        lock["files"]["created"] = ["CLAUDE.md"]
        lock_file.write_text(json.dumps(lock), encoding="utf-8")
        self.assertIn("No check commands found", " ".join(upgrade(self.project)["warnings"]))

    def test_minimal_level_never_registers_hooks_it_does_not_generate(self) -> None:
        (self.project / ".claude/settings.json").write_text("{}\n", encoding="utf-8")
        self.edit_lock(harness="minimal", skills="context7")
        upgrade(self.project)
        proposal = json.loads((self.project / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
        self.assertIn("enabledPlugins", proposal)
        self.assertNotIn("hooks", proposal)
        self.assertNotIn("permissions", proposal)

    def test_declined_plugins_stay_declined(self) -> None:
        settings = self.project / ".claude/settings.json"
        data = json.loads(settings.read_text(encoding="utf-8"))
        del data["enabledPlugins"], data["extraKnownMarketplaces"]
        settings.write_text(json.dumps(data), encoding="utf-8")
        for choice in ("none", None):  # recorded as none, or a lock that predates the key
            with self.subTest(choice=choice):
                (self.project / ".claude/settings.json.scaffold-proposed").unlink(missing_ok=True)
                self.edit_lock(skills=choice)
                upgrade(self.project)
                proposal = json.loads(
                    (self.project / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
                self.assertNotIn("enabledPlugins", proposal)

    def test_a_pending_proposal_is_never_overwritten(self) -> None:
        (self.project / "REVIEW.md").write_text("our review rules\n", encoding="utf-8")
        pending = [self.project / "REVIEW.md.scaffold-proposed",
                   self.project / ".claude/settings.json.scaffold-proposed"]
        for path in pending:
            path.write_text("half merged\n", encoding="utf-8")
        result = upgrade(self.project)
        for path in pending:
            self.assertEqual(path.read_text(encoding="utf-8"), "half merged\n")
            self.assertIn(path.relative_to(self.project).as_posix(), result["skipped"])

    def test_refuses_without_a_lock_file(self) -> None:
        (self.project / "scaffold.lock.json").unlink()
        done = subprocess.run([sys.executable, str(SCRIPTS / "upgrade_project.py"), str(self.project)],
                              capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("scaffold.lock.json", done.stderr)

    def test_existing_project_keeps_one_instructions_file(self) -> None:
        claude_md = self.project / "CLAUDE.md"
        path = self.project / "scaffold.lock.json"
        lock = json.loads(path.read_text(encoding="utf-8"))
        lock["mode"] = "retrofit"
        generated = claude_md.read_text(encoding="utf-8")
        others = [rel for rel in lock["files"]["created"] if rel != "CLAUDE.md"]
        for created, text, new_file in ((["CLAUDE.md"], "edited later\n", False),  # ours, whatever it says now
                                        ([], generated, False),  # an accepted proposal
                                        ([], "the team's own\n", True),
                                        (["CLAUDE.md"], None, True)):  # deleted by the user: they move over
            with self.subTest(created=created, text=(text or "")[:20]):
                lock["files"]["created"] = others + created
                path.write_text(json.dumps(lock), encoding="utf-8")
                claude_md.unlink(missing_ok=True)
                if text is not None:
                    claude_md.write_text(text, encoding="utf-8")
                result = upgrade(self.project, "--dry-run")
                self.assertEqual(".claude/rules/slash-scaffold.md" in result["created"], new_file)
                self.assertNotIn("CLAUDE.md", result["created"])
                if new_file:
                    self.assertNotIn("CLAUDE.md.scaffold-proposed", result["proposed"])

    def test_files_that_point_at_the_old_claude_md_get_a_proposal(self) -> None:
        path = self.project / "scaffold.lock.json"
        lock = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**lock, "mode": "retrofit"}), encoding="utf-8")
        plan_feature = ".claude/skills/plan-feature/SKILL.md"
        self.assertNotIn(plan_feature + ".scaffold-proposed", upgrade(self.project, "--dry-run")["proposed"])
        (self.project / "CLAUDE.md").unlink()
        self.assertIn(plan_feature + ".scaffold-proposed", upgrade(self.project)["proposed"])
        proposal = json.loads((self.project / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
        self.assertEqual(proposal["permissions"]["ask"], ["Bash(git push *)", "PowerShell(git push *)"])
        self.assertIn("Read(!.env.example)", proposal["permissions"]["deny"])
        self.assertIn("slash-scaffold.md", (self.project / (plan_feature + ".scaffold-proposed")).read_text(encoding="utf-8"))
        # Moved for good: a CLAUDE.md the user writes later is their own.
        (self.project / "CLAUDE.md").write_text("the team's own\n", encoding="utf-8")
        upgrade(self.project, "--level", "full")
        intent = (self.project / ".claude/skills/capture-intent/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Read `.claude/rules/slash-scaffold.md`", intent)

    def test_retrofit_lock_renders_without_the_slice(self) -> None:
        (self.project / "pyproject.toml").write_text(
            '[project]\nname = "demo"\ndependencies = ["fastapi"]\n[tool.ruff]\n[tool.pytest.ini_options]\n',
            encoding="utf-8")
        lock_path = self.project / "scaffold.lock.json"
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        lock["mode"] = "retrofit"
        lock["blueprint"] = {"id": "fastapi", "version": "1", "status": "stable", "source": "blueprint"}
        lock["choices"]["architecture"] = "existing"
        lock_path.write_text(json.dumps(lock), encoding="utf-8")
        result = upgrade(self.project)
        self.assertIn("REVIEW.md", result["created"])
        self.assertNotIn("slice", result)


if __name__ == "__main__":
    unittest.main()
