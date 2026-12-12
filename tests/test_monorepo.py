"""Offline tests for the monorepo layout (`render_harness.py --app`). Standard library only."""

import json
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
        self.assertTrue(all(p.startswith("apps/") for p in config["protected"]))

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
