"""Offline tests for retrofit mode: inspect_project.py + render_harness.py on small fixture projects.

Run: python3 -m unittest discover -s tests -v   (standard library only, no network)
"""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills/scaffold/scripts"
BLUEPRINTS = ROOT / "skills/scaffold/blueprints"


def write(base: Path, files: dict[str, str]) -> Path:
    for rel, content in files.items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return base


def snapshot(base: Path) -> dict[str, str]:
    return {
        p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(base.rglob("*")) if p.is_file()
    }


def run(script: str, *args: str) -> dict:
    out = subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


NEXT_PKG = {
    "name": "shop", "private": True,
    "scripts": {"dev": "next dev", "build": "next build", "lint": "eslint", "test": "vitest run"},
    "dependencies": {"next": "15.1.0", "react": "19.0.0"},
    "devDependencies": {"typescript": "^5", "vitest": "^2"},
}
PY_TOML = """[project]
name = "api"
requires-python = ">=3.12"
dependencies = ["fastapi", "sqlmodel"]

[dependency-groups]
dev = ["pytest", "ruff", "mypy"]

[tool.ruff]
line-length = 100
"""


class InspectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_empty_and_readme_only_are_greenfield(self) -> None:
        write(self.dir, {"README.md": "# hi\n", "LICENSE": "MIT\n"})
        (self.dir / ".git").mkdir()
        self.assertEqual(run("inspect_project.py", str(self.dir))["mode"], "greenfield")

    def test_lock_file_means_already_scaffolded(self) -> None:
        write(self.dir, {"scaffold.lock.json": "{}", "package.json": "{}"})
        self.assertEqual(run("inspect_project.py", str(self.dir))["mode"], "already-scaffolded")

    def test_nextjs_detection_commands_and_old_version_note(self) -> None:
        write(self.dir, {"package.json": json.dumps(NEXT_PKG), "pnpm-lock.yaml": "", "tsconfig.json": "{}",
                         "src/app/page.tsx": "", "src/services/x.ts": "", "src/controllers/y.ts": ""})
        report = run("inspect_project.py", str(self.dir))
        self.assertEqual(report["mode"], "retrofit")
        self.assertEqual(report["stack"]["id"], "nextjs")
        self.assertEqual(report["stack"]["language"], "TypeScript")
        self.assertEqual(report["packageManager"], "pnpm")
        self.assertEqual(report["commands"]["lint"], "pnpm lint")
        self.assertEqual(report["commands"]["test"], "pnpm test")
        self.assertIsNone(report["commands"]["typecheck"])  # not defined in package.json: never invented
        self.assertEqual([v["name"] for v in report["verify"]], ["lint", "test", "build"])
        self.assertEqual(report["architecture"]["guess"], "layered")
        self.assertTrue(report["stack"]["notes"], "Next.js 15 should warn that blueprint gotchas target 16")

    def test_fastapi_detection(self) -> None:
        write(self.dir, {"pyproject.toml": PY_TOML, "uv.lock": "", "app/main.py": "", "app/modules/billing/router.py": ""})
        report = run("inspect_project.py", str(self.dir))
        self.assertEqual(report["stack"]["blueprint"], "fastapi")
        self.assertEqual(report["packageManager"], "uv")
        self.assertEqual(report["commands"]["dev"], "uv run fastapi dev app/main.py")
        self.assertEqual([v["run"] for v in report["verify"]],
                         ["uv run ruff format --check .", "uv run ruff check .", "uv run mypy .", "uv run pytest"])
        self.assertEqual(report["architecture"]["guess"], "modular-monolith")

    def test_unknown_stack_and_no_commands(self) -> None:
        write(self.dir, {"notes.txt": "hello"})
        report = run("inspect_project.py", str(self.dir))
        self.assertEqual(report["mode"], "retrofit")
        self.assertIsNone(report["stack"]["id"])
        self.assertEqual(report["verify"], [])

    def test_go_project(self) -> None:
        write(self.dir, {"go.mod": "module x\n", "main.go": "package main\n"})
        report = run("inspect_project.py", str(self.dir))
        self.assertEqual(report["stack"]["id"], "go")
        self.assertEqual(report["commands"]["test"], "go test ./...")

    def test_inspection_is_read_only(self) -> None:
        write(self.dir, {"package.json": json.dumps(NEXT_PKG), "src/a.ts": ""})
        before = snapshot(self.dir)
        run("inspect_project.py", str(self.dir))
        self.assertEqual(snapshot(self.dir), before)


class RetrofitRenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "proj"
        self.harness = Path(self.tmp.name) / "harness.json"

    def retrofit(self, files: dict[str, str], *extra: str) -> dict:
        write(self.dir, files)
        run("inspect_project.py", str(self.dir), "--emit-harness", str(self.harness))
        return run("render_harness.py", "--harness-file", str(self.harness), "--arch", "existing", "--db", "existing",
                   "--level", "full", "--no-slice", "--name", "shop", "--out", str(self.dir), *extra)

    def test_existing_files_are_never_overwritten(self) -> None:
        files = {"package.json": json.dumps(NEXT_PKG), "src/services/a.ts": "export {}\n",
                 "CLAUDE.md": "# my own rules\n", "docs/architecture.md": "mine\n",
                 ".claude/settings.json": json.dumps({"permissions": {"allow": ["Bash(make *)"]}, "model": "opus"})}
        write(self.dir, files)
        before = snapshot(self.dir)
        run("inspect_project.py", str(self.dir), "--emit-harness", str(self.harness))
        out = run("render_harness.py", "--harness-file", str(self.harness), "--arch", "existing", "--db", "existing",
                  "--level", "full", "--no-slice", "--team", "--name", "shop", "--out", str(self.dir))
        after = snapshot(self.dir)
        for path, digest in before.items():
            self.assertEqual(after[path], digest, f"{path} was modified")
        for proposed in ("CLAUDE.md.scaffold-proposed", "docs/architecture.md.scaffold-proposed",
                         ".claude/settings.json.scaffold-proposed"):
            self.assertIn(proposed, out["proposed"])
        merged = json.loads((self.dir / ".claude/settings.json.scaffold-proposed").read_text())
        self.assertEqual(merged["model"], "opus")  # user setting kept
        self.assertIn("Bash(make *)", merged["permissions"]["allow"])  # user rule kept
        self.assertIn("Bash(npm run lint)", merged["permissions"]["allow"])  # project's real check command
        self.assertIn("Read(./.env)", merged["permissions"]["deny"])

    def test_rendered_claude_md_uses_real_commands_and_no_slice_claims(self) -> None:
        self.retrofit({"package.json": json.dumps(NEXT_PKG), "src/services/a.ts": "export {}\n",
                       "src/controllers/b.ts": "export {}\n"})
        claude_md = (self.dir / "CLAUDE.md").read_text()
        self.assertIn("`npm run lint`", claude_md)
        self.assertIn("`npm test`", claude_md)
        self.assertNotIn("golden slice", claude_md)
        self.assertNotIn("Problem Details", claude_md)
        self.assertNotIn("{{", claude_md)
        self.assertNotIn("<!--", claude_md)
        architecture = (self.dir / "docs/architecture.md").read_text()
        self.assertNotIn("create a task", architecture)
        self.assertIn("inferred from the existing code", architecture)
        skill = (self.dir / ".claude/skills/plan-feature/SKILL.md").read_text()
        self.assertNotIn("`tasks` feature", skill)

    def test_project_without_checks_gets_honest_definition_of_done(self) -> None:
        self.retrofit({"notes.txt": "hello"})
        claude_md = (self.dir / "CLAUDE.md").read_text()
        self.assertIn("No checks are configured yet", claude_md)
        settings = json.loads((self.dir / ".claude/settings.json").read_text())
        self.assertNotIn("Bash(None)", settings["permissions"]["allow"])

    def test_rerun_only_overwrites_own_proposals(self) -> None:
        self.retrofit({"package.json": json.dumps(NEXT_PKG), "CLAUDE.md": "# mine\n"})
        proposal = self.dir / "CLAUDE.md.scaffold-proposed"
        proposal.write_text("stale")
        run("render_harness.py", "--harness-file", str(self.harness), "--arch", "existing", "--db", "existing",
            "--level", "minimal", "--no-slice", "--name", "shop", "--out", str(self.dir))
        self.assertEqual((self.dir / "CLAUDE.md").read_text(), "# mine\n")
        self.assertNotEqual(proposal.read_text(), "stale")


    def test_existing_agents_md_is_kept(self) -> None:
        self.retrofit({"package.json": json.dumps(NEXT_PKG), "AGENTS.md": "# ours\n"})
        run("render_harness.py", "--harness-file", str(self.harness), "--arch", "existing", "--db", "existing",
            "--level", "minimal", "--no-slice", "--name", "shop", "--agents", "codex", "--out", str(self.dir))
        self.assertEqual((self.dir / "AGENTS.md").read_text(), "# ours\n")
        self.assertTrue((self.dir / "AGENTS.md.scaffold-proposed").exists())


    def test_rules_that_no_agent_would_see_are_reported(self) -> None:
        for existing, expected in (("AGENTS.md", "AGENTS.md.scaffold-proposed"), ("CLAUDE.md", "`@AGENTS.md`")):
            with self.subTest(existing=existing):
                self.tearDown_dir()
                result = self.retrofit({"package.json": json.dumps(NEXT_PKG), existing: "# ours\n"},
                                       "--agents", "codex")
                self.assertIn(expected, " ".join(result["notes"]))

    def test_nothing_to_report_on_a_clean_retrofit_or_a_rerun(self) -> None:
        files = {"package.json": json.dumps(NEXT_PKG)}
        for _ in range(2):
            self.assertNotIn("notes", self.retrofit(files, "--agents", "codex"))

    def tearDown_dir(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True)


