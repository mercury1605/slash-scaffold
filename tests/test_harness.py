"""Offline tests for the rendered harness: hooks, settings merge, levels. Standard library only.

Run: python3 -m unittest discover -s tests -v
"""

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
BLUEPRINTS = ROOT / "skills/scaffold/blueprints"


def render(out: Path, blueprint: str = "fastapi", level: str = "standard", team: bool = False,
           default_skills: bool = True, skills: Optional[str] = None,
           agents: Optional[str] = None) -> dict:
    cmd = [sys.executable, str(RENDER), "--blueprint-dir", str(BLUEPRINTS / blueprint),
           "--arch", "layered", "--db", "sqlite", "--level", level, "--name", "demo", "--out", str(out)]
    if team:
        cmd.append("--team")
    if not default_skills:
        cmd.append("--no-default-skills")
    if skills is not None:
        cmd += ["--skills", skills]
    if agents is not None:
        cmd += ["--agents", agents]
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)


def run_hook(project: Path, script: str, file_path: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project)}
    payload = json.dumps({"tool_input": {"file_path": file_path}})
    return subprocess.run([sys.executable, str(project / ".claude/hooks" / script)], input=payload,
                          text=True, capture_output=True, env=env, cwd=project)


def load_renderer():
    spec = importlib.util.spec_from_file_location("render_harness", RENDER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HarnessTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.out = Path(self._tmp.name) / "demo"

    def test_levels_add_the_expected_files(self) -> None:
        created = set(render(self.out, level="minimal")["created"])
        self.assertEqual(created, {"CLAUDE.md", ".claude/settings.json"})
        self.assertEqual(set(render(Path(self._tmp.name) / "bare", level="minimal", default_skills=False)["created"]),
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

    def test_agents_value_is_normalised(self) -> None:
        mod = load_renderer()
        self.assertEqual(mod.parse_agents("claude"), [])
        self.assertEqual(mod.parse_agents(""), [])
        self.assertEqual(mod.parse_agents(" Antigravity, codex,,codex, claude "), ["codex", "antigravity"])
        with self.assertRaises(SystemExit) as ctx:
            mod.parse_agents("cursor")
        self.assertIn("codex", str(ctx.exception))

    def test_claude_only_render_has_no_other_agent_files(self) -> None:
        render(self.out, level="full", team=True, agents="claude")
        for rel in ("AGENTS.md", ".agents", "docs/agents.md"):
            self.assertFalse((self.out / rel).exists(), rel)
        self.assertIn("## Workflow with Claude Code", (self.out / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_other_agent_moves_shared_text_to_agents_md(self) -> None:
        render(self.out, level="full", team=True, agents="codex")
        shared = (self.out / "AGENTS.md").read_text(encoding="utf-8")
        claude = (self.out / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertTrue(claude.startswith("@AGENTS.md\n"))
        self.assertIn("## Workflow with Claude Code", claude)
        self.assertNotIn("## Definition of done", claude)
        self.assertIn("## Definition of done", shared)
        self.assertIn("## Things agents get wrong", shared)
        self.assertIn("lockfiles", shared)
        for text in (".claude/hooks", "/plan-feature", "/verify", "Workflow with Claude Code"):
            self.assertNotIn(text, shared)
        # block_deploy.py only stops Claude; writing migrations locally stays allowed
        self.assertRegex(shared, r"(?i)write and test migrations locally")
        self.assertRegex(shared, r"(?i)never run deploy.*migrations to a shared database")
        self.assertLess(len(shared.encode("utf-8")), 24_000)

    def test_agents_doc_lists_only_chosen_agents(self) -> None:
        render(self.out, agents="antigravity")
        doc = (self.out / "docs/agents.md").read_text(encoding="utf-8")
        self.assertIn("Antigravity", doc)
        self.assertNotIn("Codex", doc)

    def test_minimal_level_with_other_agent_names_no_missing_skill(self) -> None:
        render(self.out, level="minimal", agents="codex", default_skills=False)
        self.assertNotIn("skill", (self.out / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertNotIn("skill", (self.out / "docs/agents.md").read_text(encoding="utf-8").lower().split("claude only")[0])
        self.assertFalse((self.out / ".agents").exists())
        self.assertEqual((self.out / "CLAUDE.md").read_text(encoding="utf-8"), "@AGENTS.md\n")

    def test_minimal_agents_doc_claims_only_what_was_generated(self) -> None:
        render(self.out, level="minimal", agents="antigravity", default_skills=False)
        doc = (self.out / "docs/agents.md").read_text(encoding="utf-8")
        self.assertNotIn("hooks", doc)
        self.assertNotIn("verifier", doc)
        self.assertIn("Check it loaded", doc)

    def test_every_agent_combination_renders_clean_and_deterministic(self) -> None:
        for stack in ("fastapi", "nestjs-api", "nextjs-fullstack", "react-spa"):
            for level in ("minimal", "standard", "full"):
                for agents in ("codex", "antigravity", "codex,antigravity"):
                    with self.subTest(stack=stack, level=level, agents=agents):
                        renders = []
                        for run in ("a", "b"):
                            out = Path(self._tmp.name) / f"{stack}-{level}-{agents}-{run}"
                            data = json.loads((BLUEPRINTS / stack / "harness.json").read_text(encoding="utf-8"))
                            db = "sqlite" if "sqlite" in data["database"] else "none"
                            done = subprocess.run(
                                [sys.executable, str(RENDER), "--blueprint-dir", str(BLUEPRINTS / stack), "--arch",
                                 "layered", "--db", db, "--level", level, "--team", "--agents", agents, "--name",
                                 "demo", "--today", "2026-01-01", "--out", str(out)], capture_output=True, text=True)
                            self.assertEqual(done.returncode, 0, done.stderr)
                            renders.append({p.relative_to(out).as_posix(): p.read_text(encoding="utf-8")
                                            for p in out.rglob("*") if p.is_file()})
                        self.assertEqual(renders[0], renders[1])
                        for rel, text in renders[0].items():
                            self.assertNotIn("<!-- if:", text, rel)
                            self.assertNotIn("{{", text.replace("{file}", ""), rel)

    def test_skills_are_copied_with_portable_frontmatter(self) -> None:
        render(self.out, level="full", team=True, agents="codex,antigravity")
        skills = {p.parent.name: p.read_text(encoding="utf-8") for p in self.out.glob(".agents/skills/*/SKILL.md")}
        self.assertEqual(set(skills),
                         {"plan-feature", "verify", "metrics", "capture-intent", "postmortem", "verifier"})
        for name, text in skills.items():
            head = text.split("---\n")[1].strip().splitlines()
            self.assertEqual([line.split(":")[0] for line in head], ["name", "description"], name)
            self.assertNotIn("$ARGUMENTS", text, name)
            # slash commands exist only in Claude Code
            self.assertNotRegex(text, r"(^|[\s`(])/(plan-feature|verify|capture-intent|metrics|postmortem)\b", name)
            self.assertLess(len(text.encode("utf-8")), 24_000, name)
        self.assertIn("do not edit", skills["verifier"].lower())
        self.assertIn("new session", skills["verifier"].lower())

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
        render(off, level="standard", default_skills=False)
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
        bad = subprocess.run([sys.executable, str(RENDER), "--blueprint-dir", str(BLUEPRINTS / "fastapi"),
                              "--arch", "layered", "--name", "demo", "--out", str(Path(self._tmp.name) / "bad"),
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
                        "npm publish", "kubectl apply -f x.yaml"):
            self.assertEqual(run(blocked), 2, blocked)
        for allowed in ("npm test", "uv run pytest", "alembic revision --autogenerate -m x", "git status",
                        "ruff check .", "alembic history"):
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

    def test_database_is_only_guessed_when_unambiguous(self) -> None:
        data = json.loads((BLUEPRINTS / "fastapi/harness.json").read_text(encoding="utf-8"))
        del data["database"]["sqlite"]
        self.out.mkdir(parents=True, exist_ok=True)
        harness = self.out / "h.json"
        harness.write_text(json.dumps(data), encoding="utf-8")
        done = subprocess.run([sys.executable, str(RENDER), "--harness-file", str(harness), "--arch", "layered",
                               "--name", "demo", "--out", str(self.out / "o")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("--db", done.stderr)

    def test_git_metrics_script(self) -> None:
        if not shutil.which("git"):
            self.skipTest("git not installed")
        render(self.out)
        script = self.out / ".claude/scripts/git_metrics.py"
        run = lambda *a: subprocess.run(a, cwd=self.out, capture_output=True, text=True, check=True)  # noqa: E731
        empty = run(sys.executable, str(script))
        self.assertIn("No git metrics", empty.stdout)
        run("git", "init", "-q", "-b", "main")
        run("git", "config", "user.name", "Test"); run("git", "config", "user.email", "t@example.com")  # noqa: E702
        (self.out / "app.py").write_text("x = 1\n", encoding="utf-8")
        (self.out / "test_app.py").write_text("assert True\n", encoding="utf-8")
        run("git", "add", "app.py", "test_app.py")
        run("git", "commit", "-q", "-m", "feat: add app", "-m", "Co-Authored-By: Claude <noreply@anthropic.com>")
        (self.out / "app.py").write_text("x = 2\n", encoding="utf-8")
        run("git", "commit", "-q", "-am", "quick change")
        metrics = json.loads(run(sys.executable, str(script), "--json").stdout)
        self.assertEqual(metrics["commits"], 2)
        self.assertEqual(metrics["commits_touching_tests_pct"], 50.0)
        self.assertEqual(metrics["claude_coauthored_pct"], 50.0)
        self.assertEqual(metrics["conventional_subjects_pct"], 50.0)
        self.assertIn("Commits: 2", run(sys.executable, str(script)).stdout)

    def test_blueprints_have_healthy_hints_and_valid_optional_keys(self) -> None:
        for blueprint in ("fastapi", "nextjs-fullstack", "nestjs-api"):
            data = json.loads((BLUEPRINTS / blueprint / "harness.json").read_text(encoding="utf-8"))
            self.assertTrue(all(step.get("healthy") for step in data["verify"]), blueprint)
        render(self.out, blueprint="nextjs-fullstack")
        self.assertIn("healthy output", (self.out / "CLAUDE.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
