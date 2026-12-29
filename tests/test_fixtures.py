"""Offline tests on the small repositories in tests/fixtures/repos: inspect, render, then render again.

Run: python3 -m unittest tests.test_fixtures -v
Set FIXTURE_COMMANDS=1 to also run scripts/check_harness.py and each fixture's own checks. That needs
Node 22.18 or later and the Python packages pyyaml, pytest and ruff (CI does this in fixtures.yml).
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
REPOS = ROOT / "tests/fixtures/repos"
SCRIPTS = ROOT / "skills/scaffold/scripts"
EVERYTHING = ["--level", "full", "--team", "--roles", "review", "--hooks", "stop-verify,guard-harness"]

NODE_CHECKS = ["npm run lint", "npm test"]
# fixture: (stack id, language, the project's own check commands, existing agent files)
EXPECTED = {
    "node-ts": ("node", "TypeScript", NODE_CHECKS, []),
    "python": ("python", "Python", ["python -m ruff format --check .", "python -m ruff check .", "python -m pytest"], []),
    "existing-config": ("node", "JavaScript", NODE_CHECKS, ["CLAUDE.md", "AGENTS.md", ".claude/settings.json"]),
    "agents-only": ("node", "JavaScript", NODE_CHECKS, ["AGENTS.md"]),
    "local-settings": ("node", "JavaScript", NODE_CHECKS, [".claude/settings.local.json"]),
}


def snapshot(base: Path) -> dict:
    return {p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in base.rglob("*") if p.is_file()}


def run(script: str, *args: object) -> dict:
    done = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8")
    if done.returncode != 0:
        raise AssertionError(f"{script} failed: {done.stderr}")
    return json.loads(done.stdout)


def scaffold(project: Path, *extra: str) -> tuple:
    """What /scaffold runs in an existing repository, with every option on."""
    harness = project.with_suffix(".harness.json")
    report = run("inspect_project.py", project, "--emit-harness", harness)
    result = run("render_harness.py", "--harness-file", harness, "--arch", "existing", "--db", "existing",
                 "--no-slice", "--name", project.name, "--today", "2026-01-01", "--out", project, *EVERYTHING, *extra)
    return report, result


def two_runs(name: str, tmp: Path) -> dict:
    project = tmp / name
    shutil.copytree(REPOS / name, project)
    original = snapshot(project)
    _, plan = scaffold(project, "--dry-run")
    after_plan = snapshot(project)
    report, first = scaffold(project)
    lock = {"mode": "retrofit", "choices": {"harness": "full"}, "files": first}
    subprocess.run([sys.executable, str(SCRIPTS / "write_lock.py"), "--out", str(project)], input=json.dumps(lock),
                   capture_output=True, text=True, check=True)
    after_first = snapshot(project)
    _, second_plan = scaffold(project, "--dry-run")
    _, second = scaffold(project)
    return {"second_plan": second_plan, "project": project, "original": original, "plan": plan, "after_plan": after_plan, "report": report, "first": first, "second": second,
            "after_first": after_first, "after_second": snapshot(project)}


class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        with ThreadPoolExecutor(4) as pool:
            cls.runs = dict(zip(EXPECTED, pool.map(lambda name: two_runs(name, Path(tmp.name)), EXPECTED)))

    def each(self, check: Callable) -> None:
        for name, data in self.runs.items():
            with self.subTest(fixture=name):
                check(name, data)

    def test_every_fixture_is_listed(self) -> None:
        self.assertEqual({p.name for p in REPOS.iterdir() if p.is_dir()}, set(EXPECTED))

    def test_inspect_reports_only_what_the_project_has(self) -> None:
        def check(name: str, data: dict) -> None:
            stack, language, checks, agent_files = EXPECTED[name]
            report = data["report"]
            self.assertEqual(report["mode"], "retrofit")
            self.assertEqual((report["stack"]["id"], report["stack"]["language"]), (stack, language))
            self.assertEqual([step["run"] for step in report["verify"]], checks)
            self.assertEqual(report["harnessFiles"], agent_files)

        self.each(check)

    def test_dry_run_writes_nothing_and_lists_what_the_run_does(self) -> None:
        def check(_name: str, data: dict) -> None:
            self.assertEqual(data["after_plan"], data["original"])
            self.assertTrue(data["plan"]["dryRun"])
            for key in ("created", "proposed"):
                self.assertEqual(data["plan"][key], data["first"][key])
            for key in ("created", "proposed", "unchanged"):
                self.assertEqual(data["second_plan"].get(key), data["second"].get(key))
            self.assertEqual("settingsDiff" in data["plan"],
                             ".claude/settings.json.scaffold-proposed" in data["first"]["proposed"])

        self.each(check)
        diff = self.runs["existing-config"]["plan"]["settingsDiff"].splitlines()
        self.assertTrue(any(line.startswith("+") and "Bash(npm test)" in line for line in diff))
        # Nothing of the team's is removed; a line can only gain a comma.
        removed = [line[1:] for line in diff if line.startswith("-") and not line.startswith("---")]
        self.assertTrue(all("+" + line + "," in diff for line in removed), removed)

    def test_lock_has_a_hash_for_every_created_file(self) -> None:
        def check(_name: str, data: dict) -> None:
            files = json.loads((data["project"] / "scaffold.lock.json").read_text(encoding="utf-8"))["files"]
            self.assertEqual(files["hashes"], {rel: data["after_first"][rel] for rel in files["created"]})

        self.each(check)

    def test_existing_files_are_never_changed(self) -> None:
        def check(_name: str, data: dict) -> None:
            for state in ("after_first", "after_second"):
                kept = {path: digest for path, digest in data[state].items() if path in data["original"]}
                self.assertEqual(kept, data["original"], state)

        self.each(check)

    def test_result_lists_every_new_file(self) -> None:
        def check(_name: str, data: dict) -> None:
            new = set(data["after_first"]) - set(data["original"]) - {"scaffold.lock.json"}
            self.assertEqual(new, set(data["first"]["created"]) | set(data["first"]["proposed"]))

        self.each(check)

    def test_second_run_changes_nothing(self) -> None:
        def check(_name: str, data: dict) -> None:
            self.assertEqual(data["after_second"], data["after_first"])
            self.assertEqual(data["second"]["created"], [])
            self.assertEqual(data["second"]["proposed"], data["first"]["proposed"])

        self.each(check)

    def test_harness_folders_are_not_project_modules(self) -> None:
        # The emitted harness.json is the one from the second run, when docs/, specs/ and the rest exist.
        project = self.runs["local-settings"]["project"]
        emitted = json.loads(project.with_suffix(".harness.json").read_text(encoding="utf-8"))
        units = emitted["architectures"]["existing"]["unitList"]
        self.assertEqual([unit["name"] for unit in units], ["server", "test"])

    def test_the_projects_own_docs_stay_in_the_tree(self) -> None:
        project = self.runs["existing-config"]["project"]
        emitted = json.loads(project.with_suffix(".harness.json").read_text(encoding="utf-8"))
        tree = emitted["architectures"]["existing"]["tree"]
        self.assertIn("guide.md", tree)
        self.assertNotIn("architecture.md", tree)

    def test_a_pending_proposal_is_refreshed_not_left_stale(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "node-ts"
            shutil.copytree(REPOS / "node-ts", project)
            scaffold(project)
            stale = project / "REVIEW.md.scaffold-proposed"
            stale.write_text("from an older run", encoding="utf-8")
            _, result = scaffold(project)
            self.assertEqual(result["proposed"], [stale.name])
            self.assertEqual(stale.read_text(encoding="utf-8"), (project / "REVIEW.md").read_text(encoding="utf-8"))

    def test_instructions_go_in_a_rules_file_never_in_claude_md(self) -> None:
        # A new CLAUDE.md would make Claude Code stop reading AGENTS.md; rules files load next to both.
        def check(_name: str, data: dict) -> None:
            self.assertIn(".claude/rules/slash-scaffold.md", data["first"]["created"])
            new = set(data["after_second"]) - set(data["original"])
            self.assertEqual([path for path in new if "CLAUDE" in path], [])
            rules = (data["project"] / ".claude/rules/slash-scaffold.md").read_text(encoding="utf-8")
            self.assertLess(len(rules.splitlines()), 150)

        self.each(check)

    def test_team_settings_survive_the_merge(self) -> None:
        project = self.runs["existing-config"]["project"]
        before = json.loads((project / ".claude/settings.json").read_text(encoding="utf-8"))
        merged = json.loads((project / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
        self.assertEqual(merged["model"], before["model"])
        for key, rules in before["permissions"].items():
            self.assertLessEqual(set(rules), set(merged["permissions"][key]))
        self.assertIn(before["hooks"]["PostToolUse"][0], merged["hooks"]["PostToolUse"])
        self.assertIn("Bash(npm test)", merged["permissions"]["allow"])

    def test_personal_settings_get_no_proposal(self) -> None:
        data = self.runs["local-settings"]
        self.assertNotIn(".claude/settings.local.json.scaffold-proposed", data["after_second"])
        self.assertIn(".claude/settings.json", data["first"]["created"])

    @unittest.skipUnless(os.environ.get("FIXTURE_COMMANDS"), "set FIXTURE_COMMANDS=1 to run the projects' own checks")
    def test_harness_and_own_checks_pass(self) -> None:
        def failures(name: str) -> list:
            project = self.runs[name]["project"]
            commands = [[sys.executable, str(ROOT / "scripts/check_harness.py"), str(project)], *EXPECTED[name][2]]
            done = [subprocess.run(c, cwd=project, shell=isinstance(c, str), capture_output=True, text=True,
                                   encoding="utf-8", errors="replace") for c in commands]
            return [f"{d.args}\n{d.stdout}{d.stderr}" for d in done if d.returncode != 0]

        with ThreadPoolExecutor(4) as pool:
            for name, failed in zip(EXPECTED, pool.map(failures, EXPECTED)):
                with self.subTest(fixture=name):
                    self.assertEqual(failed, [], "\n".join(failed))


if __name__ == "__main__":
    unittest.main()