class ValidationTests(unittest.TestCase):
    def test_incomplete_fallback_harness_is_rejected_with_a_clear_message(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "harness.json"
            bad.write_text(json.dumps({"stackName": "Elixir Phoenix", "verify": [{"name": "test"}]}))
            proc = subprocess.run([sys.executable, str(SCRIPTS / "render_harness.py"), "--harness-file", str(bad),
                                   "--arch", "x", "--db", "y", "--name", "n", "--out", str(Path(tmp) / "out")],
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("invalid harness data", proc.stderr)
            self.assertIn("verify[0] needs 'name' and 'run'", proc.stderr)
            self.assertFalse((Path(tmp) / "out").exists(), "nothing may be written for invalid input")

    def test_shipped_blueprints_are_valid(self) -> None:
        for stack in ("fastapi", "nextjs-fullstack", "nestjs-api", "react-spa"):
            with tempfile.TemporaryDirectory() as tmp:
                run("render_harness.py", "--blueprint-dir", str(BLUEPRINTS / stack), "--arch", "layered", "--db", "none",
                    "--level", "full", "--team", "--name", "n", "--out", tmp)


class LockFileTests(unittest.TestCase):
    RUN = {"mode": "retrofit", "project": "shop", "choices": {"stack": "nextjs", "harness": "standard"},
           "verify": {"status": "passed", "results": [{"step": "lint", "command": "npm run lint", "exitCode": 0, "attempts": 1}]},
           "files": {"created": ["CLAUDE.md"], "proposed": []}}

    def lock(self, out: Path, run: dict) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / "write_lock.py"), "--out", str(out)],
                              input=json.dumps(run), capture_output=True, text=True)

    def test_writes_documented_shape_and_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(self.lock(out, self.RUN).returncode, 0)
            lock = json.loads((out / "scaffold.lock.json").read_text())
            self.assertEqual(lock["lockVersion"], 1)
            self.assertEqual(lock["generator"]["name"], "slash-scaffold")
            self.assertIn("database", lock["choices"])  # missing optional choices become null
            self.assertIn("agents", lock["choices"])
            (out / "scaffold.lock.json").write_text("mine")
            self.assertEqual(self.lock(out, self.RUN).returncode, 0)
            self.assertEqual((out / "scaffold.lock.json").read_text(), "mine")
            self.assertTrue((out / "scaffold.lock.json.scaffold-proposed").exists())

    def test_rejects_passed_status_with_failing_result(self) -> None:
        bad = json.loads(json.dumps(self.RUN))
        bad["verify"]["results"][0]["exitCode"] = 1
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.lock(Path(tmp), bad)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("non-zero exitCode", proc.stderr)
            self.assertFalse((Path(tmp) / "scaffold.lock.json").exists())


if __name__ == "__main__":
    unittest.main()
