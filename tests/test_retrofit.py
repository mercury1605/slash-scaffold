"""Offline tests for retrofit mode: inspect_project.py + render_harness.py on small fixture projects.

Run: python3 -m unittest discover -s tests -v   (standard library only, no network)
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills/scaffold/scripts"
BLUEPRINTS = ROOT / "skills/scaffold/blueprints"
sys.path.insert(0, str(SCRIPTS))

import inspect_project  # noqa: E402
import render_harness  # noqa: E402
import write_lock  # noqa: E402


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

RULES = ".claude/rules/slash-scaffold.md"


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

    def inspect(self, files: dict[str, str]) -> dict:
        """In-process and without looking up tool versions, so many small projects stay fast."""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(inspect_project, "tool_version", return_value=None):
            return inspect_project.inspect(write(Path(tmp), files))

    def verify_of(self, files: dict[str, str]) -> list[str]:
        return [v["run"] for v in self.inspect(files)["verify"]]

    PYPROJECT = '[project]\nname = "x"\n'

    def ci(self, *steps: str) -> dict[str, str]:
        return {"pyproject.toml": self.PYPROJECT, ".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n" + "".join(steps)}

    def test_checks_are_never_invented(self) -> None:
        def verify(declared: dict[str, str]) -> list[str]:
            return self.verify_of({"pyproject.toml": self.PYPROJECT, **declared})

        self.assertEqual(verify({"tests/test_a.py": "import unittest\n"}), [])
        for declared in ({"requirements-dev.txt": "pytest==8\n"}, {"requirements/test.txt": "-r base.txt\npytest[x]>=8\n"},
                         {"requirements/dev.in": "pytest\n"}, {"requirements.txt": "\ufeffpytest\n"},
                         {"pytest.ini": "[pytest]\n"}, {"tests/conftest.py": ""}, {"tox.ini": "[pytest]\n"},
                         {"setup.cfg": "[tool:pytest]\n"}, {"Pipfile": '[dev-packages]\npytest = "*"\n'},
                         {"setup.py": "setup(extras_require={'dev': ['pytest>=8']})\n"},
                         {"tests/unit/test_a.py": "import pytest\n"}, {"tests/unit/conftest.py": ""},
                         {"tox.ini": "[testenv]\ndeps = pytest\n"}, {"requirements-dev.in": "pytest\n"},
                         {"setup.cfg": "[options.extras_require]\ndev = coverage; pytest\n"}):
            self.assertEqual(verify(declared), ["python -m pytest"], declared)

    def test_prose_and_docs_requirements_declare_nothing(self) -> None:
        for prose in ({"setup.py": "setup(description='A black box tester for flask apps',\n"
                                   "      classifiers=['Framework :: Django'])\n"},
                      {"requirements-dev.txt": "# pytest and mypy are not used here\n"},
                      {"setup.py": "setup(name='x', keywords=['black', 'pytest'])\n"},
                      {"setup.cfg": "[metadata]\nkeywords =\n    flake8\n    mypy\nname = x\n"},
                      {"requirements-docs.txt": "flask\n"}):
            report = self.inspect({"pyproject.toml": self.PYPROJECT, **prose})
            self.assertEqual((report["stack"]["id"], report["verify"]), ("python", []), prose)
        config = "[flake8]\n# not using black here\nmax-line-length = 100\n"
        self.assertEqual(self.verify_of({"pyproject.toml": self.PYPROJECT, "setup.cfg": config}), ["python -m flake8"])

    def test_malformed_package_json_does_not_crash(self) -> None:
        for content in ("[]", "null", "0", "{", '{"name": "x", "dependencies": null, "scripts": null}'):
            self.assertEqual(self.verify_of({"package.json": content}), [], content)

    def test_java_uses_the_wrapper_only_when_it_exists(self) -> None:
        self.assertEqual(self.verify_of({"pom.xml": ""}), ["mvn test", "mvn -DskipTests package"])
        self.assertEqual(self.verify_of({"pom.xml": "", "mvnw": ""}), ["./mvnw test", "./mvnw -DskipTests package"])
        self.assertEqual(self.verify_of({"build.gradle.kts": ""}), ["gradle test", "gradle build -x test"])

    def test_makefile_targets_fill_missing_checks(self) -> None:
        makefile = ("SRC := src\nMODE ::= x\n.PHONY: lint test\nlint fmt: deps\n\truff .\ntest::\n\tpytest\n"
                    "build:\n\tdocker build .\n")
        self.assertEqual(self.verify_of({"Makefile": makefile}), ["make lint", "make test", "make build"])
        # The project's own scripts win, and `make build` is often a container build: not a check for a known stack.
        package = json.dumps({"scripts": {"lint": "eslint ."}})
        self.assertEqual(self.verify_of({"Makefile": makefile, "package.json": package}), ["npm run lint", "make test"])

    def test_makefile_text_is_not_a_target(self) -> None:
        for makefile, targets in (
            ("define HELP\nRun lint and test first\nlint: runs the linter\nendef\nall:\n\techo\n", ["all"]),
            ("deploy:\nifdef PROD\n\tkubectl apply\nelse\n\techo run test\nendif\nclean:\n\trm -rf x\n", ["deploy", "clean"]),
            ("$(info lint: run it)\nvpath test src:lib\noverride define X\ntest: hi\nendef\n  define Y\nlint: hi\n  endef\nall:\n",
             ["all"]),
            ("DIRS = src \\\ntest \\\nlint\nall:\n\techo\n", ["all"]),
        ):
            report = self.inspect({"Makefile": makefile})
            self.assertEqual((report["signals"]["makeTargets"], report["verify"]), (targets, []), makefile)

    def test_ci_commands_fill_missing_checks(self) -> None:
        for steps, checks in (
            (["      - run: |\n          set -e\n          pip install pytest mypy\n          mypy src\n\n",
              "      - name: Test\n        run: python -m unittest discover -s tests\n"],
             ["mypy src", "python -m unittest discover -s tests"]),
            (["      - run: >\n          pytest\n          tests -v\n"], ["pytest tests -v"]),
            (["      - run: 'uv run ruff check .'\n", "      - run: npx prettier --check .\n", "      - run: npx tsc --noEmit\n"],
             ["npx prettier --check .", "uv run ruff check .", "npx tsc --noEmit"]),
            (["      - run: tox\n"], ["tox"]),
            (["      - run: pytest tests/test_tokenizer.py\n", "      - run: npx tsc -p tsconfig.json --noEmit\n"],
             ["npx tsc -p tsconfig.json --noEmit", "pytest tests/test_tokenizer.py"]),
            # the same command also runs in a subfolder first
            (["      - run: |\n          cd api\n          pytest\n", "      - run: pytest\n"], ["pytest"]),
        ):
            self.assertEqual(self.verify_of(self.ci(*steps)), checks, steps)

    def test_unclear_ci_commands_are_not_used(self) -> None:
        def block(*lines: str) -> str:
            return "|\n" + "".join(f"          {line}\n" for line in lines)

        for unsafe in (
            "pip install pytest", "echo pytest", "pytest ${{ matrix.args }}", "pytest || true", "pytest & sleep 1",
            "pytest; ./deploy.sh", "pytest > log", "pytest\n        working-directory: api", "ruff check --fix .",
            "ruff check --add-noqa .", "tox -e publish", "./pytest-deploy.sh", "pytest-deploy", "npx tsc", "npx tsc --watch",
            "npx tsc-alias", "mypy --install-types --non-interactive src", "pytest --snapshot-update", "pytest --version",
            "pytest --base-url=https://prod.example.com", "npx prettier --check . -w", "npx prettier --write --check .",
            "black .", "pytest tests/*", "pytest # unit tests", "pytest\n          --ignore=tests/live\n          tests",
            "pytest " + "a" * 200, "pytest ../other",
            block("cat > x.yml <<EOF", "- run: pytest nested", "EOF"),
            block("cd api", "pytest"), block("pushd api", "pytest"), block("mkdir -p b && cd b", "pytest"),
            block("set -e; cd api", "pytest"), block('docker run --rm app sh -c "', "pytest tests", '"'),
            block("ssh deploy@prod <<'EOF'", "pytest tests/smoke", "EOF"), block("if [ -d x ]; then", "pytest x", "fi"),
        ):
            self.assertEqual(self.verify_of(self.ci(f"      - run: {unsafe}\n")), [], unsafe)
        two = self.ci("      - run: pytest tests/smoke\n", "      - run: pytest\n")
        self.assertEqual(self.verify_of(two), [], "two candidates: the user decides")
        self.assertEqual(self.inspect(two)["signals"]["ciCommands"], ["pytest tests/smoke", "pytest"])

    def test_secrets_typed_into_a_workflow_are_not_reported(self) -> None:
        step = ("      - run: |\n          docker login -u bot -p hunter2\n          cat > .env <<EOF\n          name: hunter3\n"
                "          EOF\n          make deploy\n          mkdir -p build\n          mysql -uroot -phunter5 db\n"
                "          deploy --pass hunter6\n          cat <<'MY-EOF'\n          user: hunter7\n          MY-EOF\n      - run: pytest --token=hunter4\n")
        report = self.inspect(self.ci(step))
        self.assertEqual(report["signals"]["ciCommands"], ["cat > .env <<EOF", "make deploy", "mkdir -p build", "cat <<'MY-EOF'"])
        self.assertNotIn("hunter", json.dumps(report))

    def test_source_folders_named_env_or_vendor_are_searched(self) -> None:
        signals = self.inspect({"env/.env.prod": "", "src/modules/vendor/.env": "", "api/go.mod": "", "api/vendor/x/.env": "",
                                "venv39/pyvenv.cfg": "", "biome.json": "{}", "a/b/c/d/.env": "", "a/b/c/d/e/.env": ""})["signals"]
        self.assertEqual(signals["generatedDirs"], ["api/vendor", "venv39"])
        self.assertEqual(signals["envFiles"], ["a/b/c/d/.env", "env/.env.prod", "src/modules/vendor/.env"])
        self.assertEqual(signals["formatters"], ["biome"])

    def agents_md(self, **files: str) -> list:
        names = {"agents": "AGENTS.md", "dot_agents": ".claude/AGENTS.md", "claude": "CLAUDE.md",
                 "dot_claude": ".claude/CLAUDE.md", "local": "CLAUDE.local.md"}
        return self.inspect({names[key]: text for key, text in files.items()})["warnings"]

    def test_no_warning_while_agents_md_is_read(self) -> None:
        for files in ({"claude": "x"}, {"agents": "x"}, {"agents": "x", "dot_agents": "y"},
                      {"agents": "x", "local": "@AGENTS.md"}, {"agents": "x", "dot_claude": "@../AGENTS.md\n"}):
            self.assertEqual(self.agents_md(**files), [], files)
        for text in ("# Rules\n@AGENTS.md\n", "- see @AGENTS.md first", "@./AGENTS.md", "```\ncode\n```\n@AGENTS.md\n"):
            self.assertEqual(self.agents_md(agents="x", claude=text), [], text)

    def test_text_that_does_not_import_agents_md_gets_a_warning(self) -> None:
        for text in ("x", "see `@AGENTS.md`", "`see @AGENTS.md`", "`` @AGENTS.md ``", "```\n@AGENTS.md\n```\n",
                     "~~~\n@AGENTS.md\n~~~\n", "<!--\n@AGENTS.md\n-->\n", "@docs/AGENTS.md", "@../AGENTS.md",
                     "@AGENTS.md.bak", "me@AGENTS.md"):
            warnings = self.agents_md(agents="x", claude=text)
            self.assertEqual(len(warnings), 1, text)
            self.assertIn("the line `@AGENTS.md` to CLAUDE.md", warnings[0])
        for text in ("x", "@AGENTS.md"):  # paths start at the importing file
            self.assertIn("the line `@../AGENTS.md` to .claude/CLAUDE.md",
                          " ".join(self.agents_md(agents="x", dot_claude=text)), text)
        self.assertIn("the line `@AGENTS.md` to CLAUDE.local.md", " ".join(self.agents_md(agents="x", local="mine")))
        # A personal import helps one user only: the team's CLAUDE.md still hides it.
        self.assertEqual(len(self.agents_md(agents="x", claude="x", local="@AGENTS.md")), 1)
        warnings = self.agents_md(agents="x", dot_agents="y", claude="@AGENTS.md")
        self.assertEqual(len(warnings), 1)
        self.assertIn("does not read .claude/AGENTS.md", warnings[0])

    def test_claude_md_linked_to_agents_md(self) -> None:
        for link, target in (("CLAUDE.md", "AGENTS.md"), ("AGENTS.md", "CLAUDE.md")):
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / target).write_text("rules", encoding="utf-8")
                try:
                    (Path(tmp) / link).symlink_to(target)
                except OSError:
                    self.skipTest("this machine cannot create symlinks")
                self.assertEqual(inspect_project.hidden_agents_md(Path(tmp).resolve())[1], [], link)

    def test_claude_md_in_a_parent_folder_hides_agents_md(self) -> None:
        write(self.dir, {"mono/CLAUDE.md": "x", "mono/apps/web/AGENTS.md": "x", "mono/apps/web/package.json": "{}"})
        web = self.dir / "mono/apps/web"
        warnings = run("inspect_project.py", str(web))["warnings"]
        self.assertEqual(len(warnings), 1)
        self.assertIn(f"`@../../AGENTS.md` to {RULES}", warnings[0])
        self.assertIn("../../CLAUDE.md exists", warnings[0])
        write(web, {RULES: "@../../AGENTS.md\n"})
        self.assertEqual(run("inspect_project.py", str(web))["warnings"], [])
        (web / RULES).unlink()
        write(self.dir, {"mono/CLAUDE.md": "@apps/web/AGENTS.md"})
        self.assertEqual(run("inspect_project.py", str(web))["warnings"], [])

    def test_the_users_home_claude_md_hides_nothing(self) -> None:
        write(self.dir, {".claude/CLAUDE.md": "x", "shop/AGENTS.md": "x"})
        with mock.patch.object(Path, "home", return_value=self.dir):
            hiding, _ = inspect_project.hidden_agents_md(self.dir / "shop")
        self.assertNotEqual(hiding, self.dir / ".claude/CLAUDE.md")  # this machine can have others above

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_an_ignored_claude_folder_gets_a_warning(self) -> None:
        subprocess.run(["git", "init", "-q", str(self.dir)], check=True)
        for ignored, count in ((".claude/settings.local.json\n", 0), (".claude/\n", 1)):
            write(self.dir, {".gitignore": ignored, "package.json": "{}"})
            self.assertEqual(len(run("inspect_project.py", str(self.dir))["warnings"]), count, ignored)

    def test_warnings_are_added_up(self) -> None:
        write(self.dir, {"AGENTS.md": "x", "CLAUDE.md": "x"})
        report = run("inspect_project.py", str(self.dir), "--emit-harness", str(self.dir / "harness.json"))
        self.assertEqual(len(report["warnings"]), 2)  # AGENTS.md is hidden, and there are no checks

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
                 ".claude/settings.json": json.dumps({"permissions": {"allow": ["Bash(make *)"], "ask": ["Bash(npm publish *)"]}, "model": "opus"})}
        write(self.dir, files)
        before = snapshot(self.dir)
        run("inspect_project.py", str(self.dir), "--emit-harness", str(self.harness))
        out = run("render_harness.py", "--harness-file", str(self.harness), "--arch", "existing", "--db", "existing",
                  "--level", "full", "--no-slice", "--team", "--name", "shop", "--out", str(self.dir))
        after = snapshot(self.dir)
        for path, digest in before.items():
            self.assertEqual(after[path], digest, f"{path} was modified")
        self.assertIn(RULES, out["created"])
        self.assertNotIn("CLAUDE.md.scaffold-proposed", out["proposed"])
        for proposed in ("docs/architecture.md.scaffold-proposed",
                         ".claude/settings.json.scaffold-proposed"):
            self.assertIn(proposed, out["proposed"])
        merged = json.loads((self.dir / ".claude/settings.json.scaffold-proposed").read_text())
        self.assertEqual(merged["model"], "opus")  # user setting kept
        self.assertIn("Bash(make *)", merged["permissions"]["allow"])  # user rule kept
        self.assertIn("Bash(npm run lint)", merged["permissions"]["allow"])  # project's real check command
        self.assertIn("Read(.env)", merged["permissions"]["deny"])
        self.assertEqual(merged["permissions"]["ask"], ["Bash(npm publish *)", "Bash(git push *)", "PowerShell(git push *)"])
        self.assertNotIn("defaultMode", merged["permissions"])

    def test_rendered_claude_md_uses_real_commands_and_no_slice_claims(self) -> None:
        self.retrofit({"package.json": json.dumps(NEXT_PKG), "src/services/a.ts": "export {}\n",
                       "src/controllers/b.ts": "export {}\n"})
        claude_md = (self.dir / RULES).read_text(encoding="utf-8")
        self.assertFalse((self.dir / "CLAUDE.md").exists())
        self.assertIn("`npm run lint`", claude_md)
        self.assertIn("`npm test`", claude_md)
        self.assertNotIn("golden slice", claude_md)
        self.assertNotIn("Problem Details", claude_md)
        self.assertIn("Never commit `.env` files", claude_md)
        self.assertNotIn("{{", claude_md)
        self.assertNotIn("<!--", claude_md)
        for heading in ("## Architecture", "## Conventions"):  # inferred: only in docs/architecture.md
            self.assertNotIn(heading, claude_md)
        for path in self.dir.rglob("*.md"):  # nothing may send Claude to a file that is not there
            if path != self.dir / RULES:
                self.assertNotIn("CLAUDE.md", path.read_text(encoding="utf-8"), path)
        architecture = (self.dir / "docs/architecture.md").read_text()
        self.assertNotIn("create a task", architecture)
        self.assertIn("inferred from the existing code", architecture)
        skill = (self.dir / ".claude/skills/plan-feature/SKILL.md").read_text()
        self.assertNotIn("`tasks` feature", skill)
        self.assertIn('"Data" in `docs/architecture.md`', skill)
        self.assertIn("dependency rules in `docs/architecture.md`", skill)
        self.assertIn("## Data", architecture)

    def test_project_without_checks_gets_honest_definition_of_done(self) -> None:
        self.retrofit({"notes.txt": "hello"})
        claude_md = (self.dir / RULES).read_text(encoding="utf-8")
        self.assertIn("No checks are configured yet", claude_md)
        settings = json.loads((self.dir / ".claude/settings.json").read_text())
        self.assertNotIn("Bash(None)", settings["permissions"]["allow"])

    def render(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / "render_harness.py"), "--harness-file", str(self.harness),
                               "--arch", "existing", "--db", "existing", "--no-slice", "--skills", "none", "--name", "shop",
                               "--out", str(self.dir), *extra], capture_output=True, text=True)

    def test_interview_answers_reach_the_plan_the_docs_and_the_hook(self) -> None:
        write(self.dir, {"package.json": json.dumps(NEXT_PKG), "vendor/lib/a.js": ""})
        run("inspect_project.py", str(self.dir), "--emit-harness", str(self.harness))
        data = json.loads(self.harness.read_text(encoding="utf-8"))
        data["gotchas"].append("Never edit: vendor/")
        data["protectedPaths"].append("vendor/*")
        data["ask"].append("Bash(npm install *)")
        self.harness.write_text(json.dumps(data), encoding="utf-8")
        plan = json.loads(self.render("--dry-run").stdout)
        self.assertIn("Never edit: vendor/", plan["gotchas"])
        self.assertEqual(plan["protectedPaths"], ["vendor/*"])
        self.assertEqual(plan["ask"], ["Bash(git push *)", "Bash(npm install *)"])
        self.assertEqual(self.render().returncode, 0)
        self.assertIn("- Never edit: vendor/", (self.dir / RULES).read_text(encoding="utf-8"))
        permissions = json.loads((self.dir / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]
        self.assertLessEqual({"Bash(npm install *)", "PowerShell(npm install *)"}, set(permissions["ask"]))
        for path, code in (("vendor/lib/a.js", 2), ("src/a.js", 0)):
            hook = subprocess.run([sys.executable, str(self.dir / ".claude/hooks/protect_paths.py")], text=True,
                                  input=json.dumps({"cwd": str(self.dir), "tool_input": {"file_path": path}}),
                                  capture_output=True, env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.dir)})
            self.assertEqual(hook.returncode, code, path)

    def git(self, *args: str, cwd: "Path | None" = None) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "protocol.file.allow=always",
                        *args], cwd=cwd or self.dir, check=True, capture_output=True)

    def emit(self, project: Path) -> tuple[dict, list]:
        report = run("inspect_project.py", str(project), "--emit-harness", str(self.harness))
        return json.loads(self.harness.read_text(encoding="utf-8")), report["warnings"]

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_env_files_and_generated_folders(self) -> None:
        write(self.dir, {"package.json": json.dumps(NEXT_PKG), ".gitignore": ".env\n.env.staging\nnode_modules/\nthird_party/\n",
                         ".env": "", ".env.example": "", ".env.test": "", "apps/ä [b]/.env.staging": "",
                         "node_modules/a.js": "", "third_party/a.js": "", "src/[id]/__generated__/a.ts": ""})
        self.assertEqual(self.emit(self.dir)[0]["protectedPaths"], [])  # no repository, so nothing is committed
        self.git("init", "-q")
        self.git("add", ".")
        data, _ = self.emit(self.dir)
        self.assertEqual(data["protectedPaths"], ["src/[[]id]/__generated__/*"])
        self.assertNotIn(".worktreeinclude", json.loads(self.render("--level", "minimal", "--dry-run").stdout)["created"])
        self.assertIn(".worktreeinclude", json.loads(self.render().stdout)["created"])
        lines = (self.dir / ".worktreeinclude").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[1:], ["/.env", "/apps/ä [[]b]/.env.staging"])  # .env.test is tracked: a worktree has it
        deny = json.loads((self.dir / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
        self.assertEqual(deny, ["Read(.env)", "Read(.env.*)", "Read(!.env.example)", "Read(!.env.sample)", "Read(!.env.template)"])
        (self.dir / ".worktreeinclude").write_text("mine\n", encoding="utf-8")  # the user's own list from now on
        self.assertEqual(self.emit(self.dir)[0]["worktreeInclude"], [])

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_every_ignored_env_file_is_listed(self) -> None:
        files = {f"apps/a{i:02}/{name}": "" for i in range(12) for name in (".env", ".env.example")}
        write(self.dir, {"package.json": json.dumps(NEXT_PKG), ".gitignore": ".env\n", **files})
        self.git("init", "-q")
        self.assertEqual(len(self.emit(self.dir)[0]["worktreeInclude"]), 12)  # not cut like signals.envFiles

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_a_submodule_does_not_stop_the_ignore_check(self) -> None:
        library = self.dir.parent / "library"
        write(library, {"a.js": ""})
        write(self.dir, {"package.json": json.dumps(NEXT_PKG), ".gitignore": ".env\n", "web/.env": ""})
        for folder in (library, self.dir):
            self.git("init", "-q", cwd=folder)
        self.git("add", ".", cwd=library)
        self.git("commit", "-qm", "x", cwd=library)
        self.git("submodule", "add", "-q", str(library), "libs/common")
        write(self.dir, {"libs/common/.env": ""})
        self.assertEqual(self.emit(self.dir)[0]["worktreeInclude"], ["/web/.env"])

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_project_in_a_subfolder_of_the_repository(self) -> None:
        write(self.dir, {".gitignore": ".env\n", "apps/web/package.json": json.dumps(NEXT_PKG), "apps/web/.env": ""})
        self.git("init", "-q")
        data, warnings = self.emit(self.dir / "apps/web")
        self.assertEqual(data["worktreeInclude"], [])
        self.assertIn("top folder of the git repository: /apps/web/.env", " ".join(warnings))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_a_repository_git_cannot_read_gets_a_warning(self) -> None:
        write(self.dir, {"package.json": json.dumps(NEXT_PKG), ".git/HEAD": "broken"})
        self.assertIn("Git cannot read this repository", " ".join(self.emit(self.dir)[1]))

    def test_merged_rules_never_loosen_the_users_own(self) -> None:
        ours = ["Read(.env)", "Read(.env.*)", "Read(!.env.example)"]
        for current, reopened in ((["Read(./.env)", "Read(./.env.*)"], True), (["Read(./secrets/**)"], True), (ours, True),
                                  (["Read(.env.example)"], False), (["Read(**/.env*)"], False)):
            merged = render_harness.merge_rules(current, ours)
            self.assertEqual(merged[: len(current)], current)
            self.assertEqual("Read(!.env.example)" in merged, reopened, current)
            self.assertEqual(render_harness.merge_rules(merged, ours), merged)

    def test_format_hook_only_where_the_project_checks_all_its_files(self) -> None:
        def node(script: "str | None", **deps: str) -> dict:
            return {"package.json": json.dumps({"scripts": {"format:check": script} if script else {}, "devDependencies": deps})}

        def python(config: str, ci: str = "") -> dict:
            workflow = {".github/workflows/ci.yml": f"jobs:\n  a:\n    steps:\n      - run: {ci}\n"} if ci else {}
            return {"pyproject.toml": "[project]\nname = 'x'\n" + config, "uv.lock": "", **workflow}

        prettier, ruff = "npx --no-install prettier --write {file}", "uv run ruff format --force-exclude {file}"
        make = {"Makefile": "fmt-check:\n\tgofmt -l .\n"}
        black = "[dependency-groups]\ndev = ['black']\n"
        for name, files, run_command in (
                ("prettier", node("prettier --check .", prettier="3"), prettier),
                ("prettier, other order", node("prettier . -c", prettier="3"), prettier),
                ("biome", node("biome check .", **{"@biomejs/biome": "2"}), "npx --no-install biome format --write {file}"),
                ("no check", node(None, prettier="3"), None),
                ("not installed", node("prettier --check ."), None),
                ("own config flag", node("prettier --config c.json --check .", prettier="3"), None),
                ("one folder", node("prettier --check src", prettier="3"), None),
                ("other tool", node("dprint check", prettier="3"), None),
                ("biome formatter off", node("biome check --formatter-enabled=false .", **{"@biomejs/biome": "2"}), None),
                ("make target", {**node(None, prettier="3"), **make}, None),
                ("ruff format in the config", python("[tool.ruff.format]\n"), ruff),
                ("ruff format in CI", python("[tool.ruff]\n", "uv run ruff format --check ."), ruff),
                ("ruff format in CI, one folder", python("[tool.ruff]\n", "uv run ruff format --check src"), None),
                ("ruff only lints", python("[tool.ruff.lint]\n"), None),
                ("black", python(black), "uv run black {file}"),
                ("black with excludes", python(black + "[tool.black]\nextend-exclude = 'migrations'\n"), None),
                ("go", {"go.mod": "module x\n"}, "gofmt -w {file}")):
            with self.subTest(name):
                project = self.dir / name
                write(project, files)
                data, _ = self.emit(project)
                self.assertEqual((data["formatFile"] or {}).get("run"), run_command)
        for name, expected in (("prettier", True), ("no check", False)):
            project = self.dir / name
            self.emit(project)
            created = json.loads(self.render("--out", str(project)).stdout)["created"]
            self.assertEqual(".claude/hooks/format_on_edit.py" in created, expected)
            hooks = json.loads((project / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]
            self.assertEqual("PostToolUse" in hooks, expected)

    def test_broken_ask_rules_are_rejected(self) -> None:
        write(self.dir, {"package.json": json.dumps(NEXT_PKG)})
        run("inspect_project.py", str(self.dir), "--emit-harness", str(self.harness))
        data = json.loads(self.harness.read_text(encoding="utf-8"))
        for ask in ("Bash(git push *)", ["git push"], [None]):
            self.harness.write_text(json.dumps({**data, "ask": ask}), encoding="utf-8")
            self.assertIn("ask must be a list of permission rules", self.render("--dry-run").stderr)

    def test_dry_run_reports_what_would_stop_the_real_run(self) -> None:
        write(self.dir, {"package.json": json.dumps(NEXT_PKG)})
        run("inspect_project.py", str(self.dir), "--emit-harness", str(self.harness))
        write(self.dir, {"docs": "a file"})
        done = self.render("--dry-run")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("docs is a file", done.stderr)
        (self.dir / "docs").unlink()
        for content in ("[]", "null", '{"permissions": null}', '{"hooks": []}', "{"):
            write(self.dir, {".claude/settings.json": content})
            done = self.render("--dry-run")
            self.assertNotEqual(done.returncode, 0, content)
            self.assertNotIn("Traceback", done.stderr, content)

    def test_reformatted_settings_are_not_proposed_again(self) -> None:
        self.retrofit({"package.json": json.dumps(NEXT_PKG)}, "--skills", "none")
        settings = self.dir / ".claude/settings.json"
        settings.write_text(json.dumps(json.loads(settings.read_text(encoding="utf-8")), indent=4), encoding="utf-8")
        plan = json.loads(self.render("--level", "full", "--dry-run").stdout)
        self.assertIn(".claude/settings.json", plan["unchanged"])
        self.assertNotIn("settingsDiff", plan)

    def test_rerun_only_overwrites_own_proposals(self) -> None:
        self.retrofit({"package.json": json.dumps(NEXT_PKG), "REVIEW.md": "# mine\n"})
        proposal = self.dir / "REVIEW.md.scaffold-proposed"
        proposal.write_text("stale")
        run("render_harness.py", "--harness-file", str(self.harness), "--arch", "existing", "--db", "existing",
            "--no-slice", "--name", "shop", "--out", str(self.dir))
        self.assertEqual((self.dir / "REVIEW.md").read_text(), "# mine\n")
        self.assertNotEqual(proposal.read_text(), "stale")

    def test_a_claude_md_from_an_earlier_run_stays_the_instructions_file(self) -> None:
        self.retrofit({"package.json": json.dumps(NEXT_PKG)}, "--claude-md", "CLAUDE.md")  # as 0.7.0 left it
        self.assertFalse((self.dir / RULES).exists())
        self.assertIn("## Architecture", (self.dir / "CLAUDE.md").read_text(encoding="utf-8"))
        claude_md = self.dir / "CLAUDE.md"
        generated = claude_md.read_text(encoding="utf-8")
        for edited in (generated, generated.replace("Set up with\n", "Set up with "), generated.replace("Set up with", "By")):
            claude_md.write_text(edited, encoding="utf-8")
            self.assertNotIn(RULES, json.loads(self.render("--level", "full", "--dry-run").stdout)["created"])
        claude_md.rename(self.dir / ".claude/CLAUDE.md")
        plan = json.loads(self.render("--level", "full", "--dry-run").stdout)
        self.assertEqual({RULES, "CLAUDE.md"} & set(plan["created"]), set())
        (self.dir / ".claude/CLAUDE.md").unlink()
        write(self.dir, {"CLAUDE.md": "rewritten", "scaffold.lock.json": '{"files": {"created": ["CLAUDE.md"]}}'})
        self.assertNotIn(RULES, json.loads(self.render("--level", "full", "--dry-run").stdout)["created"])
        (self.dir / "scaffold.lock.json").unlink()
        (self.dir / "CLAUDE.md").write_text("Built with [slash-scaffold](https://example.com).\n", encoding="utf-8")
        self.assertIn(RULES, json.loads(self.render("--level", "full", "--dry-run").stdout)["created"])

    def test_minimal_team_kit_points_at_files_that_exist(self) -> None:
        write(self.dir, {"package.json": json.dumps(NEXT_PKG)})
        run("inspect_project.py", str(self.dir), "--emit-harness", str(self.harness))
        self.assertEqual(self.render("--level", "minimal", "--team").returncode, 0)
        template = (self.dir / ".github/pull_request_template.md").read_text(encoding="utf-8")
        self.assertIn(f"All checks in `{RULES}`", template)
        self.assertNotIn("architecture rules", template)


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

    def test_hashes_ignore_line_endings_and_files_outside_the_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hashes = []
            for name, ending in (("lf", b"\n"), ("crlf", b"\r\n")):
                out = Path(tmp) / name
                out.mkdir()
                (out / "CLAUDE.md").write_bytes(b"a" + ending + b"b" + ending)
                (Path(tmp) / "outside.txt").write_text("x")
                run = {**self.RUN, "files": {"created": ["CLAUDE.md", "deleted.md", "../outside.txt"]}}
                self.assertEqual(self.lock(out, run).returncode, 0)
                hashes.append(json.loads((out / "scaffold.lock.json").read_text())["files"]["hashes"])
            self.assertEqual(hashes[0], hashes[1])
            self.assertEqual(list(hashes[0]), ["CLAUDE.md"])

    def test_rejects_created_entries_that_are_not_paths(self) -> None:
        for entry in (None, 5, {"path": "a.md"}):
            with tempfile.TemporaryDirectory() as tmp:
                done = self.lock(Path(tmp), {**self.RUN, "files": {"created": [entry]}})
                self.assertIn("files.created must be a list of paths", done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_an_unreadable_file_does_not_stop_the_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(Path, "read_bytes", side_effect=PermissionError):
            write(Path(tmp), {"a.md": "x"})
            self.assertEqual(write_lock.file_hashes(Path(tmp), ["a.md"]), {})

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
