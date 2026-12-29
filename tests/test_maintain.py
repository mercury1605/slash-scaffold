"""Offline tests for `/scaffold doctor` and `/scaffold remove` (maintain_project.py). Standard library only.

Run: python3 -m unittest discover -s tests -v
"""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills/scaffold/scripts"
sys.path.insert(0, str(SCRIPTS))

import maintain_project  # noqa: E402
import write_lock  # noqa: E402

PROTECT = ".claude/hooks/protect_paths.py"
CONFIG = ".claude/hooks/config.json"
SETTINGS = ".claude/settings.json"
LOCK = "scaffold.lock.json"


def snapshot(base: Path) -> dict[str, str]:
    return {p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(base.rglob("*")) if p.is_file()}


class MaintainTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "shop"
        self.write("package.json", json.dumps({"name": "shop", "scripts": {"lint": "eslint .", "test": "vitest run"}}))
        self.write("docs/mine.md", "mine\n")

    def write(self, rel: str, content: str) -> None:
        (self.dir / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.dir / rel).write_text(content, encoding="utf-8")

    def read(self, rel: str) -> dict:
        return json.loads((self.dir / rel).read_text(encoding="utf-8"))

    def script(self, name: str, *args: str, stdin: str = "") -> str:
        done = subprocess.run([sys.executable, str(SCRIPTS / name), *args], input=stdin, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def scaffold(self, *args: str, **choices: object) -> dict:
        harness = self.dir.parent / "harness.json"
        self.script("inspect_project.py", str(self.dir), "--emit-harness", str(harness))
        files = json.loads(self.script("render_harness.py", "--harness-file", str(harness), "--name", "shop",
                                       "--out", str(self.dir), *args))
        run = {"project": "shop", "choices": {"harness": "standard", **choices}, "files": files}
        self.script("write_lock.py", "--out", str(self.dir), stdin=json.dumps(run))
        return files

    def edit_lock(self, change) -> None:
        lock = self.read(LOCK)
        change(lock)
        self.write(LOCK, json.dumps(lock))

    def edit_settings(self, change) -> None:
        settings = self.read(SETTINGS)
        change(settings)
        self.write(SETTINGS, json.dumps(settings))

    def doctor(self, version: "str | None" = write_lock.MIN_CLAUDE_CODE) -> dict:
        before = snapshot(self.dir)
        result = maintain_project.doctor(self.dir, version)
        self.assertEqual(snapshot(self.dir), before)
        return result

    def remove(self, *args: str) -> dict:
        return json.loads(self.script("maintain_project.py", "remove", str(self.dir), *args))


class DoctorTests(MaintainTests):
    def test_a_fresh_scaffold_is_healthy(self) -> None:
        files = self.scaffold("--team", "--roles", "review", "--hooks", "stop-verify,guard-harness")
        report = self.doctor()
        self.assertEqual((report["problems"], report["suggestions"]), ([], []))
        self.assertEqual(report["files"], {"unchanged": len(files["created"]), "edited": [], "missing": [],
                                           "noHash": [], "proposals": []})

    def test_drift_is_not_a_problem(self) -> None:
        self.scaffold()
        self.write("docs/architecture.md", "rewritten\n")
        (self.dir / "REVIEW.md").unlink()
        review = self.dir / "specs/README.md"
        review.write_bytes(review.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))  # a Windows checkout
        report = self.doctor()
        self.assertEqual(report["problems"], [])
        self.assertEqual((report["files"]["edited"], report["files"]["missing"]), (["docs/architecture.md"], ["REVIEW.md"]))

    def test_broken_hooks_are_problems(self) -> None:
        self.scaffold()

        def only(text: str) -> None:
            problems = self.doctor()["problems"]
            self.assertEqual(len(problems), 1, problems)
            self.assertIn(text, problems[0])

        good = {rel: (self.dir / rel).read_text(encoding="utf-8") for rel in (SETTINGS, PROTECT, CONFIG)}
        (self.dir / PROTECT).unlink()
        only(f"{PROTECT}, which does not exist")
        self.write(PROTECT, "def broken(:\n")
        only(f"{PROTECT} does not run")
        self.write(PROTECT, good[PROTECT])
        self.write(CONFIG, "{")
        only(f"{CONFIG} cannot be read")
        self.write(CONFIG, good[CONFIG])
        for broken in ("{", "[]"):
            self.write(SETTINGS, broken)
            only(f"{SETTINGS} cannot be read")
        for change, text in (
            (lambda s: s.pop("hooks"), "is not registered"),
            (lambda s: s["hooks"].update(PreToolUsed=s["hooks"].pop("PreToolUse")), "under PreToolUsed instead of PreToolUse"),
            (lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].pop("onFailure"), "a crash lets the call through"),
            (lambda s: s.update(disableAllHooks=True), "disableAllHooks"),
        ):
            self.write(SETTINGS, good[SETTINGS])
            self.edit_settings(change)
            only(text)
        for odd in ({"hooks": []}, {"hooks": {"Stop": [None, {"hooks": [1]}]}}):  # no crash
            self.write(SETTINGS, json.dumps(odd))
            only("is not registered")

    def test_an_unaccepted_settings_proposal_is_named(self) -> None:
        self.write(SETTINGS, "{}\n")
        self.scaffold()
        report = self.doctor()
        self.assertIn(f"accept {SETTINGS}.scaffold-proposed", report["problems"][0])
        self.assertEqual(report["files"]["proposals"], [f"{SETTINGS}.scaffold-proposed"])

    def test_the_users_own_hooks_are_left_out(self) -> None:
        mine = {"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": 'python "$HOME/.claude/hooks/x.py"'}]}]}}
        self.write(".claude/settings.local.json", json.dumps(mine))
        self.scaffold()
        self.assertEqual(self.doctor()["problems"], [])

    def test_versions(self) -> None:
        self.scaffold()
        self.assertIn("2.1.9 is older than", self.doctor("2.1.9")["problems"][0])
        self.assertEqual(self.doctor("2.10.0")["problems"], [])
        self.assertIn("claude --version", self.doctor(None)["suggestions"][0])
        for version, text in (("0.7.0", "/scaffold upgrade"), ("99.0.0", "update the plugin")):
            self.edit_lock(lambda lock, v=version: lock["generator"].update(version=v))
            self.assertIn(text, self.doctor()["suggestions"][0])
        with mock.patch("shutil.which", return_value=None):
            self.assertIsNone(maintain_project.installed_claude())

    def test_projects_of_old_releases(self) -> None:
        for source in sorted((ROOT / "tests/fixtures/old-projects").glob("*.json")):
            with self.subTest(project=source.stem), tempfile.TemporaryDirectory() as tmp:
                self.dir = Path(tmp)
                for rel, content in json.loads(source.read_text(encoding="utf-8")).items():
                    self.write(rel, content)
                before = snapshot(self.dir)
                files = self.doctor()["files"]
                self.assertIn(".claude/skills/verify/SKILL.md", files["noHash"])
                # The lock lists the application that slash-scaffold generated too: never ours to report or delete.
                self.assertFalse([rel for rel in files["noHash"] + files["missing"] if rel.endswith((".toml", ".ts", ".tsx"))
                                  or "src/" in rel or "tests/" in rel])
                self.assertEqual(self.remove("--apply")["deleted"], [])
                self.assertEqual(snapshot(self.dir), before)


