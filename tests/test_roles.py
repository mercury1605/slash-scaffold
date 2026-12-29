"""Offline tests for agent roles (`roles=none|review`, issue #41). Standard library only.

Run: python3 -m unittest discover -s tests -v
"""

import importlib.util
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
FIXTURE = Path(__file__).resolve().parent / "fixtures/hooks/PreToolUse.json"
GUARD = ".claude/hooks/guard_reviewer_bash.py"
REVIEW_FILES = {".claude/agents/reviewer.md", GUARD}
# Subagent frontmatter fields Claude Code reads; anything else is silently ignored, so it is a bug here.
AGENT_FIELDS = {"name", "description", "tools", "disallowedTools", "model", "permissionMode", "maxTurns",
                "autoCompactWindow", "skills", "mcpServers", "hooks", "memory", "background", "effort",
                "isolation", "color", "initialPrompt", "omitClaudeMd"}
KNOWN_TOOLS = {"Read", "Grep", "Glob", "Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Agent"}
MODELS = {"inherit", "sonnet", "opus", "haiku", "fable"}

_spec = importlib.util.spec_from_file_location("render_harness_roles", SCRIPTS / "render_harness.py")
render_harness = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(render_harness)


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


def bash_payload(command: str, agent_type: str = "reviewer") -> str:
    """A full PreToolUse payload for a Bash call; agent_type "" means the main session (no field)."""
    data = {**json.loads(FIXTURE.read_text(encoding="utf-8")), "tool_name": "Bash", "tool_input": {"command": command}}
    if agent_type:
        data.update(agent_id="agent-0000", agent_type=agent_type)
    return json.dumps(data)


