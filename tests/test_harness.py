"""Offline tests for the rendered harness: hooks, settings merge, levels. Standard library only.

Run: python3 -m unittest discover -s tests -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RENDER = ROOT / "skills/scaffold/scripts/render_harness.py"
BLUEPRINTS = ROOT / "skills/scaffold/blueprints"


def render(out: Path, blueprint: str = "fastapi", level: str = "standard", team: bool = False) -> dict:
    cmd = [sys.executable, str(RENDER), "--blueprint-dir", str(BLUEPRINTS / blueprint),
           "--arch", "layered", "--db", "sqlite", "--level", level, "--name", "demo", "--out", str(out)]
    if team:
        cmd.append("--team")
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)


def run_hook(project: Path, script: str, file_path: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project)}
    payload = json.dumps({"tool_input": {"file_path": file_path}})
    return subprocess.run([sys.executable, str(project / ".claude/hooks" / script)], input=payload,
                          text=True, capture_output=True, env=env, cwd=project)


class HarnessTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.out = Path(self._tmp.name) / "demo"

    def test_levels_add_the_expected_files(self) -> None:
        created = set(render(self.out, level="minimal")["created"])
        self.assertEqual(created, {"CLAUDE.md"})
        standard = Path(self._tmp.name) / "standard"
        files = set(render(standard, level="standard")["created"])
        for expected in (".claude/hooks/protect_paths.py", ".claude/hooks/format_on_edit.py",
                         ".claude/agents/verifier.md", "REVIEW.md", "specs/_template.md", "specs/README.md"):
            self.assertIn(expected, files)
        self.assertFalse(any(f.startswith("intent/") for f in files))
        full = Path(self._tmp.name) / "full"
        files = set(render(full, level="full")["created"])
        self.assertIn("intent/_template.md", files)
        self.assertIn(".claude/skills/capture-intent/SKILL.md", files)
        self.assertIn("intent:", (full / "specs/_template.md").read_text(encoding="utf-8"))
        self.assertNotIn("intent:", (standard / "specs/_template.md").read_text(encoding="utf-8"))

    def test_no_template_markers_and_short_claude_md(self) -> None:
        render(self.out, level="full", team=True)
        for path in self.out.rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("{{", text.replace("{file}", ""), path)
                self.assertNotIn("<!-- if:", text, path)
        self.assertLess(len((self.out / "CLAUDE.md").read_text(encoding="utf-8").splitlines()), 150)

    def test_protect_paths_hook(self) -> None:
        render(self.out)
        for blocked in (".env", ".env.local", "uv.lock", "package-lock.json", "sub/dir/pnpm-lock.yaml"):
            result = run_hook(self.out, "protect_paths.py", blocked)
            self.assertEqual(result.returncode, 2, blocked)
            self.assertTrue(result.stderr.strip(), "a block must explain itself")
        for allowed in (".env.example", "app/main.py", "tests/test_x.py", "README.md"):
            self.assertEqual(run_hook(self.out, "protect_paths.py", allowed).returncode, 0, allowed)

    def test_guard_tests_is_off_until_the_marker_file_exists(self) -> None:
        render(self.out)
        self.assertEqual(run_hook(self.out, "protect_paths.py", "tests/test_tasks_api.py").returncode, 0)
        (self.out / ".claude/guard-tests.on").write_text("", encoding="utf-8")
        for test_file in ("tests/test_tasks_api.py", "app/test_helpers.py", "src/a.test.ts"):
            self.assertEqual(run_hook(self.out, "protect_paths.py", test_file).returncode, 2, test_file)
        self.assertEqual(run_hook(self.out, "protect_paths.py", "app/main.py").returncode, 0)

    def test_hook_ignores_garbage_input(self) -> None:
        render(self.out)
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.out)}
        for script in ("protect_paths.py", "format_on_edit.py"):
            result = subprocess.run([sys.executable, str(self.out / ".claude/hooks" / script)], input="not json",
                                    text=True, capture_output=True, env=env)
            self.assertEqual(result.returncode, 0, script)

    def test_format_hook_runs_the_configured_command(self) -> None:
        render(self.out)
        marker = self.out / "formatted.txt"
        config = {"formatFile": {"run": f"{sys.executable} -c \"import sys; open({str(marker)!r}, 'w').write(sys.argv[1])\" {{file}}",
                                 "extensions": [".py"]}, "protected": []}
        (self.out / ".claude/hooks/config.json").write_text(json.dumps(config), encoding="utf-8")
        (self.out / "a.py").write_text("x=1\n", encoding="utf-8")
        (self.out / "b.md").write_text("x\n", encoding="utf-8")
        run_hook(self.out, "format_on_edit.py", "b.md")
        self.assertFalse(marker.exists())
        run_hook(self.out, "format_on_edit.py", "a.py")
        self.assertTrue(marker.read_text(encoding="utf-8").endswith("a.py"))

    def test_settings_merge_keeps_user_hooks_and_does_not_duplicate(self) -> None:
        self.out.mkdir()
        mine = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo mine"}]}]},
                "permissions": {"allow": ["Bash(make *)"]}}
        (self.out / ".claude").mkdir()
        (self.out / ".claude/settings.json").write_text(json.dumps(mine), encoding="utf-8")
        result = render(self.out)
        self.assertIn(".claude/settings.json.scaffold-proposed", result["proposed"])
        self.assertEqual(json.loads((self.out / ".claude/settings.json").read_text(encoding="utf-8")), mine)
        proposed = json.loads((self.out / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
        commands = [h["command"] for g in proposed["hooks"]["PreToolUse"] for h in g["hooks"]]
        self.assertIn("echo mine", commands)
        self.assertEqual(sum("protect_paths.py" in c for c in commands), 1)
        self.assertIn("Bash(make *)", proposed["permissions"]["allow"])
        # a second render on top of the proposal must not add the hooks again
        (self.out / ".claude/settings.json").write_text(json.dumps(proposed), encoding="utf-8")
        render(self.out)
        again = json.loads((self.out / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
        self.assertEqual(again["hooks"], proposed["hooks"])

    def test_blueprints_have_healthy_hints_and_valid_optional_keys(self) -> None:
        for blueprint in ("fastapi", "nextjs-fullstack", "nestjs-api"):
            data = json.loads((BLUEPRINTS / blueprint / "harness.json").read_text(encoding="utf-8"))
            self.assertTrue(all(step.get("healthy") for step in data["verify"]), blueprint)
        render(self.out, blueprint="nextjs-fullstack")
        self.assertIn("healthy output", (self.out / "CLAUDE.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
