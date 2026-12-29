"""Offline tests for retrofit mode: inspect_project.py + render_harness.py on small fixture projects.

Run: python3 -m unittest discover -s tests -v   (standard library only, no network)
"""

import hashlib
import json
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
def vite_pkg(vite: str = "^8.0.0", react: str = "^19.0.0") -> str:
    return json.dumps({"name": "web", "scripts": {"dev": "vite", "lint": "eslint ."},
                       "dependencies": {"react": react}, "devDependencies": {"vite": vite}})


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

    def test_react_vite_uses_the_react_spa_blueprint(self) -> None:
        write(self.dir, {"package.json": vite_pkg()})
        report = run("inspect_project.py", str(self.dir))
        self.assertEqual(report["stack"]["blueprint"], "react-spa")
        self.assertEqual(report["stack"]["notes"], [])
        self.assertEqual(report["devUrl"], "http://localhost:5173")

    def test_older_vite_or_react_gets_a_note(self) -> None:
        for versions in ({"vite": "^6.0.0"}, {"react": "^18.3.0"}):
            write(self.dir, {"package.json": vite_pkg(**versions)})
            self.assertTrue(run("inspect_project.py", str(self.dir))["stack"]["notes"], versions)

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

    def test_signals_list_configuration_without_reading_secrets(self) -> None:
        write(self.dir, {
            "package.json": json.dumps({"scripts": {}, "devDependencies": {"prettier": "^3"}}),
            ".env": "TOKEN=do-not-print\n", "apps/web/.env.local": "", ".envrc": "",
            "db/migrations/001.sql": "", "vendor/lib/.env": "", "src/__generated__/api.ts": "", "node_modules/x/.env": "",
            "src/__pycache__/a.pyc": "",
            ".github/workflows/ci.yml": "      - run: |\n          set -e\n          for a in x y; do\n"
                                        "            tool --name \\\n              $a\n          done\n",
            ".claude/worktrees/copy/.env": "", "CLAUDE.local.md": "", ".mcp.json": "{}", ".worktreeinclude": "",
        })
        report = run("inspect_project.py", str(self.dir))
        signals = report["signals"]
        self.assertEqual(signals["envFiles"], [".env", "apps/web/.env.local"])
        self.assertEqual(signals["migrations"], ["db/migrations"])
        self.assertEqual(signals["generatedDirs"], ["node_modules", "src/__generated__", "vendor"])
        self.assertEqual(signals["formatters"], ["prettier"])
        self.assertEqual(signals["ciCommands"], ["tool --name $a"])
        self.assertEqual(signals["truncated"], [])
        self.assertEqual(report["harnessFiles"], ["CLAUDE.local.md", ".mcp.json", ".worktreeinclude", ".github/workflows"])
        self.assertNotIn("do-not-print", json.dumps(report))
        self.assertNotIn("tree", report)

    def test_report_size_stays_within_budget(self) -> None:
        files = {f"pkg{i:03}/{name}": "" for i in range(200) for name in (".env.local", "migrations/1.sql", "dist/a.js")}
        files["Makefile"] = "".join(f"target-{i}:\n\techo\n" for i in range(200))
        files[".github/workflows/ci.yml"] = "".join(f"      - run: tool {i} {'x' * 500}\n" for i in range(200))
        write(self.dir, files)
        report = run("inspect_project.py", str(self.dir))
        self.assertLess(len(json.dumps(report, indent=2)), 10_000)
        self.assertEqual(report["signals"]["truncated"],
                         ["generatedDirs", "envFiles", "migrations", "ciCommands", "makeTargets"])

    def verify_of(self, files: dict[str, str]) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            return [v["run"] for v in run("inspect_project.py", str(write(Path(tmp), files)))["verify"]]

    def test_checks_are_never_invented(self) -> None:
        toml = '[project]\nname = "x"\n'
        self.assertEqual(self.verify_of({"pyproject.toml": toml, "tests/test_a.py": "import unittest\n"}), [])
        for declared in ({"requirements-dev.txt": "pytest==8\n"}, {"pytest.ini": "[pytest]\n"}, {"tests/conftest.py": ""},
                         {"setup.cfg": "[tool:pytest]\n"}):
            self.assertEqual(self.verify_of({"pyproject.toml": toml, **declared}), ["python -m pytest"], declared)

    def test_java_uses_the_wrapper_only_when_it_exists(self) -> None:
        self.assertEqual(self.verify_of({"pom.xml": ""}), ["mvn test", "mvn -DskipTests package"])
        self.assertEqual(self.verify_of({"pom.xml": "", "mvnw": ""}), ["./mvnw test", "./mvnw -DskipTests package"])
        self.assertEqual(self.verify_of({"build.gradle.kts": ""}), ["gradle test", "gradle build -x test"])

    def test_makefile_targets_fill_missing_checks(self) -> None:
        makefile = "SRC := src\nMODE ::= x\n.PHONY: lint test\nlint fmt: deps\n\truff .\ntest::\n\tpytest\nbuild:\n\tdocker build .\n"
        self.assertEqual(self.verify_of({"Makefile": makefile}), ["make lint", "make test", "make build"])
        # The project's own scripts win, and `make build` is often a container build: not a check for a known stack.
        package = json.dumps({"scripts": {"lint": "eslint ."}})
        self.assertEqual(self.verify_of({"Makefile": makefile, "package.json": package}), ["npm run lint", "make test"])

    def test_ci_commands_fill_missing_checks(self) -> None:
        def ci(*steps: str) -> dict[str, str]:
            return {"pyproject.toml": '[project]\nname = "x"\n',
                    ".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n" + "".join(steps)}

        self.assertEqual(self.verify_of(ci("      - run: |\n          pip install pytest mypy\n          mypy src\n\n",
                                           "      - name: Test\n        run: python -m unittest discover -s tests\n")),
                         ["mypy src", "python -m unittest discover -s tests"])
        for unsafe in ("run: pip install pytest", "run: echo pytest", "run: pytest ${{ matrix.args }}", "run: pytest || true",
                       "run: |\n          cd api\n          pytest", "run: pytest\n        working-directory: api",
                       "run: ruff check --fix ."):
            self.assertEqual(self.verify_of(ci(f"      - {unsafe}\n")), [], unsafe)

    def test_agents_md_imports_and_warnings(self) -> None:
        def inspect(**files: str) -> tuple[list, str]:
            names = {"agents": "AGENTS.md", "dot_agents": ".claude/AGENTS.md", "claude": "CLAUDE.md",
                     "dot_claude": ".claude/CLAUDE.md", "local": "CLAUDE.local.md"}
            with tempfile.TemporaryDirectory() as tmp:
                report = run("inspect_project.py", str(write(Path(tmp), {names[k]: v for k, v in files.items()})))
            return report["agentsImports"], " ".join(report["warnings"])

        self.assertEqual(inspect(claude="x"), ([], ""))
        self.assertEqual(inspect(agents="x"), (["AGENTS.md"], ""))
        self.assertEqual(inspect(agents="x", dot_agents="y"), (["AGENTS.md", ".claude/AGENTS.md"], ""))
        self.assertEqual(inspect(agents="x", claude="# Rules\n@AGENTS.md\n"), (["AGENTS.md"], ""))
        self.assertEqual(inspect(agents="x", dot_claude="@../AGENTS.md\n"), ([], ""))
        for own in ({"claude": "see `@AGENTS.md`"}, {"dot_claude": "x"}):  # a code span is not an import
            imports, warning = inspect(agents="x", **own)
            self.assertEqual(imports, [])
            self.assertIn("does not read AGENTS.md", warning)
        imports, warning = inspect(agents="x", local="mine")
        self.assertEqual(imports, ["AGENTS.md"])
        self.assertIn("CLAUDE.local.md", warning)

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

    def test_react_vite_gotchas_do_not_describe_the_template(self) -> None:
        write(self.dir, {"package.json": vite_pkg()})
        run("inspect_project.py", str(self.dir), "--emit-harness", str(self.harness))
        gotchas = " ".join(json.loads(self.harness.read_text(encoding="utf-8"))["gotchas"])
        self.assertIn("VITE_", gotchas)
        for template_only in ("TaskStore", "oxlint", "erasableSyntaxOnly", "Zod"):
            self.assertNotIn(template_only, gotchas)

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