def guard_hooks(settings_file: Path) -> list:
    settings = json.loads(settings_file.read_text(encoding="utf-8"))
    return [(g.get("matcher"), h) for g in settings.get("hooks", {}).get("PreToolUse", [])
            for h in g["hooks"] if "guard_reviewer_bash.py" in h["command"]]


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
                    self.assertFalse(any(b"`reviewer`" in c or b"Review log" in c or b"guard_reviewer" in c
                                         for c in before.values()))
                    self.assertEqual(set(after) - set(before), REVIEW_FILES)
                    changed = {rel for rel in before if before[rel] != after[rel]}
                    self.assertEqual(changed, {"CLAUDE.md", "specs/_template.md", ".claude/settings.json"})
                    self.assertIn(b"## Review log", after["specs/_template.md"])

    def test_review_registers_the_guard_in_settings_with_a_timeout(self) -> None:
        render(self.tmp, roles="review", extra=("--team", "--hooks", "guard-harness"))
        hooks = guard_hooks(self.tmp / ".claude/settings.json")
        self.assertEqual(len(hooks), 1)
        matcher, hook = hooks[0]
        self.assertEqual(matcher, "Bash")
        self.assertEqual(hook["timeout"], 30)
        self.assertEqual(hook["command"], render_harness.hook_command(GUARD))
        lint = subprocess.run([sys.executable, "-c", "import yaml"], capture_output=True)
        if lint.returncode == 0:  # check_harness.py needs PyYAML; CI runs it on rendered harnesses anyway
            done = subprocess.run([sys.executable, str(ROOT / "scripts/check_harness.py"), str(self.tmp)],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertNotIn("warning", done.stdout)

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
        self.assertNotIn("hooks", keys, "the guard lives in settings.json: frontmatter hooks skip -p sessions")
        self.assertEqual(field(text, "model"), "inherit")
        self.assertTrue((HARNESS / "review" / GUARD).is_file())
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

    def guard(self, payload: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.out)}
        return subprocess.run([sys.executable, str(self.out / GUARD)], input=payload, text=True,
                              capture_output=True, env=env, encoding="utf-8")

    def test_reviewer_may_run_read_only_git(self) -> None:
        for command in ("git diff", "git diff --staged", "git log --oneline -5", "git show HEAD:app/main.py",
                        "git status --short", "git blame app/main.py", 'git log --format="%h %s" main..HEAD'):
            with self.subTest(command=command):
                self.assertEqual(self.guard(bash_payload(command)).returncode, 0)

    def test_reviewer_is_blocked_from_writes_and_shell_operators(self) -> None:
        for command in ("rm -rf app", "git diff > out.txt", "git status; rm x", "git diff && rm x",
                        "git log | sh", "git commit -m x", "git push", "git checkout main", "git branch new",
                        "git diff --output=out.txt", "git -c core.pager=sh log", "echo $(rm x)", "cat .env",
                        "git diff\nrm x", "", "git"):
            with self.subTest(command=command):
                result = self.guard(bash_payload(command))
                self.assertEqual(result.returncode, 2)
                self.assertIn("Blocked for the reviewer", result.stderr)

    def test_other_agents_and_the_main_session_are_not_limited(self) -> None:
        for agent_type in ("", "verifier", "Explore", "my-reviewer"):
            for command in ("rm -rf build", "git commit -m x", "npm test && git push"):
                with self.subTest(agent_type=agent_type, command=command):
                    self.assertEqual(self.guard(bash_payload(command, agent_type)).returncode, 0)

    def test_fails_closed_on_unreadable_input(self) -> None:
        for payload in ('{"agent_type": "reviewer"', '"reviewer"'):
            with self.subTest(payload=payload):
                self.assertEqual(self.guard(payload).returncode, 2)
        bad_input = json.dumps({"agent_type": "reviewer", "tool_input": "git diff"})
        self.assertEqual(self.guard(bad_input).returncode, 2)

    def test_unreadable_input_without_reviewer_leaves_bash_alone(self) -> None:
        for payload in ("", "not json", "[]", '{"agent_type": "verifier"'):
            with self.subTest(payload=payload):
                self.assertEqual(self.guard(payload).returncode, 0)

    def test_input_that_is_not_utf8_blocks_only_the_reviewer(self) -> None:
        for payload, expected in ((b"\xff", 0), (b'{"agent_type": "reviewer", "x": "\xff', 2)):
            with self.subTest(payload=payload):
                result = subprocess.run([sys.executable, str(self.out / GUARD)], input=payload, capture_output=True)
                self.assertEqual(result.returncode, expected)

    def test_settings_command_runs_through_a_posix_shell(self) -> None:
        """Claude Code runs hook commands in sh (Git Bash on Windows): the launcher must find Python."""
        shell = shutil.which("bash") or shutil.which("sh")
        if not shell:
            self.skipTest("no POSIX shell on this machine")
        [(_, hook)] = guard_hooks(self.out / ".claude/settings.json")
        env = {**os.environ, "CLAUDE_PROJECT_DIR": self.out.as_posix()}
        for command, agent_type, expected in (("git diff", "reviewer", 0), ("rm -rf app", "reviewer", 2),
                                              ("rm -rf app", "", 0)):
            result = subprocess.run([shell, "-c", hook["command"]], input=bash_payload(command, agent_type),
                                    text=True, capture_output=True, env=env)
            self.assertEqual(result.returncode, expected, (command, agent_type, result.stderr))

    def test_without_python_the_reviewer_is_blocked_and_the_main_session_is_not(self) -> None:
        shell = shutil.which("sh") or shutil.which("bash")
        if not shell:
            self.skipTest("no POSIX shell on this machine")
        fallback = render_harness.NO_PYTHON[GUARD]
        self.assertIn(fallback, render_harness.hook_command(GUARD))
        for payload, expected in ((bash_payload("git diff"), 2), (bash_payload("git diff").replace('": "', '":"'), 2),
                                  (bash_payload("rm -rf app", ""), 0), (bash_payload("ls", "verifier"), 0)):
            result = subprocess.run([shell, "-c", fallback], input=payload, text=True, capture_output=True)
            self.assertEqual(result.returncode, expected, payload)
        self.assertNotIn("exit 2", render_harness.hook_command(".claude/hooks/format_on_edit.py"))


