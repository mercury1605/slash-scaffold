"""Offline tests for agent roles (`roles=none|review`, issue #41). Standard library only.

Run: python3 -m unittest discover -s tests -v
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills/scaffold/scripts"
BLUEPRINTS = ROOT / "skills/scaffold/blueprints"
HARNESS = ROOT / "skills/scaffold/harness"
REVIEW_FILES = {".claude/agents/reviewer.md", ".claude/hooks/guard_reviewer_bash.py"}
# Subagent frontmatter fields Claude Code reads; anything else is silently ignored, so it is a bug here.
AGENT_FIELDS = {"name", "description", "tools", "disallowedTools", "model", "permissionMode", "maxTurns",
                "autoCompactWindow", "skills", "mcpServers", "hooks", "memory", "background", "effort",
                "isolation", "color", "initialPrompt", "omitClaudeMd"}
KNOWN_TOOLS = {"Read", "Grep", "Glob", "Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Agent"}
MODELS = {"inherit", "sonnet", "opus", "haiku", "fable"}


def render(out: Path, blueprint: str = "fastapi", level: str = "standard", roles: str = "",
           extra: tuple = ()) -> subprocess.CompletedProcess:
    data = json.loads((BLUEPRINTS / blueprint / "harness.json").read_text(encoding="utf-8"))
    cmd = [sys.executable, str(SCRIPTS / "render_harness.py"), "--blueprint-dir", str(BLUEPRINTS / blueprint),
           "--arch", sorted(data["architectures"])[0], "--level", level, "--name", "demo",
           "--today", "2026-01-01", "--out", str(out), *extra]
    if roles:
        cmd += ["--roles", roles]
    return subprocess.run(cmd, capture_output=True, text=True)


def tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def frontmatter(path: Path) -> tuple:
    """(top-level keys in order, the frontmatter text); enough for these flat agent files."""
    block = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    assert block, f"{path} has no frontmatter"
    return re.findall(r"^([A-Za-z]\w*):", block.group(1), re.M), block.group(1)


def field(text: str, key: str) -> str:
    m = re.search(rf"^{key}:\s*(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


def guard(project: Path, payload: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(project / ".claude/hooks/guard_reviewer_bash.py")], input=payload,
                          text=True, capture_output=True)


def bash_payload(command: str) -> str:
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})


class RolesRenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_none_is_unchanged_and_review_adds_only_the_reviewer(self) -> None:
        for bp in sorted(p.parent.name for p in BLUEPRINTS.glob("*/harness.json")):
            for level in ("standard", "full"):
                with self.subTest(blueprint=bp, level=level):
                    base, none, review = (self.tmp / f"{bp}-{level}-{n}" for n in ("base", "none", "review"))
                    for out, roles in ((base, ""), (none, "none"), (review, "review")):
                        self.assertEqual(render(out, bp, level, roles).returncode, 0)
                    before, after = tree(base), tree(review)
                    self.assertEqual(tree(none), before)
                    self.assertFalse(any(b"`reviewer`" in c or b"Review log" in c for c in before.values()))
                    self.assertEqual(set(after) - set(before), REVIEW_FILES)
                    changed = {rel for rel in before if before[rel] != after[rel]}
                    self.assertEqual(changed, {"CLAUDE.md", "specs/_template.md"})
                    self.assertIn(b"## Review log", after["specs/_template.md"])

    def test_review_needs_standard_or_full(self) -> None:
        done = render(self.tmp / "m", level="minimal", roles="review")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--roles review needs --level standard or full", done.stderr)
        self.assertFalse((self.tmp / "m").exists())
        self.assertNotEqual(render(self.tmp / "x", roles="squad").returncode, 0)

    def test_no_markers_deterministic_and_short_claude_md(self) -> None:
        a, b = self.tmp / "a", self.tmp / "b"
        for out in (a, b):
            render(out, level="full", roles="review", extra=("--team",))
        self.assertEqual(tree(a), tree(b))
        for rel, content in tree(a).items():
            self.assertIsNone(re.search(rb"\{\{[A-Z_]+\}\}|<!-- (if:\w+|endif) -->", content), rel)
        self.assertLess(len((a / "CLAUDE.md").read_text(encoding="utf-8").splitlines()), 200)

    def test_agent_names_in_claude_md_and_docs_exist(self) -> None:
        out = self.tmp / "p"
        render(out, level="full", roles="review")
        agents = {p.stem for p in (out / ".claude/agents").glob("*.md")}
        self.assertEqual(agents, {"verifier", "reviewer"})
        for doc in [out / "CLAUDE.md", *out.glob(".claude/**/*.md"), *out.glob("specs/*.md")]:
            for name in re.findall(r"`(\w+)` subagent", doc.read_text(encoding="utf-8")):
                self.assertIn(name, agents, f"{doc} names a subagent that is not generated")
            for rel in re.findall(r"`(\.claude/agents/[\w-]+\.md)`", doc.read_text(encoding="utf-8")):
                self.assertTrue((out / rel).is_file(), f"{doc} points at missing {rel}")

    def test_retrofit_never_overwrites_an_existing_reviewer(self) -> None:
        out = self.tmp / "existing"
        (out / ".claude/agents").mkdir(parents=True)
        (out / ".claude/agents/reviewer.md").write_text("mine\n", encoding="utf-8")
        result = json.loads(render(out, roles="review", extra=("--no-slice",)).stdout)
        self.assertIn(".claude/agents/reviewer.md.scaffold-proposed", result["proposed"])
        self.assertEqual((out / ".claude/agents/reviewer.md").read_text(encoding="utf-8"), "mine\n")


class ReviewerAgentTests(unittest.TestCase):
    """Frontmatter lint and permission constraints for every generated subagent."""

    def test_agent_frontmatter_is_valid(self) -> None:
        agents = sorted(HARNESS.glob("*/.claude/agents/*.md"))
        self.assertEqual({p.stem for p in agents}, {"verifier", "reviewer"})
        for path in agents:
            with self.subTest(agent=path.stem):
                keys, text = frontmatter(path)
                self.assertEqual(len(keys), len(set(keys)), "duplicate field")
                self.assertLessEqual(set(keys), AGENT_FIELDS, "unknown fields are silently ignored")
                self.assertEqual(field(text, "name"), path.stem)
                self.assertTrue(0 < len(field(text, "description")) <= 300)
                self.assertLessEqual({t.strip() for t in field(text, "tools").split(",")}, KNOWN_TOOLS)
                if "model" in keys:
                    self.assertIn(field(text, "model"), MODELS)

    def test_reviewer_is_read_only(self) -> None:
        path = HARNESS / "review/.claude/agents/reviewer.md"
        keys, text = frontmatter(path)
        tools = {t.strip() for t in field(text, "tools").split(",")}
        self.assertEqual(tools, {"Read", "Grep", "Glob", "Bash"})
        self.assertFalse(tools & {"Edit", "Write", "MultiEdit", "NotebookEdit", "Agent", "Task"})
        self.assertNotIn("permissionMode", keys)
        self.assertEqual(field(text, "model"), "inherit")
        self.assertIn("guard_reviewer_bash.py", text.replace("{{REVIEW_GUARD_COMMAND}}", "guard_reviewer_bash.py"))
        self.assertTrue((HARNESS / "review/.claude/hooks/guard_reviewer_bash.py").is_file())
        body = path.read_text(encoding="utf-8")
        self.assertIn("2 review rounds", body)
        for verdict in ("`pass`", "`needs-changes`"):
            self.assertIn(verdict, body)

    def test_agent_teams_flag_is_never_set(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            render(Path(tmp), level="full", roles="review", extra=("--team",))
            self.assertNotIn("AGENT_TEAMS", (Path(tmp) / ".claude/settings.json").read_text(encoding="utf-8"))


class GuardHookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls._tmp.name)
        render(cls.out, roles="review")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_allows_read_only_git(self) -> None:
        for command in ("git diff", "git diff --staged", "git log --oneline -5", "git show HEAD:app/main.py",
                        "git status --short", "git blame app/main.py", 'git log --format="%h %s" main..HEAD'):
            with self.subTest(command=command):
                self.assertEqual(guard(self.out, bash_payload(command)).returncode, 0)

    def test_blocks_writes_and_shell_operators(self) -> None:
        for command in ("rm -rf app", "git diff > out.txt", "git status; rm x", "git diff && rm x",
                        "git log | sh", "git commit -m x", "git push", "git checkout main", "git branch new",
                        "git diff --output=out.txt", "git -c core.pager=sh log", "echo $(rm x)", "cat .env",
                        "git diff\nrm x", "", "git"):
            with self.subTest(command=command):
                result = guard(self.out, bash_payload(command))
                self.assertEqual(result.returncode, 2)
                self.assertIn("Blocked for the reviewer", result.stderr)

    def test_blocks_unreadable_input(self) -> None:
        for payload in ("not json", "[]", '{"tool_input": "x"}', "{}"):
            with self.subTest(payload=payload):
                self.assertEqual(guard(self.out, payload).returncode, 2)

    def test_frontmatter_command_runs_through_a_posix_shell(self) -> None:
        """Claude Code runs hook commands in sh (Git Bash on Windows): the launcher must find Python."""
        shell = shutil.which("bash") or shutil.which("sh")
        if not shell:
            self.skipTest("no POSIX shell on this machine")
        _, text = frontmatter(self.out / ".claude/agents/reviewer.md")
        command = re.search(r"command: '(.*)'$", text, re.M).group(1)
        env = {**os.environ, "CLAUDE_PROJECT_DIR": self.out.as_posix()}
        for bash_command, expected in (("git diff", 0), ("rm -rf app", 2)):
            result = subprocess.run([shell, "-c", command], input=bash_payload(bash_command), text=True,
                                    capture_output=True, env=env)
            self.assertEqual(result.returncode, expected, (bash_command, result.stderr))


class RolesLockAndUpgradeTests(unittest.TestCase):
    def test_lock_records_roles_and_rejects_unknown_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for roles, ok in (("review", True), ("squad", False)):
                done = subprocess.run([sys.executable, str(SCRIPTS / "write_lock.py"), "--out", tmp],
                                      input=json.dumps({"choices": {"roles": roles}}), capture_output=True, text=True)
                self.assertEqual(done.returncode == 0, ok, done.stderr)
            lock = json.loads((Path(tmp) / "scaffold.lock.json").read_text(encoding="utf-8"))
            self.assertEqual(lock["choices"]["roles"], "review")

    def make_project(self, base: Path, roles: str) -> Path:
        """A standard-harness project with its lock, minus the reviewer files (as if they predated roles)."""
        render(base, roles=roles or "none", extra=("--skills", "none"))
        for rel in REVIEW_FILES:
            (base / rel).unlink(missing_ok=True)
        choices = {"stack": "fastapi", "architecture": "layered", "team": "solo", "database": "sqlite",
                   "harness": "standard", "extras": [], "skills": "none"}
        if roles:
            choices["roles"] = roles
        lock = {"lockVersion": 1, "generator": {"name": "slash-scaffold", "version": "0.6.0"},
                "mode": "greenfield", "project": {"name": "demo"},
                "blueprint": {"id": "fastapi", "version": "1", "status": "stable", "source": "blueprint"},
                "choices": choices,
                "files": {"created": [p for p in tree(base) if p not in REVIEW_FILES], "proposed": []}}
        (base / "scaffold.lock.json").write_text(json.dumps(lock), encoding="utf-8")
        return base

    def upgrade(self, project: Path) -> dict:
        done = subprocess.run([sys.executable, str(SCRIPTS / "upgrade_project.py"), str(project)],
                              capture_output=True, text=True, check=True)
        return json.loads(done.stdout)

    def test_upgrade_keeps_review_and_adds_nothing_for_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review = self.make_project(Path(tmp) / "review", "review")
            result = self.upgrade(review)
            self.assertLessEqual(REVIEW_FILES, set(result["created"]))
            lock = json.loads((review / "scaffold.lock.json").read_text(encoding="utf-8"))
            self.assertEqual(lock["choices"]["roles"], "review")
            for roles in ("none", ""):
                project = self.make_project(Path(tmp) / f"none{roles}", roles)
                result = self.upgrade(project)
                self.assertFalse(REVIEW_FILES & set(result["created"]), roles)
                self.assertFalse((project / ".claude/agents/reviewer.md").exists())


if __name__ == "__main__":
    unittest.main()
