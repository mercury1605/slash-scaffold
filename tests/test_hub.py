"""Offline tests for the experimental context hub (`hub.py` and the hub's `scripts/setup.py`).

Standard library only, plus a local `git`. Repositories are cloned from temporary local folders, so no
network or API key is needed.
"""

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
HUB_PY = ROOT / "skills/scaffold/scripts/hub.py"
GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}


def run(*args, cwd=None) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], cwd=cwd, env=GIT_ENV, capture_output=True, text=True)


def rmtree(path: Path) -> None:
    """shutil.rmtree that also removes git's read-only object files on Windows."""
    def retry(func, target, _):
        os.chmod(target, 0o700)
        func(target)
    shutil.rmtree(path, onerror=retry)  # onerror: onexc needs Python 3.12


def git(*args, cwd) -> None:
    done = run("git", *args, cwd=cwd)
    assert done.returncode == 0, done.stderr


class MarkerTests(unittest.TestCase):
    def test_hub_py_and_setup_py_use_the_same_generated_marker(self) -> None:
        marker = re.compile(r'^MARKER = "(.*)"', re.MULTILINE)
        setup_py = ROOT / "skills/scaffold/harness/hub/scripts/setup.py"
        first, second = (marker.search(path.read_text(encoding="utf-8")).group(1) for path in (HUB_PY, setup_py))
        self.assertEqual(first, second)