class InterviewTests(unittest.TestCase):
    def test_no_ask_user_question_call_has_more_than_four_questions(self) -> None:
        """AskUserQuestion takes at most 4 questions; a question marked as a follow-up call is its own call."""
        text = (ROOT / "skills/scaffold/references/interview.md").read_text(encoding="utf-8")
        waves = re.split(r"^## (?=Wave )", text, flags=re.M)[1:]
        self.assertEqual(len(waves), 3)
        for wave in waves:
            for batch in re.split(r"^### ", wave, flags=re.M):  # greenfield and retrofit are separate calls
                questions = re.split(r"^(?=\d+\. \*\*)", batch, flags=re.M)[1:]
                main = [q for q in questions if "follow-up call" not in q.split("\n- ")[0]]
                with self.subTest(wave=wave.splitlines()[0], batch=batch.splitlines()[0]):
                    self.assertLessEqual(len(main), 4, [q.splitlines()[0] for q in main])
        self.assertIn("follow-up call", re.search(r"^5\. \*\*Agent roles\*\*.*?(?=^\S)", text, re.M | re.S).group(0))


class RolesLockAndUpgradeTests(unittest.TestCase):
    def write_lock(self, out: str, choices: dict) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / "write_lock.py"), "--out", out],
                              input=json.dumps({"choices": choices}), capture_output=True, text=True)

    def test_lock_records_roles_and_rejects_bad_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for choices in ({"roles": "squad"}, {"roles": "review", "harness": "minimal"}):
                done = self.write_lock(tmp, choices)
                self.assertNotEqual(done.returncode, 0, choices)
                self.assertIn("roles", done.stderr)
            self.assertEqual(self.write_lock(tmp, {"roles": "review", "harness": "standard"}).returncode, 0)
            lock = json.loads((Path(tmp) / "scaffold.lock.json").read_text(encoding="utf-8"))
            self.assertEqual(lock["choices"]["roles"], "review")

    def make_project(self, base: Path, roles: str) -> Path:
        """A standard-harness project with its lock, minus the reviewer files and guard (as if before roles)."""
        render(base, roles="none", extra=("--skills", "none"))
        choices = {"stack": "fastapi", "architecture": "layered", "team": "solo", "database": "sqlite",
                   "harness": "standard", "extras": [], "skills": "none"}
        if roles:
            choices["roles"] = roles
        lock = {"lockVersion": 1, "generator": {"name": "slash-scaffold", "version": "0.6.0"},
                "mode": "greenfield", "project": {"name": "demo"},
                "blueprint": {"id": "fastapi", "version": "1", "status": "stable", "source": "blueprint"},
                "choices": choices, "files": {"created": list(tree(base)), "proposed": []}}
        (base / "scaffold.lock.json").write_text(json.dumps(lock), encoding="utf-8")
        return base

    def upgrade(self, project: Path, *args: str) -> dict:
        done = subprocess.run([sys.executable, str(SCRIPTS / "upgrade_project.py"), str(project), *args],
                              capture_output=True, text=True, check=True)
        return json.loads(done.stdout)

    def test_upgrade_keeps_review_and_registers_its_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(Path(tmp) / "review", "review")
            result = self.upgrade(project)
            self.assertLessEqual(REVIEW_FILES, set(result["created"]))
            self.assertIn(".claude/settings.json.scaffold-proposed", result["proposed"])
            self.assertEqual(len(guard_hooks(project / ".claude/settings.json.scaffold-proposed")), 1)
            self.assertEqual(guard_hooks(project / ".claude/settings.json"), [])  # the user's file is untouched
            lock = json.loads((project / "scaffold.lock.json").read_text(encoding="utf-8"))
            self.assertEqual(lock["choices"]["roles"], "review")

    def test_upgrade_adds_nothing_for_none_or_old_locks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for roles in ("none", ""):
                project = self.make_project(Path(tmp) / f"none{roles}", roles)
                result = self.upgrade(project)
                self.assertFalse(REVIEW_FILES & set(result["created"]), roles)
                self.assertEqual(guard_hooks(project / ".claude/settings.json.scaffold-proposed"), [], roles)
                lock = json.loads((project / "scaffold.lock.json").read_text(encoding="utf-8"))
                self.assertEqual(lock["choices"].get("roles"), roles or None)

    def test_minimal_upgrade_records_no_roles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(Path(tmp) / "min", "review")
            result = self.upgrade(project, "--level", "minimal")
            self.assertEqual(result["roles"], [])
            lock = json.loads((project / "scaffold.lock.json").read_text(encoding="utf-8"))
            self.assertEqual((lock["choices"]["harness"], lock["choices"]["roles"]), ("minimal", "none"))


if __name__ == "__main__":
    unittest.main()
