"""Offline tests for the rendered harness: hooks, settings merge, levels. Standard library only.

Run: python3 -m unittest discover -s tests -v
"""

import ast
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
RENDER = ROOT / "skills/scaffold/scripts/render_harness.py"
HARNESS_FILE = ROOT / "tests/fixtures/harness.json"  # the facts of a small FastAPI project


def render(out: Path, level: str = "standard", team: bool = False, skills: Optional[str] = "default") -> dict:
    cmd = [sys.executable, str(RENDER), "--harness-file", str(HARNESS_FILE), "--claude-md", "CLAUDE.md",
           "--level", level, "--name", "demo", "--out", str(out)]
    if team:
        cmd.append("--team")
    if skills is not None:
        cmd += ["--skills", skills]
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
        self.assertEqual(created, {"CLAUDE.md", ".claude/settings.json"})
        self.assertEqual(set(render(Path(self._tmp.name) / "bare", level="minimal", skills=None)["created"]),
                         {"CLAUDE.md"})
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

    def test_team_kit_adds_codeowners_lessons_postmortem_and_deploy_hook(self) -> None:
        result = render(self.out, level="standard", team=True)
        for expected in (".github/CODEOWNERS", "lessons/README.md", ".claude/skills/postmortem/SKILL.md",
                         ".claude/hooks/block_deploy.py"):
            self.assertIn(expected, result["created"])
        codeowners = (self.out / ".github/CODEOWNERS").read_text(encoding="utf-8")
        self.assertIn("@github-username", codeowners)
        self.assertRegex(codeowners, r"(?m)^/\S+ @github-username$")
        settings = json.loads((self.out / ".claude/settings.json").read_text(encoding="utf-8"))
        commands = [h["command"] for g in settings["hooks"]["PreToolUse"] for h in g["hooks"]]
        self.assertEqual(sum("block_deploy.py" in c for c in commands), 1)
        team_doc = (self.out / "docs/team.md").read_text(encoding="utf-8")
        self.assertIn("claude --worktree", team_doc)
        self.assertIn("Require review from Code Owners", team_doc)
        solo = Path(self._tmp.name) / "solo"
        render(solo, level="standard")
        self.assertFalse((solo / ".claude/hooks/block_deploy.py").exists())
        self.assertNotIn("block_deploy", (solo / ".claude/settings.json").read_text(encoding="utf-8"))
        minimal = Path(self._tmp.name) / "minimal"
        files = render(minimal, level="minimal", team=True)["created"]
        self.assertIn(".github/CODEOWNERS", files)
        self.assertEqual([f for f in files if f.startswith(".claude/")], [".claude/settings.json"])

    def test_default_skills_are_project_scope_plugins(self) -> None:
        for level in ("minimal", "standard"):
            out = Path(self._tmp.name) / level
            render(out, level=level)
            settings = json.loads((out / ".claude/settings.json").read_text(encoding="utf-8"))
            self.assertEqual(sorted(settings["enabledPlugins"]), sorted([
                "code-review@claude-plugins-official", "commit-commands@claude-plugins-official",
                "context7@claude-plugins-official", "skill-creator@claude-plugins-official",
                "ui-ux-pro-max@ui-ux-pro-max-skill", "impeccable@impeccable"]))
            self.assertEqual(set(settings["extraKnownMarketplaces"]), {"ui-ux-pro-max-skill", "impeccable"})
            self.assertEqual("permissions" in settings, level != "minimal")
        off = Path(self._tmp.name) / "off"
        render(off, level="standard", skills=None)
        self.assertNotIn("enabledPlugins", json.loads((off / ".claude/settings.json").read_text(encoding="utf-8")))

    def test_skills_selection_enables_only_chosen_plugins(self) -> None:
        render(self.out, level="minimal", skills="context7,impeccable")
        settings = json.loads((self.out / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(settings["enabledPlugins"]),
                         ["context7@claude-plugins-official", "impeccable@impeccable"])
        self.assertEqual(set(settings["extraKnownMarketplaces"]), {"impeccable"})
        official = Path(self._tmp.name) / "official"
        render(official, level="minimal", skills="code-review")
        settings = json.loads((official / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertNotIn("extraKnownMarketplaces", settings)
        none = Path(self._tmp.name) / "none"
        self.assertEqual(render(none, level="minimal", skills="none")["created"], ["CLAUDE.md"])
        bad = subprocess.run([sys.executable, str(RENDER), "--harness-file", str(HARNESS_FILE), "--name", "demo", "--out", str(Path(self._tmp.name) / "bad"),
                              "--skills", "nope"], capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("unknown skill", bad.stderr)

    def test_default_skills_merge_keeps_user_plugin_choices(self) -> None:
        (self.out / ".claude").mkdir(parents=True)
        mine = {"enabledPlugins": {"context7@claude-plugins-official": False}}
        (self.out / ".claude/settings.json").write_text(json.dumps(mine), encoding="utf-8")
        render(self.out, level="minimal")
        proposed = json.loads((self.out / ".claude/settings.json.scaffold-proposed").read_text(encoding="utf-8"))
        self.assertIs(proposed["enabledPlugins"]["context7@claude-plugins-official"], False)
        self.assertIs(proposed["enabledPlugins"]["impeccable@impeccable"], True)

    def test_block_deploy_hook(self) -> None:
        render(self.out, level="standard", team=True)
        script = self.out / ".claude/hooks/block_deploy.py"

        def run(command: str) -> int:
            env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.out)}
            return subprocess.run([sys.executable, str(script)], input=json.dumps({"tool_input": {"command": command}}),
                                  text=True, capture_output=True, env=env).returncode

        for blocked in ("alembic upgrade head", "npx prisma migrate deploy", "vercel deploy --prod",
                        "terraform apply -auto-approve", "uv run alembic upgrade head", "python manage.py migrate",
                        "npm publish", "kubectl apply -f x.yaml", "npm --prefix apps/web publish",
                        "uv --directory apps/api publish", "npm --prefix=apps/web publish"):
            self.assertEqual(run(blocked), 2, blocked)
        for allowed in ("npm test", "uv run pytest", "alembic revision --autogenerate -m x", "git status",
                        "ruff check .", "alembic history", "npm --prefix apps/web test"):
            self.assertEqual(run(allowed), 0, allowed)
        config = self.out / ".claude/hooks/config.json"
        data = json.loads(config.read_text(encoding="utf-8"))
        data["blockedCommands"] = [r"\bmake\s+ship\b"]
        config.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(run("make ship"), 2)
        self.assertEqual(subprocess.run([sys.executable, str(script)], input="garbage", text=True,
                                        capture_output=True).returncode, 0)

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

    def test_a_config_with_the_wrong_structure_does_not_block_everything(self) -> None:
        """The safety hooks block when they crash, so a crash here would lock the user out."""
        render(self.out, team=True)
        config = self.out / ".claude/hooks/config.json"
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.out)}
        for text in ("[]", "null", "{", '{"protected": null, "blockedCommands": null}', '{"protected": "*", "blockedCommands": "."}',
                     '{"protected": [1, "vendor/*"], "blockedCommands": [1, "make ship"]}'):
            config.write_text(text, encoding="utf-8")
            last = "vendor" in text  # the valid entries next to a broken one still count
            for script, tool_input, code in (("protect_paths.py", {"file_path": "a.py"}, 0), ("protect_paths.py", {"file_path": ".env"}, 2),
                                             ("protect_paths.py", {"file_path": "vendor/a.js"}, 2 if last else 0),
                                             ("block_deploy.py", {"command": "ls"}, 0), ("block_deploy.py", {"command": "npm publish"}, 2),
                                             ("block_deploy.py", {"command": "make ship"}, 2 if last else 0)):
                done = subprocess.run([sys.executable, str(self.out / ".claude/hooks" / script)], text=True, capture_output=True,
                                      input=json.dumps({"tool_input": tool_input}), env=env)
                self.assertEqual(done.returncode, code, (text, script, tool_input, done.stderr))

    def test_format_hook_runs_the_configured_command(self) -> None:
        render(self.out)
        marker = self.out / "formatted.txt"
        python, marker_path = Path(sys.executable).as_posix(), marker.as_posix()  # shlex treats backslashes as escapes
        config = {"formatFile": {"run": f"{python} -c \"import sys; open({marker_path!r}, 'w').write(sys.argv[1])\" {{file}}",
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

    def test_hook_command_runs_through_a_posix_shell(self) -> None:
        """Claude Code runs hook commands in sh (Git Bash on Windows): the launcher must find Python."""
        shell = shutil.which("bash") or shutil.which("sh")
        if not shell:
            self.skipTest("no POSIX shell on this machine")
        render(self.out)
        settings = json.loads((self.out / ".claude/settings.json").read_text(encoding="utf-8"))
        command = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        env = {**os.environ, "CLAUDE_PROJECT_DIR": self.out.as_posix()}
        for file_path, expected in ((".env", 2), ("README.md", 0)):
            result = subprocess.run([shell, "-c", command], input=json.dumps({"tool_input": {"file_path": file_path}}),
                                    text=True, capture_output=True, env=env, cwd=self.out)
            self.assertEqual(result.returncode, expected, (file_path, result.stderr))

    def test_hook_matching_ignores_case_and_backslashes(self) -> None:
        render(self.out)
        cases = [".ENV", "Package-Lock.json"] + (["sub\\.env.local"] if os.name == "nt" else [])
        for file_path in cases:
            self.assertEqual(run_hook(self.out, "protect_paths.py", file_path).returncode, 2, file_path)

    def test_rendered_files_use_lf_line_endings(self) -> None:
        render(self.out)
        for path in (self.out / ".claude").rglob("*"):
            if path.is_file():
                self.assertNotIn(b"\r\n", path.read_bytes(), str(path))

    def test_healthy_hints_reach_the_definition_of_done(self) -> None:
        render(self.out)
        self.assertIn("healthy output", (self.out / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_format_hook_uses_the_formatter_of_the_edited_app(self) -> None:
        """A list of formatters, each with a folder: projects with a monorepo layout from 0.5.1 to 0.7.0 have one."""
        render(self.out)
        script = self.out / "mark.py"
        script.write_text("import sys,os; open(sys.argv[1], 'w').write(os.path.basename(os.getcwd()))", encoding="utf-8")
        run = f'"{Path(sys.executable).as_posix()}" "{script.as_posix()}" {{file}}'
        config = {"formatFile": [{"run": run, "extensions": [ext], "cwd": f"apps/{app}"} for app, ext in (("api", ".py"), ("web", ".ts"))]}
        (self.out / ".claude/hooks/config.json").write_text(json.dumps(config), encoding="utf-8")
        for rel, expected in (("apps/api/a.py", "api"), ("apps/web/a.ts", "web"), ("a.py", "untouched"), ("apps/web/a.py", "untouched")):
            target = self.out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("untouched", encoding="utf-8")
            self.assertEqual(run_hook(self.out, "format_on_edit.py", str(target)).returncode, 0, rel)
            self.assertEqual(target.read_text(encoding="utf-8"), expected, rel)

    def test_scripts_with_union_annotations_load_on_python_39(self) -> None:
        for path in [*ROOT.glob("scripts/*.py"), *ROOT.glob("skills/**/*.py")]:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            annotations = [a.annotation for a in ast.walk(tree) if isinstance(a, ast.arg) and a.annotation]
            annotations += [f.returns for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.returns]
            union = any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr)
                        for a in annotations for n in ast.walk(a))
            postponed = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" for n in tree.body)
            with self.subTest(path=path.name):
                self.assertTrue(postponed or not union, f"{path.name} needs `from __future__ import annotations`")

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "check_harness.py needs pyyaml")
    def test_every_level_passes_the_harness_check(self) -> None:
        for level in ("standard", "full"):
            for team in (False, True):
                out = Path(self._tmp.name) / f"{level}-{team}"
                render(out, level=level, team=team)
                done = subprocess.run([sys.executable, str(ROOT / "scripts/check_harness.py"), str(out)], capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