class RemoveTests(MaintainTests):
    def test_remove_undoes_a_fresh_scaffold(self) -> None:
        before = snapshot(self.dir)
        files = self.scaffold("--team", "--roles", "review", "--hooks", "stop-verify,guard-harness", "--tools", "jira",
                              tools=["jira"])
        scaffolded = snapshot(self.dir)
        plan = self.remove()
        self.assertEqual(snapshot(self.dir), scaffolded)
        self.assertEqual((sorted(plan["delete"]), plan["deleteLock"], plan["leftovers"]), (sorted(files["created"]), True, {}))
        done = self.remove("--apply")
        self.assertEqual((done["deleted"], done["lockDeleted"]), (plan["delete"], True))
        self.assertEqual(snapshot(self.dir), before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["docs", "package.json"])

    def test_edited_and_unhashed_files_and_proposals_stay(self) -> None:
        self.write("REVIEW.md", "mine\n")
        self.scaffold()
        self.write("docs/architecture.md", "rewritten\n")
        self.write("specs/0001-login.md", "my spec\n")
        self.edit_lock(lambda lock: lock["files"]["hashes"].pop("specs/README.md"))
        done = self.remove("--apply")
        self.assertEqual((done["edited"], done["noHash"], done["proposals"], done["held"], done["lockDeleted"]),
                         (["docs/architecture.md"], ["specs/README.md"], ["REVIEW.md.scaffold-proposed"], [], False))
        self.assertEqual(set(snapshot(self.dir)), {
            "package.json", "docs/mine.md", "docs/architecture.md", "REVIEW.md", "REVIEW.md.scaffold-proposed",
            "specs/README.md", "specs/0001-login.md", LOCK})

    def test_hooks_stay_while_the_settings_register_them(self) -> None:
        self.write(SETTINGS, json.dumps({"permissions": {"allow": ["Bash(make)"]}}))
        self.scaffold()
        proposal = self.dir / f"{SETTINGS}.scaffold-proposed"
        proposal.replace(self.dir / SETTINGS)
        mine = (self.dir / SETTINGS).read_bytes()
        done = self.remove("--apply")
        self.assertEqual((sorted(done["held"]), done["lockDeleted"]), ([CONFIG, PROTECT], False))
        self.assertTrue((self.dir / PROTECT).is_file())
        self.assertEqual((self.dir / SETTINGS).read_bytes(), mine)
        self.assertEqual(done["leftovers"]["hooks"], [f"PreToolUse: {PROTECT}"])
        self.assertIn("Bash(npm run lint)", done["leftovers"]["permissions.allow"])
        self.assertNotIn("Bash(make)", done["leftovers"]["permissions.allow"])
        self.edit_settings(lambda settings: settings.pop("hooks"))
        self.assertTrue(self.remove("--apply")["lockDeleted"])
        self.assertEqual(set(snapshot(self.dir)), {"package.json", "docs/mine.md", SETTINGS})

    def test_the_config_stays_with_an_edited_hook(self) -> None:
        self.write(SETTINGS, "{}")
        self.scaffold()
        (self.dir / f"{SETTINGS}.scaffold-proposed").replace(self.dir / SETTINGS)
        (self.dir / PROTECT).write_text("print('mine')\n", encoding="utf-8")
        self.assertEqual(self.remove()["held"], [CONFIG])

    def test_settings_of_the_user_are_not_ours_after_a_second_run_without_a_lock(self) -> None:
        self.write(SETTINGS, json.dumps({"permissions": {"allow": ["Bash(make)"]}}))
        self.scaffold()
        (self.dir / f"{SETTINGS}.scaffold-proposed").replace(self.dir / SETTINGS)
        (self.dir / LOCK).unlink()
        files = self.scaffold()
        self.assertEqual(files["alreadyMerged"], [SETTINGS])
        self.assertNotIn(SETTINGS, files["unchanged"])

    def test_a_lock_cannot_point_outside_the_project(self) -> None:
        self.scaffold()
        outside = self.dir.parent / "outside.md"
        outside.write_text("x\n", encoding="utf-8")
        digest = hashlib.sha256(b"x\n").hexdigest()
        for rel in ("../outside.md", outside.as_posix()):
            self.edit_lock(lambda lock, rel=rel: (lock["files"]["created"].append(rel), lock["files"]["hashes"].update({rel: digest})))
        self.assertFalse(self.remove("--apply")["lockDeleted"])
        self.assertTrue(outside.is_file())

    def test_without_a_lock_it_says_so(self) -> None:
        for command in ("doctor", "remove"):
            done = subprocess.run([sys.executable, str(SCRIPTS / "maintain_project.py"), command, str(self.dir)],
                                  capture_output=True, text=True)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("no scaffold.lock.json", done.stderr)


if __name__ == "__main__":
    unittest.main()