@unittest.skipUnless(shutil.which("git"), "git is required")
class HubTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.project = self.tmp / "shop"
        self.project.mkdir()
        self.hub = self.project / "hub"
        done = run(sys.executable, HUB_PY, "init", "--name", "shop", "--out", self.hub)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.init_result = json.loads(done.stdout)

    def service(self, name: str, project: Path = None) -> Path:
        path = (project or self.project) / name
        path.mkdir()
        git("init", "-q", "-b", "main", cwd=path)
        (path / "CLAUDE.md").write_text(f"# {name}\n", encoding="utf-8")
        git("add", "-A", cwd=path)
        git("commit", "-q", "-m", "init", cwd=path)
        return path

    def register(self, service: Path, role: str = "api", *extra) -> subprocess.CompletedProcess:
        return run(sys.executable, HUB_PY, "register", "--hub", self.hub, "--role", role,
                   "--service-dir", service, *extra)

    def check(self, hub: Path = None) -> subprocess.CompletedProcess:
        return run(sys.executable, (hub or self.hub) / "scripts/setup.py", "check")

    def test_init_renders_a_clean_hub_that_checks(self) -> None:
        self.assertIn("workspace.json", self.init_result["created"])
        self.assertFalse(self.init_result["proposed"])
        for path in self.hub.rglob("*"):
            if path.is_file() and path.suffix != ".py" and "templates" not in path.parts:
                self.assertNotIn("{{", path.read_text(encoding="utf-8"), path)
        parent = (self.project / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("@hub/CLAUDE.md", parent)
        self.assertIn("# shop workspace", parent)
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_init_again_never_overwrites(self) -> None:
        (self.hub / "knowledge/overview.md").write_text("ours\n", encoding="utf-8")
        done = run(sys.executable, HUB_PY, "init", "--name", "shop", "--out", self.hub)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"created": [], "proposed": ["knowledge/overview.md.scaffold-proposed"]})
        self.assertEqual((self.hub / "knowledge/overview.md").read_text(encoding="utf-8"), "ours\n")

    def test_register_adds_the_service_and_its_import_resolves(self) -> None:
        api = self.service("orders-api")
        done = self.register(api, "api", "--claude-md", api / "CLAUDE.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        repos = json.loads((self.hub / "workspace.json").read_text(encoding="utf-8"))["repos"]
        self.assertEqual(repos, [{"name": "orders-api", "url": "", "branch": "main", "role": "api", "calls": []}])
        self.assertIn("@../hub/knowledge/services/orders-api.md", (api / "CLAUDE.md").read_text(encoding="utf-8"))
        self.assertIn("`orders-api/` | api", (self.project / "CLAUDE.md").read_text(encoding="utf-8"))
        self.assertEqual(self.check().returncode, 0, self.check().stdout)
        # Registering again changes nothing; another role for the same service is refused.
        before = (api / "CLAUDE.md").read_text(encoding="utf-8")
        again = json.loads(self.register(api, "api", "--claude-md", api / "CLAUDE.md").stdout)
        self.assertEqual((again["created"], again["updated"]), ([], []))
        self.assertEqual((api / "CLAUDE.md").read_text(encoding="utf-8"), before)
        done = self.register(api, "web")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("already registered", done.stderr)

    def test_register_takes_the_url_from_origin_without_credentials(self) -> None:
        api = self.service("orders-api")
        git("remote", "add", "origin", "https://me:s3cret@example.com/shop/orders-api.git", cwd=api)
        web = self.service("web")
        git("remote", "add", "origin", "git@example.com:shop/web.git", cwd=web)
        self.assertEqual(self.register(api).returncode, 0)
        self.assertEqual(self.register(web, "web").returncode, 0)
        repos = json.loads((self.hub / "workspace.json").read_text(encoding="utf-8"))["repos"]
        self.assertEqual([r["url"] for r in repos],
                         ["https://example.com/shop/orders-api.git", "git@example.com:shop/web.git"])

    def test_register_writes_the_new_service_page_and_keeps_an_existing_one(self) -> None:
        api = self.service("orders-api")
        done = self.register(api, "api", "--purpose", "Takes orders.", "--talks-to", "Called by web.",
                             "--commands", r"`uv run pytest tests\unit`")
        self.assertEqual(done.returncode, 0, done.stderr)
        page = self.hub / "knowledge/services/orders-api.md"
        text = page.read_text(encoding="utf-8")
        self.assertIn("## Purpose\n\nTakes orders.\n\n## Owner", text)
        self.assertNotIn("two or three sentences", text)
        self.assertIn("## Talks to\n\nCalled by web.\n\nServices it calls", text)
        self.assertIn("## Commands\n\n`uv run pytest tests\\unit`\n\nSee the service's own", text)
        self.assertIn("Who reviews changes", text)
        self.assertEqual(self.register(api, "api", "--purpose", "Other.").returncode, 0)
        self.assertEqual(page.read_text(encoding="utf-8"), text)

    def test_register_url_is_shareable_and_without_secrets(self) -> None:
        cases = {  # folder: (origin, --url, expected)
            "no-origin": (None, None, ""),
            "relative": ("../up.git", None, ""),
            "drive": ("C:/Users/me/repos/api.git", None, ""),
            "file-url": ("file:///home/me/api.git", None, ""),
            "ssh-password": ("ssh://me:p@ss@example.com/api.git", None, "ssh://me@example.com/api.git"),
            "upper": ("HTTPS://me:t0ken@example.com/api.git", None, "HTTPS://example.com/api.git"),
            "explicit": ("git@example.com:shop/old.git", "https://t0ken@example.com/new.git",
                         "https://example.com/new.git"),
        }
        for name, (origin, explicit, expected) in cases.items():
            with self.subTest(name=name):
                service = self.service(name)
                if origin:
                    git("remote", "add", "origin", origin, cwd=service)
                done = self.register(service, "api", *(["--url", explicit] if explicit else []))
                self.assertEqual(done.returncode, 0, done.stderr)
                repos = json.loads((self.hub / "workspace.json").read_text(encoding="utf-8"))["repos"]
                self.assertEqual(repos[-1]["url"], expected)

    def test_register_url_ignores_an_outer_repository_and_keeps_an_existing_entry(self) -> None:
        git("init", "-q", cwd=self.project)
        git("remote", "add", "origin", "git@example.com:shop/outer.git", cwd=self.project)
        plain = self.project / "plain"
        plain.mkdir()
        self.assertEqual(self.register(plain).returncode, 0)
        git("init", "-q", cwd=plain)
        git("remote", "add", "origin", "git@example.com:shop/plain.git", cwd=plain)
        self.assertEqual(self.register(plain).returncode, 0)
        repos = json.loads((self.hub / "workspace.json").read_text(encoding="utf-8"))["repos"]
        self.assertEqual([r["url"] for r in repos], [""])

    def test_register_into_a_retrofit_proposal_keeps_the_users_claude_md(self) -> None:
        api = self.service("orders-api")
        proposal = api / "CLAUDE.md.scaffold-proposed"
        proposal.write_text("# proposed\n", encoding="utf-8")
        done = self.register(api, "api", "--claude-md", proposal)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((api / "CLAUDE.md").read_text(encoding="utf-8"), "# orders-api\n")
        self.assertIn("@../hub/knowledge/services/orders-api.md", proposal.read_text(encoding="utf-8"))
        self.assertIn("CLAUDE.md.scaffold-proposed", json.loads(done.stdout)["updated"])

    def test_register_into_a_rules_file(self) -> None:
        api = self.service("orders-api")
        rules = api / ".claude/rules/slash-scaffold.md"
        rules.parent.mkdir(parents=True)
        rules.write_text("# rules\n", encoding="utf-8")
        (api / "CLAUDE.md").unlink()
        (api / "AGENTS.md").write_text("team rules\n", encoding="utf-8")
        done = self.register(api, "api", "--claude-md", rules)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("@../../../hub/knowledge/services/orders-api.md", rules.read_text(encoding="utf-8").split())
        self.register(api, "api", "--claude-md", rules)
        # The hub's CLAUDE.md in the parent folder hides AGENTS.md: imported once, also after a second register.
        self.assertEqual(rules.read_text(encoding="utf-8").split().count("@../../AGENTS.md"), 1)
        self.assertEqual(self.check().returncode, 0, self.check().stdout)
        rules.write_text("@../../../hub/gone.md\n", encoding="utf-8")
        self.assertIn("points to ../../../hub/gone.md", self.check().stdout)

    def test_register_without_claude_md_only_touches_the_hub(self) -> None:
        api = self.service("orders-api")
        done = self.register(api)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["updated"], ["workspace.json"])
        self.assertEqual((api / "CLAUDE.md").read_text(encoding="utf-8"), "# orders-api\n")
        self.assertTrue((self.hub / "knowledge/services/orders-api.md").is_file())

    def test_register_writes_nothing_when_the_parent_claude_md_is_not_generated(self) -> None:
        api = self.service("orders-api")
        (self.project / "CLAUDE.md").write_text("my notes\n", encoding="utf-8")
        workspace = (self.hub / "workspace.json").read_text(encoding="utf-8")
        done = self.register(api, "api", "--claude-md", api / "CLAUDE.md")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("nothing was written", done.stderr)
        self.assertEqual((self.hub / "workspace.json").read_text(encoding="utf-8"), workspace)
        self.assertFalse((self.hub / "knowledge/services/orders-api.md").exists())
        self.assertEqual((api / "CLAUDE.md").read_text(encoding="utf-8"), "# orders-api\n")
        self.assertEqual((self.project / "CLAUDE.md").read_text(encoding="utf-8"), "my notes\n")

    def test_init_writes_nothing_when_the_parent_claude_md_is_not_generated(self) -> None:
        other = self.tmp / "other"
        other.mkdir()
        (other / "CLAUDE.md").write_text("my notes\n", encoding="utf-8")
        done = run(sys.executable, HUB_PY, "init", "--name", "other", "--out", other / "hub")
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse((other / "hub").exists())

    def test_register_refuses_a_service_outside_the_workspace(self) -> None:
        elsewhere = self.service("orders-api", project=self.tmp)
        done = self.register(elsewhere)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("next to the hub", done.stderr)

    def test_a_new_teammate_clones_every_repository_with_setup(self) -> None:
        for name, role in (("orders-api", "api"), ("web", "web")):
            self.assertEqual(self.register(self.service(name), role).returncode, 0)
        workspace = json.loads((self.hub / "workspace.json").read_text(encoding="utf-8"))
        for repo in workspace["repos"]:
            repo["url"] = (self.project / repo["name"]).as_uri()
        (self.hub / "workspace.json").write_text(json.dumps(workspace), encoding="utf-8")
        laptop = self.tmp / "laptop"
        laptop.mkdir()
        hub = laptop / "hub"
        shutil.copytree(self.hub, hub)
        done = run(sys.executable, hub / "scripts/setup.py")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((laptop / "orders-api/.git").is_dir())
        self.assertTrue((laptop / "web/CLAUDE.md").is_file())
        self.assertEqual(self.check(hub).returncode, 0, self.check(hub).stdout)
        again = run(sys.executable, hub / "scripts/setup.py")  # second run pulls instead of cloning
        self.assertEqual(again.returncode, 0, again.stderr)

    def test_check_reports_stale_context(self) -> None:
        api = self.service("orders-api")
        self.register(api, "api", "--claude-md", api / "CLAUDE.md")
        cases = {
            "on branch dev": lambda: git("checkout", "-q", "-b", "dev", cwd=api),
            "points to knowledge/glossary.md": lambda: (self.hub / "knowledge/glossary.md").unlink(),
            "knowledge/services/orders-api.md is missing": lambda: (self.hub / "knowledge/services/orders-api.md").unlink(),
            "lines; keep it under 150": lambda: (api / "CLAUDE.md").write_text("x\n" * 151, encoding="utf-8"),
            "invalid JSON": lambda: (self.hub / "contracts/orders-api.openapi.json").write_text("{", encoding="utf-8"),
            "not cloned": lambda: rmtree(api / ".git"),
        }
        for expected, breakage in cases.items():
            with self.subTest(expected=expected):
                snapshot = self.tmp / "snapshot"
                shutil.copytree(self.project, snapshot)
                try:
                    breakage()
                    done = self.check()
                    self.assertEqual(done.returncode, 1, done.stdout)
                    self.assertIn(expected, done.stdout)
                finally:
                    rmtree(self.project)
                    shutil.move(str(snapshot), str(self.project))

    def test_a_parent_claude_md_written_by_someone_else_is_kept(self) -> None:
        (self.project / "CLAUDE.md").write_text("my notes\n", encoding="utf-8")
        done = run(sys.executable, self.hub / "scripts/setup.py", "--no-git")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("not generated by this script", done.stderr)
        self.assertEqual((self.project / "CLAUDE.md").read_text(encoding="utf-8"), "my notes\n")

    def test_workspace_names_cannot_escape_the_workspace(self) -> None:
        for name in ("../evil", "hub", "a/b"):
            with self.subTest(name=name):
                data = {"project": "shop", "repos": [{"name": name, "url": "", "branch": "main", "role": "api"}]}
                (self.hub / "workspace.json").write_text(json.dumps(data), encoding="utf-8")
                done = self.check()
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("invalid repository name", done.stderr)


if __name__ == "__main__":
    unittest.main()
