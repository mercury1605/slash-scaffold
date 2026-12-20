"""Offline tests for the generated hooks, driven by full hook payloads. Standard library only.

Fixtures in tests/fixtures/hooks/<event>.json follow the payload shape in the Claude Code hooks docs;
they were not captured from a live session (see docs/claude-code-paths.md).

Run: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
RENDER = ROOT / "skills/scaffold/scripts/render_harness.py"
BLUEPRINTS = ROOT / "skills/scaffold/blueprints"
FIXTURES = Path(__file__).resolve().parent / "fixtures/hooks"
PYTHON = shlex.quote(Path(sys.executable).as_posix())
SOFT_LATENCY_SECONDS = 5.0  # generous: catches a hook that hangs or does real work, not a slow CI runner


def render(out: Path, *extra: str, level: str = "standard") -> dict:
    cmd = [sys.executable, str(RENDER), "--blueprint-dir", str(BLUEPRINTS / "fastapi"), "--arch", "layered",
           "--db", "sqlite", "--level", level, "--name", "demo", "--out", str(out), *extra]
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)


def payload(event: str, **fields: object) -> dict:
    """The fixture for `event` with top-level fields replaced (tool_input replaces the whole object)."""
    data = json.loads((FIXTURES / f"{event}.json").read_text(encoding="utf-8"))
    return {**data, **fields}


def run_hook(project: Path, script: str, data: dict | str, env: dict | None = None) -> subprocess.CompletedProcess:
    """Run .claude/hooks/<script> like Claude Code does: the payload on stdin, CLAUDE_PROJECT_DIR set."""
    if isinstance(data, dict):
        data = json.dumps({**data, "cwd": str(project)})
    full_env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project), **(env or {})}
    return subprocess.run([sys.executable, str(project / ".claude/hooks" / script)], input=data, text=True,
                          capture_output=True, env=full_env, cwd=project, encoding="utf-8")


def edit(file_path: str) -> dict:
    return payload("PreToolUse", tool_input={"file_path": file_path, "old_string": "a", "new_string": "b"})


def bash(command: str) -> dict:
    return payload("PreToolUse", tool_name="Bash", tool_input={"command": command})


# (script, payload, expected exit code). Every hook has at least one case that blocks and one that allows.
CASES = [
    ("protect_paths.py", edit(".env"), 2),
    ("protect_paths.py", edit("README.md"), 0),
    ("block_deploy.py", bash("npm publish"), 2),
    ("block_deploy.py", bash("npm test"), 0),
    ("format_on_edit.py", payload("PostToolUse"), 0),
    ("guard_harness.py", edit(".claude/settings.json"), 2),
    ("guard_harness.py", edit(".claude/settings.local.json"), 2),
    ("guard_harness.py", edit(".CLAUDE/Settings.json"), 2),
    ("guard_harness.py", edit(".claude/hooks/protect_paths.py"), 2),
    ("guard_harness.py", edit(".claude/hooks/config.json"), 2),
    ("guard_harness.py", edit(".claude/agents/verifier.md"), 2),
    ("guard_harness.py", edit(".claude/state/verify.stamp"), 2),
    ("guard_harness.py", edit(".claude/harness-edit.on"), 2),
    ("guard_harness.py", edit("README.md"), 0),
    ("guard_harness.py", edit("CLAUDE.md"), 0),
    ("guard_harness.py", edit(".claude/skills/verify/SKILL.md"), 2),
    ("guard_harness.py", edit(".claude/verify-on-stop.on"), 2),
    ("guard_harness.py", edit(".claude/skills/plan-feature/SKILL.md"), 0),
    ("guard_harness.py", payload("PreToolUse", tool_name="Read", tool_input={}), 0),
]


class LogTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name) / "demo"
        render(self.project, "--team", "--hooks", "guard-harness")
        self.log = self.project / ".claude/logs/hooks.jsonl"

    def records(self) -> list:
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def test_events_are_logged_without_commands_or_text(self) -> None:
        secret = "s3cret-value"
        events = [
            payload("PostToolUse", tool_name="Bash", tool_input={"command": f"echo {secret}"}, duration_ms=7),
            payload("PostToolUse", tool_input={"file_path": str(self.project / "app/main.py"), "content": secret},
                    duration_ms=3),
            payload("PostToolUse", tool_input={"file_path": str(self.project.parent / "outside.py")}),
            {"hook_event_name": "StopFailure", "error": f"boom {secret}"},
            {"hook_event_name": "SessionEnd", "reason": "other"},
        ]
        for data in events:
            self.assertEqual(run_hook(self.project, "log_event.py", data).returncode, 0)
        self.assertEqual(run_hook(self.project, "log_event.py", "not json").returncode, 0)
        self.assertNotIn(secret, self.log.read_text(encoding="utf-8"))
        records = self.records()
        self.assertEqual([r.get("path") for r in records], [None, "app/main.py", None, None, None])
        self.assertEqual(records[0]["duration_ms"], 7)
        self.assertEqual(records[-1]["reason"], "other")
        self.assertEqual((self.log.parent / ".gitignore").read_text(encoding="utf-8"), "*\n")

    def test_blocks_are_logged_and_metrics_reads_them(self) -> None:
        for script, data in (("protect_paths.py", edit(".env")), ("block_deploy.py", bash("npm publish")),
                             ("guard_harness.py", edit(".claude/settings.json"))):
            self.assertEqual(run_hook(self.project, script, data).returncode, 2)
        self.assertEqual([(r["hook"], r["reason"]) for r in self.records()],
                         [("protect_paths", "secrets-file"), ("block_deploy", "deploy-command"),
                          ("guard_harness", "harness-file")])
        self.assertFalse((self.project / ".claude/hooks/__pycache__").exists())
        done = subprocess.run([sys.executable, str(self.project / ".claude/scripts/git_metrics.py"), "--json"],
                              capture_output=True, text=True, cwd=self.project)
        summary = json.loads(done.stdout)  # no commits here: the notice goes to stderr
        self.assertEqual(summary["hooks"]["blocks"],
                         {"protect_paths": 1, "block_deploy": 1, "guard_harness": 1})

    def test_parallel_writers_lose_nothing(self) -> None:
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import log_event\n"
                "for _ in range(100): log_event.append(sys.argv[2], event='PostToolUse')")
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        writers = [subprocess.Popen([sys.executable, "-B", "-c", code, str(self.project / ".claude/hooks"),
                                     str(self.project)], env=env) for _ in range(8)]
        self.assertEqual([w.wait(timeout=120) for w in writers], [0] * 8)
        self.assertEqual(len(self.records()), 800)

    def test_the_off_file_stops_every_writer(self) -> None:
        (self.project / ".claude/hook-log.off").touch()
        self.assertEqual(run_hook(self.project, "log_event.py", payload("PostToolUse")).returncode, 0)
        self.assertEqual(run_hook(self.project, "protect_paths.py", edit(".env")).returncode, 2)
        self.assertFalse((self.project / ".claude/logs").exists())

    def test_a_held_lock_drops_the_line_and_keeps_the_block(self) -> None:
        spec = importlib.util.spec_from_file_location("held_log", self.project / ".claude/hooks/log_event.py")
        module = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(module)
        self.log.parent.mkdir()
        with module.locked(self.log.with_name("hooks.lock")):
            started = time.monotonic()
            result = run_hook(self.project, "protect_paths.py", edit(".env"))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertLess(time.monotonic() - started, 15)  # far below the 30 s hook timeout
        self.assertFalse(self.log.exists())

    def test_metrics_survives_damaged_lines_a_rotated_log_and_a_huge_window(self) -> None:
        self.log.parent.mkdir()
        good = '{"time": "2999-01-01T00:00:00+00:00", "event": "PostToolUse"}\n'
        self.log.with_name("hooks.jsonl.1").write_text(good, encoding="utf-8")
        self.log.write_text('{"time": "9999", "event": []}\n' + "[" * 100_000 + "\nnot json\n" + good,
                            encoding="utf-8")
        done = subprocess.run([sys.executable, str(self.project / ".claude/scripts/git_metrics.py"), "--json",
                               "--days", "36500"], capture_output=True, text=True, cwd=self.project)
        self.assertEqual(json.loads(done.stdout)["hooks"]["tool_calls"], 2, done.stderr)

    def test_a_foreign_log_module_cannot_turn_a_block_into_an_allow(self) -> None:
        (self.project / ".claude/hooks/log_event.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        self.assertEqual(run_hook(self.project, "protect_paths.py", edit(".env")).returncode, 2)

    def test_a_block_still_blocks_when_the_log_cannot_be_written(self) -> None:
        (self.project / ".claude/logs").write_text("a file, not a folder", encoding="utf-8")
        self.assertEqual(run_hook(self.project, "protect_paths.py", edit(".env")).returncode, 2)


class HookTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.project = Path(cls._tmp.name) / "demo"
        render(cls.project, "--team", "--hooks", "guard-harness")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_cases(self) -> None:
        for script, data, expected in CASES:
            with self.subTest(script=script, tool_input=data["tool_input"]):
                started = time.monotonic()
                result = run_hook(self.project, script, data)
                elapsed = time.monotonic() - started
                self.assertEqual(result.returncode, expected, result.stderr)
                if expected == 2:
                    self.assertTrue(result.stderr.strip(), "a block must explain itself")
                self.assertLess(elapsed, SOFT_LATENCY_SECONDS, f"{script} took {elapsed:.1f}s")

    def test_guard_harness_allows_edits_while_the_unlock_file_exists(self) -> None:
        unlock = self.project / ".claude/harness-edit.on"
        unlock.write_text("", encoding="utf-8")
        try:
            self.assertEqual(run_hook(self.project, "guard_harness.py", edit(".claude/settings.json")).returncode, 0)
            self.assertEqual(run_hook(self.project, "guard_harness.py", edit(".claude/hooks/x.py")).returncode, 0)
            self.assertEqual(run_hook(self.project, "guard_harness.py", edit(".claude/harness-edit.on")).returncode, 2)
        finally:
            unlock.unlink()

    def test_guard_harness_ignores_paths_outside_the_project(self) -> None:
        outside = (self.project.parent / "other/.claude/settings.json").as_posix()
        self.assertEqual(run_hook(self.project, "guard_harness.py", edit(outside)).returncode, 0)

    def test_safety_hook_fails_closed_on_garbage_input(self) -> None:
        for garbage in ("not json", "[]", '"text"', '{"tool_input": "x"}', '{"tool_input": [1]}',
                        '{"tool_input": {"file_path": 5}}'):
            with self.subTest(garbage=garbage):
                result = run_hook(self.project, "guard_harness.py", garbage)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("could not read", result.stderr)
        # no CLAUDE_PROJECT_DIR and a cwd that is not a path
        bad_cwd = json.dumps({"tool_input": {"file_path": ".claude/settings.json"}, "cwd": 123})
        result = run_hook(self.project, "guard_harness.py", bad_cwd, {"CLAUDE_PROJECT_DIR": ""})
        self.assertEqual(result.returncode, 2, result.stderr)

    @unittest.skipUnless(os.name == "nt", "Windows path forms")
    def test_guard_harness_blocks_other_windows_spellings_of_a_guarded_path(self) -> None:
        settings = str(self.project.resolve() / ".claude" / "settings.json")
        self.assertEqual(run_hook(self.project, "guard_harness.py", edit("\\\\?\\" + settings)).returncode, 2)
        drive, rest = os.path.splitdrive(settings)
        unc = f"\\\\localhost\\{drive[0].lower()}$" + rest
        if not os.path.exists(unc):
            self.skipTest("administrative share not reachable")
        self.assertEqual(run_hook(self.project, "guard_harness.py", edit(unc)).returncode, 2)

    def test_quality_hooks_fail_open_on_garbage_input(self) -> None:
        for script in ("format_on_edit.py",):
            with self.subTest(script=script):
                self.assertEqual(run_hook(self.project, script, "not json").returncode, 0)


class RendererHookOptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_default_render_keeps_the_same_file_set(self) -> None:
        self.assertEqual(sorted(render(self.tmp / "a")["created"]), [
            ".claude/agents/verifier.md", ".claude/hooks/config.json", ".claude/hooks/format_on_edit.py", ".claude/hooks/log_event.py",
            ".claude/hooks/protect_paths.py", ".claude/scripts/git_metrics.py", ".claude/settings.json",
            ".claude/skills/metrics/SKILL.md", ".claude/skills/plan-feature/SKILL.md",
            ".claude/skills/verify/SKILL.md", "CLAUDE.md", "REVIEW.md", "docs/architecture.md", "specs/README.md",
            "specs/_template.md"])
        self.assertEqual(render(self.tmp / "b", "--hooks", "none")["created"], render(self.tmp / "c")["created"])
        settings = (self.tmp / "a/.claude/settings.json").read_text(encoding="utf-8")
        self.assertNotIn("stop_verify", settings)
        self.assertNotIn("guard_harness", settings)

    def test_hooks_option_adds_and_registers_the_scripts(self) -> None:
        out = self.tmp / "on"
        created = render(out, "--hooks", "stop-verify,guard-harness")["created"]
        for rel in (".claude/hooks/stop_verify.py", ".claude/hooks/guard_harness.py", ".claude/verify-on-stop.on"):
            self.assertIn(rel, created)
        hooks = json.loads((out / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]
        stop = [h for g in hooks["Stop"] for h in g["hooks"]]
        self.assertEqual(len(stop), 1)
        self.assertIn("stop_verify.py", stop[0]["command"])
        self.assertEqual(stop[0]["timeout"], 300)
        guard = [g for g in hooks["PreToolUse"] if "guard_harness.py" in g["hooks"][0]["command"]]
        self.assertEqual(guard[0]["matcher"], "Edit|Write|MultiEdit")
        self.assertIn("timeout", guard[0]["hooks"][0])

    def test_bad_hooks_option_is_rejected(self) -> None:
        for extra, message in ((["--hooks", "nope"], "unknown hook"),
                               (["--hooks", "stop-verify", "--level", "minimal"], "standard or full")):
            cmd = [sys.executable, str(RENDER), "--blueprint-dir", str(BLUEPRINTS / "fastapi"), "--arch", "layered",
                   "--name", "demo", "--out", str(self.tmp / "bad"), *extra]
            done = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn(message, done.stderr)

    def test_minimum_claude_code_version_is_the_same_everywhere(self) -> None:
        spec = importlib.util.spec_from_file_location("write_lock", ROOT / "skills/scaffold/scripts/write_lock.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for doc in ("skills/scaffold/harness/minimal/CLAUDE.md", "docs/claude-code-paths.md", "README.md",
                    "skills/scaffold/references/lockfile.md"):
            self.assertIn(module.MIN_CLAUDE_CODE, (ROOT / doc).read_text(encoding="utf-8"), doc)

    def test_guard_harness_render_ignores_the_unlock_file_in_git(self) -> None:
        out = self.tmp / "ignored"
        render(out, "--hooks", "guard-harness")
        self.assertIn("harness-edit.on", (out / ".claude/.gitignore").read_text(encoding="utf-8").splitlines())
        if shutil.which("git"):
            subprocess.run(["git", "init", "-q"], cwd=out, check=True)
            done = subprocess.run(["git", "check-ignore", "-q", ".claude/harness-edit.on"], cwd=out)
            self.assertEqual(done.returncode, 0)
            done = subprocess.run(["git", "check-ignore", "-q", ".claude/verify-on-stop.on"], cwd=out)
            self.assertEqual(done.returncode, 1, "the stop-verify on-switch is meant to be committed")
        render(self.tmp / "plain")
        self.assertFalse((self.tmp / "plain/.claude/.gitignore").exists())

    def test_merge_hooks_adds_the_timeout_to_an_already_registered_safety_hook(self) -> None:
        spec = importlib.util.spec_from_file_location("render_harness_t", RENDER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        command = module.hook_command(".claude/hooks/protect_paths.py")
        settings = {"hooks": {"PreToolUse": [{"matcher": "Edit|Write|MultiEdit",
                                              "hooks": [{"type": "command", "command": command}]}]}}
        module.merge_hooks(settings)
        entries = [h for g in settings["hooks"]["PreToolUse"] for h in g["hooks"] if h["command"] == command]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["timeout"], 30)
        format_hook = [h for g in settings["hooks"]["PostToolUse"] for h in g["hooks"]][0]
        self.assertNotIn("timeout", format_hook)

    def test_stop_verify_reads_the_same_commands_as_verify(self) -> None:
        out = self.tmp / "shared"
        render(out, "--hooks", "stop-verify")
        spec = importlib.util.spec_from_file_location("stop_verify", out / ".claude/hooks/stop_verify.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        expected = [s["run"] for s in json.loads((BLUEPRINTS / "fastapi/harness.json").read_text())["verify"]]
        self.assertEqual(module.verify_commands(out), expected)


@unittest.skipUnless(importlib.util.find_spec("yaml"), "check_harness.py needs pyyaml")
class HookLintTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name) / "demo"

    def check(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "scripts/check_harness.py"), str(self.project)],
                              capture_output=True, text=True)

    def test_rendered_hooks_lint_clean(self) -> None:
        render(self.project, "--team", "--hooks", "stop-verify,guard-harness", "--roles", "review")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("warning:", result.stdout)

    def test_bad_hook_config_warns_without_failing(self) -> None:
        render(self.project)
        path = self.project / ".claude/settings.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        hooks = settings["hooks"]
        hooks["PreToolUse"][0]["hooks"][0].pop("timeout")
        hooks["OnSave"] = [{"hooks": [{"type": "command", "command": "true"}]}]
        hooks["Stop"] = [{"hooks": [{"type": "prompt", "prompt": "check"}]}]
        hooks["PostToolUse"].append({"hooks": [{"type": "command", "command": "jq -r .tool_input | cat"}]})
        hooks["SessionEnd"] = [{"hooks": [{"type": "command", "command": "true"}] * 10}]
        path.write_text(json.dumps(settings), encoding="utf-8")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        for expected in ("no timeout: .claude/hooks/protect_paths.py", "unknown hook event 'OnSave'",
                         "'prompt' hook", "jq or bash-only", "18 hooks"):
            self.assertIn(expected, result.stdout)
        path.write_text("{not json", encoding="utf-8")
        self.assertIn("not a valid JSON object", self.check().stdout)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class StopVerifyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name) / "demo"
        render(self.project, "--hooks", "stop-verify")
        git = lambda *a: subprocess.run(["git", *a], cwd=self.project, capture_output=True, check=True)  # noqa: E731
        git("init", "-q", "-b", "main")
        git("config", "user.name", "Test")
        git("config", "user.email", "t@example.com")
        git("add", "-A")
        git("commit", "-q", "-m", "chore: scaffold")
        self.counter = Path(self._tmp.name) / "runs.txt"  # outside the project, so it does not change git status

    def checks(self, *commands: str) -> None:
        """Replace the /verify commands (the hook's source) with these."""
        skill = self.project / ".claude/skills/verify/SKILL.md"
        tools = "\n".join(f"  - {json.dumps(f'Bash({c})')}" for c in commands)
        skill.write_text(f"---\nname: verify\ndescription: d\nallowed-tools:\n{tools}\n---\n\n# Verify\n",
                         encoding="utf-8")

    def python(self, code: str) -> str:
        return f"{PYTHON} -c {shlex.quote(code)}"

    def counting(self, exit_code: int) -> str:
        path = self.counter.as_posix()
        return self.python(f"open({path!r}, 'a').write('x'); print('boom'); raise SystemExit({exit_code})")

    def stop(self, active: bool = False, **env: str) -> subprocess.CompletedProcess:
        return run_hook(self.project, "stop_verify.py", payload("Stop", stop_hook_active=active), env)

    def runs(self) -> int:
        return len(self.counter.read_text(encoding="utf-8")) if self.counter.exists() else 0

    def test_clean_tree_before_the_first_run_is_not_checked(self) -> None:
        self.assertEqual(self.stop().returncode, 0)  # the rendered /verify commands (uv ...) are never run
        self.assertFalse((self.project / ".claude/state").exists())

    def test_failure_blocks_and_explains(self) -> None:
        self.checks(self.python("pass"), self.counting(3))
        result = self.stop()
        self.assertEqual(result.returncode, 2)
        self.assertIn("boom", result.stderr)
        self.assertIn("Verify failed at", result.stderr)
        self.assertTrue((self.project / ".claude/state/verify.stamp").exists())
        self.assertEqual((self.project / ".claude/state/.gitignore").read_text(encoding="utf-8"), "*\n")

    def test_off_without_the_flag_file(self) -> None:
        self.checks(self.counting(1))
        (self.project / ".claude/verify-on-stop.on").unlink()
        self.assertEqual(self.stop().returncode, 0)
        self.assertEqual(self.runs(), 0)

    def test_passing_checks_allow_and_unchanged_tree_is_not_rechecked(self) -> None:
        self.checks(self.counting(0))
        self.assertEqual(self.stop().returncode, 0)
        self.assertEqual(self.stop().returncode, 0)
        self.assertEqual(self.runs(), 1)
        (self.project / "new.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(self.stop().returncode, 0)
        self.assertEqual(self.runs(), 2)

    def test_unchanged_tree_after_a_failure_is_not_rechecked(self) -> None:
        self.checks(self.counting(1))
        self.assertEqual(self.stop().returncode, 2)
        self.assertEqual(self.stop().returncode, 0)
        self.assertEqual(self.runs(), 1)

    def test_same_failure_while_stop_hook_active_lets_claude_stop(self) -> None:
        self.checks(self.counting(1))
        self.assertEqual(self.stop().returncode, 2)
        (self.project / "tried.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(self.stop(active=True).returncode, 0)
        self.assertEqual(self.runs(), 2)

    def test_new_failure_while_stop_hook_active_still_blocks(self) -> None:
        self.checks(self.counting(1))
        self.assertEqual(self.stop().returncode, 2)
        self.checks(self.python("print('other'); raise SystemExit(1)"))
        result = self.stop(active=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("other", result.stderr)

    def test_only_the_last_lines_are_sent(self) -> None:
        self.checks(self.python("[print(f'line {i}') for i in range(100)]; raise SystemExit(1)"))
        result = self.stop()
        self.assertEqual(result.returncode, 2)
        self.assertIn("line 99", result.stderr)
        self.assertNotIn("line 59\n", result.stderr)
        self.assertLessEqual(len(result.stderr.strip().splitlines()), 41)

    def test_timeout_and_missing_tool_are_skipped(self) -> None:
        self.checks(self.python("import time; time.sleep(10)"))
        started = time.monotonic()
        self.assertEqual(self.stop(VERIFY_ON_STOP_TIMEOUT="1").returncode, 0)
        self.assertLess(time.monotonic() - started, 9)
        self.checks("slash-scaffold-no-such-tool --check")
        self.assertEqual(self.stop().returncode, 0)

    def content_check(self) -> str:
        """Fails (printing a fixed message) until app.py contains `ok`."""
        return self.python("import sys; print('broken'); sys.exit(0 if 'ok' in open('app.py').read() else 1)")

    def test_edits_to_an_untracked_file_are_rechecked(self) -> None:
        self.checks(self.content_check())
        (self.project / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(self.stop().returncode, 2)
        (self.project / "app.py").write_text("x = 2\n", encoding="utf-8")
        self.assertEqual(self.stop().returncode, 2, "an edit to an untracked file must trigger a new run")
        (self.project / "app.py").write_text("ok = 1\n", encoding="utf-8")
        self.assertEqual(self.stop().returncode, 0)

    def test_edits_to_a_staged_file_are_rechecked(self) -> None:
        self.checks(self.content_check())
        app = self.project / "app.py"
        app.write_text("x = 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "app.py"], cwd=self.project, check=True)
        self.assertEqual(self.stop().returncode, 2)
        app.write_text("x = 2\n", encoding="utf-8")
        subprocess.run(["git", "add", "app.py"], cwd=self.project, check=True)
        self.assertEqual(self.stop().returncode, 2, "an edited and re-staged file must trigger a new run")

    def timer(self) -> str:
        return self.python("import time; print('1 failed in', time.perf_counter_ns(), 's'); raise SystemExit(1)")

    def test_same_failure_with_a_timer_in_the_output_lets_claude_stop(self) -> None:
        self.checks(self.timer())
        self.assertEqual(self.stop().returncode, 2)
        (self.project / "tried.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(self.stop(active=True).returncode, 0)

    def test_without_git_a_second_block_in_a_row_is_not_sent(self) -> None:
        plain = Path(self._tmp.name) / "nogit"
        render(plain, "--hooks", "stop-verify")
        self.project = plain
        self.checks(self.timer())
        self.assertEqual(self.stop().returncode, 2)
        self.assertEqual([self.stop(active=True).returncode for _ in range(3)], [0, 0, 0])

    def test_timeout_also_stops_grandchild_processes(self) -> None:
        child = "import subprocess, sys; subprocess.run([sys.executable, '-c', 'import time; time.sleep(12)'])"
        self.checks(self.python(child))
        started = time.monotonic()
        self.assertEqual(self.stop(VERIFY_ON_STOP_TIMEOUT="2").returncode, 0)
        self.assertLess(time.monotonic() - started, 8)

    def test_fails_open_on_garbage_input(self) -> None:
        self.checks(self.counting(1))
        self.assertEqual(run_hook(self.project, "stop_verify.py", "not json").returncode, 0)
        self.assertEqual(self.runs(), 0)


if __name__ == "__main__":
    unittest.main()
