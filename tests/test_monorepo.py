"""Offline tests for the monorepo layout (`render_harness.py --app`). Standard library only."""

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RENDER = ROOT / "skills/scaffold/scripts/render_harness.py"
BLUEPRINTS = ROOT / "skills/scaffold/blueprints"
PAIRS = ("fastapi", "nestjs-api")


def run_render(out: Path, api: str = "fastapi", arch: str = "layered", level: str = "full",
               *extra: str, apps: tuple = ()) -> subprocess.CompletedProcess:
    apps = apps or (f"api={BLUEPRINTS / api}", f"web={BLUEPRINTS / 'react-spa'}")
    cmd = [sys.executable, str(RENDER), "--arch", arch, "--level", level, "--name", "demo",
           "--today", "2026-01-01", "--out", str(out), *extra]
    for app in apps:
        cmd += ["--app", app]
    return subprocess.run(cmd, capture_output=True, text=True)


def files(out: Path) -> dict:
    return {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8") for p in out.rglob("*") if p.is_file()}


class MonorepoTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def render(self, *args, **kwargs) -> dict:
        out = self.tmp / "out"
        done = run_render(out, *args, **kwargs)
        self.assertEqual(done.returncode, 0, done.stderr)
        return files(out)

    def test_root_and_app_context_files(self) -> None:
        rendered = self.render()
        root = rendered["CLAUDE.md"]
        self.assertIn("uv --directory apps/api run pytest", root)
        self.assertIn("npm --prefix apps/web test", root)
        self.assertIn("apps/api/CLAUDE.md", root)
        self.assertNotIn("cd apps/", root)
        self.assertLess(len(root.splitlines()), 150)
        self.assertIn("uv run pytest", rendered["apps/api/CLAUDE.md"])
        self.assertIn("erasableSyntaxOnly", rendered["apps/web/CLAUDE.md"])
        self.assertNotIn("erasableSyntaxOnly", rendered["apps/api/CLAUDE.md"])
        self.assertNotIn("apps/api/.claude/settings.json", rendered)

    def test_settings_allow_prefixed_commands_and_deny_app_secrets(self) -> None:
        rendered = self.render(api="nestjs-api")
        permissions = json.loads(rendered[".claude/settings.json"])["permissions"]
        self.assertIn("Bash(npm --prefix apps/api run lint)", permissions["allow"])
        self.assertIn("Bash(npm --prefix apps/web run lint)", permissions["allow"])
        self.assertFalse([a for a in permissions["allow"] if "npx" in a or a == "Bash(npm test)"])
        for rule in ("Read(./.env)", "Read(./apps/api/.env)", "Read(./apps/web/.env)",
                     "Bash(npx drizzle-kit push*)"):
            self.assertIn(rule, permissions["deny"])
        config = json.loads(rendered[".claude/hooks/config.json"])
        self.assertEqual({f["cwd"] for f in config["formatFile"]}, {"apps/api", "apps/web"})

    def test_every_pair_arch_and_level_renders_clean_and_deterministic(self) -> None:
        for api in PAIRS:
            for arch in ("layered", "modular-monolith"):
                for level in ("minimal", "standard", "full"):
                    with self.subTest(api=api, arch=arch, level=level):
                        renders = []
                        for run in ("a", "b"):
                            out = self.tmp / f"{api}-{arch}-{level}-{run}"
                            done = run_render(out, api, arch, level, "--team")
                            self.assertEqual(done.returncode, 0, done.stderr)
                            renders.append(files(out))
                        self.assertEqual(renders[0], renders[1])
                        for rel, text in renders[0].items():
                            self.assertNotIn("<!-- if:", text, rel)
                            self.assertNotIn("{{", text.replace("{file}", ""), rel)
                        self.assertIn("/apps/api/", renders[0][".github/CODEOWNERS"])

    def test_format_hook_uses_the_formatter_of_the_edited_app(self) -> None:
        self.render()
        out = self.tmp / "out"
        config = out / ".claude/hooks/config.json"
        data = json.loads(config.read_text(encoding="utf-8"))
        marker = "import sys,os; open(sys.argv[1], 'w').write(os.path.basename(os.getcwd()))"
        script = out / "mark.py"
        script.write_text(marker, encoding="utf-8")
        python, mark = sys.executable.replace("\\", "/"), script.as_posix()
        for entry, extension in zip(data["formatFile"], (".py", ".ts")):
            entry["run"], entry["extensions"] = f'"{python}" "{mark}" {{file}}', [extension]
        config.write_text(json.dumps(data), encoding="utf-8")
        for rel, expected in (("apps/api/a.py", "api"), ("apps/web/a.ts", "web"), ("a.py", "untouched"),
                              ("apps/web/a.py", "untouched")):
            with self.subTest(rel=rel):
                target = out / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("untouched", encoding="utf-8")
                env = {**os.environ, "CLAUDE_PROJECT_DIR": str(out)}
                done = subprocess.run([sys.executable, str(out / ".claude/hooks/format_on_edit.py")], env=env,
                                      input=json.dumps({"tool_input": {"file_path": str(target)}}),
                                      text=True, capture_output=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(target.read_text(encoding="utf-8"), expected)

    def test_ci_has_one_job_per_app_without_path_filters(self) -> None:
        workflow = self.render("fastapi", "layered", "full", "--ci")[".github/workflows/ci.yml"]
        self.assertIn("\n  api:\n", workflow)
        self.assertIn("\n  web:\n", workflow)
        self.assertEqual(workflow.count("\njobs:\n"), 1)
        for app in ("api", "web"):
            self.assertIn(f"working-directory: apps/{app}\n", workflow)
        self.assertIn("cache-dependency-path: apps/web/package-lock.json", workflow)
        self.assertNotIn("paths:", workflow)

    def test_ci_only_when_asked(self) -> None:
        self.assertNotIn(".github/workflows/ci.yml", self.render())

    def test_lock_keeps_apps_and_upgrade_uses_them(self) -> None:
        out = self.tmp / "out"
        self.render()
        lock = {"mode": "greenfield", "project": "demo", "apps": {"api": "fastapi", "web": "react-spa"},
                "choices": {"stack": "fastapi", "architecture": "layered", "layout": "monorepo",
                            "database": "sqlite", "harness": "full"},
                "files": {"created": ["CLAUDE.md"], "proposed": []}}
        scripts = ROOT / "skills/scaffold/scripts"
        subprocess.run([sys.executable, str(scripts / "write_lock.py"), "--out", str(out)], input=json.dumps(lock),
                       text=True, capture_output=True, check=True)
        written = json.loads((out / "scaffold.lock.json").read_text(encoding="utf-8"))
        self.assertEqual(written["apps"], lock["apps"])
        self.assertEqual(written["choices"]["layout"], "monorepo")
        (out / "apps/web/CLAUDE.md").unlink()
        (out / "REVIEW.md").unlink()
        done = subprocess.run([sys.executable, str(scripts / "upgrade_project.py"), str(out)], text=True,
                              capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(sorted(result["created"]), ["REVIEW.md", "apps/web/CLAUDE.md"])
        self.assertIn("# demo: web app", (out / "apps/web/CLAUDE.md").read_text(encoding="utf-8"))
        self.assertIn("uv --directory apps/api", (out / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_a_non_sqlite_database_is_rejected(self) -> None:
        for db in ("postgres", "none"):
            with self.subTest(db=db):
                done = run_render(self.tmp / db, "fastapi", "layered", "full", "--db", db)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("SQLite only", done.stderr)

    def test_deploy_guard_sees_through_the_app_folder_flags(self) -> None:
        self.render("fastapi", "layered", "standard", "--team")
        out = self.tmp / "out"
        for command, code in (("npm --prefix apps/web publish", 2), ("uv --directory apps/api publish", 2),
                              ("npm --prefix=apps/web publish", 2), ("npm --prefix apps/web test", 0)):
            with self.subTest(command=command):
                done = subprocess.run([sys.executable, str(out / ".claude/hooks/block_deploy.py")],
                                      input=json.dumps({"tool_input": {"command": command}}), text=True,
                                      capture_output=True, env={**os.environ, "CLAUDE_PROJECT_DIR": str(out)})
                self.assertEqual(done.returncode, code, done.stderr)

    def test_scripts_with_union_annotations_load_on_python_39(self) -> None:
        for path in [*ROOT.glob("scripts/*.py"), *ROOT.glob("skills/**/*.py")]:
            if "blueprints" in path.parts:
                continue  # generated projects run on their own Python version
            tree = ast.parse(path.read_text(encoding="utf-8"))
            annotations = [a.annotation for a in ast.walk(tree) if isinstance(a, ast.arg) and a.annotation]
            annotations += [f.returns for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.returns]
            union = any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr)
                        for a in annotations for n in ast.walk(a))
            postponed = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" for n in tree.body)
            with self.subTest(path=path.name):
                self.assertTrue(postponed or not union, f"{path.name} needs `from __future__ import annotations`")

    def test_protected_paths_get_the_app_prefix(self) -> None:
        copies = {name: self.tmp / "bp" / name for name in ("fastapi", "react-spa")}
        for name, copy in copies.items():
            shutil.copytree(BLUEPRINTS / name, copy)
        harness = copies["fastapi"] / "harness.json"
        data = json.loads(harness.read_text(encoding="utf-8")) | {"protectedPaths": ["/migrations/**"]}
        harness.write_text(json.dumps(data), encoding="utf-8")
        rendered = self.render(apps=(f"api={copies['fastapi']}", f"web={copies['react-spa']}"))
        config = json.loads(rendered[".claude/hooks/config.json"])
        self.assertEqual(config["protected"], ["apps/api/migrations/**"])

    def test_an_unsupported_pair_is_rejected(self) -> None:
        for api, web in (("fastapi", "nextjs-fullstack"), ("nextjs-fullstack", "react-spa")):
            with self.subTest(api=api, web=web):
                done = run_render(self.tmp / "pair", apps=(f"api={BLUEPRINTS / api}", f"web={BLUEPRINTS / web}"))
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("supported pairs", done.stderr)

    def test_upgrade_explains_a_monorepo_lock_without_apps(self) -> None:
        out = self.tmp / "out"
        out.mkdir()
        lock = {"lockVersion": 1, "mode": "greenfield", "project": {"name": "demo"}, "generator": {"version": "0.5.1"},
                "choices": {"architecture": "layered", "layout": "monorepo", "harness": "full"},
                "files": {"created": [], "proposed": []}}
        (out / "scaffold.lock.json").write_text(json.dumps(lock), encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "skills/scaffold/scripts/upgrade_project.py"), str(out)],
                              text=True, capture_output=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("`apps`", done.stderr)

    def test_node_apps_install_with_ci_from_the_root(self) -> None:
        # `npm --prefix <dir> install` without a package fails with ENOENT (npm 10, Windows).
        rendered = self.render(api="nestjs-api")
        allow = json.loads(rendered[".claude/settings.json"])["permissions"]["allow"]
        for app in ("api", "web"):
            self.assertIn(f"`npm --prefix apps/{app} ci`", rendered["CLAUDE.md"])
            self.assertIn(f"Bash(npm --prefix apps/{app} ci)", allow)
            self.assertNotIn(f"`npm --prefix apps/{app} install`", rendered["CLAUDE.md"])
            self.assertIn(f"`npm --prefix apps/{app} install <package>`", rendered["CLAUDE.md"])

    def test_bad_app_arguments_are_explained(self) -> None:
        for apps, expected in (((f"api={BLUEPRINTS / 'fastapi'}",), "api and web"),
                               (("api=nowhere", "web=nowhere"), "harness.json"),
                               (("db=x", "web=y"), "api and web")):
            with self.subTest(apps=apps):
                done = run_render(self.tmp / "bad", apps=apps)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(expected, done.stderr)
                self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main()
