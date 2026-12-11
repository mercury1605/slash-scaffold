"""Offline tests for the default skills (plugins) and renderer determinism. Standard library only.

Run: python3 -m unittest discover -s tests -v
"""

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RENDER = ROOT / "skills/scaffold/scripts/render_harness.py"
BLUEPRINTS = ROOT / "skills/scaffold/blueprints"
OFFICIAL = "claude-plugins-official"

_spec = importlib.util.spec_from_file_location("render_harness", RENDER)
render_harness = importlib.util.module_from_spec(_spec)
sys.modules["render_harness"] = render_harness
_spec.loader.exec_module(render_harness)


class SkillDefaultsTests(unittest.TestCase):
    def test_plugin_ids_are_well_formed_and_unique(self) -> None:
        plugins = render_harness.DEFAULT_PLUGINS
        self.assertEqual(len(plugins), len(set(plugins)))
        for plugin in plugins:
            self.assertRegex(plugin, r"^[a-z0-9][a-z0-9-]*@[a-z0-9][a-z0-9-]*$")

    def test_every_third_party_marketplace_is_declared_with_a_github_repo(self) -> None:
        markets = render_harness.DEFAULT_MARKETPLACES
        used = {p.split("@")[1] for p in render_harness.DEFAULT_PLUGINS} - {OFFICIAL}
        self.assertEqual(used, set(markets), "every non-official marketplace needs a source, and none may be unused")
        for repo in markets.values():
            self.assertRegex(repo, r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

    def test_skill_docs_list_every_default_plugin(self) -> None:
        names = [p.split("@")[0] for p in render_harness.DEFAULT_PLUGINS]
        for doc in ("skills/scaffold/SKILL.md", "skills/scaffold/references/interview.md"):
            text = (ROOT / doc).read_text(encoding="utf-8")
            for name in names:
                self.assertIn(name, text, f"{doc} does not mention default skill {name}")

    def test_parse_skills_variants(self) -> None:
        parse = render_harness.parse_skills
        everything = render_harness.DEFAULT_PLUGINS
        self.assertEqual(parse("default"), everything)
        self.assertEqual(parse("ALL"), everything)
        self.assertEqual(parse(""), everything)
        self.assertEqual(parse(" none "), [])
        self.assertEqual(parse("impeccable, context7 ,impeccable"),
                         ["impeccable@impeccable", "context7@claude-plugins-official"])
        self.assertEqual(parse("context7@claude-plugins-official"), ["context7@claude-plugins-official"])
        with self.assertRaises(SystemExit):
            parse("context7,nope")

    def test_merge_plugins_is_idempotent_and_respects_user_values(self) -> None:
        settings: dict = {"extraKnownMarketplaces": {"impeccable": {"source": {"source": "github", "repo": "me/fork"}}},
                          "enabledPlugins": {"impeccable@impeccable": False}}
        render_harness.merge_plugins(settings)
        first = json.dumps(settings, sort_keys=True)
        render_harness.merge_plugins(settings)
        self.assertEqual(first, json.dumps(settings, sort_keys=True))
        self.assertEqual(settings["extraKnownMarketplaces"]["impeccable"]["source"]["repo"], "me/fork")
        self.assertIs(settings["enabledPlugins"]["impeccable@impeccable"], False)

    def test_merge_plugins_with_no_plugins_changes_nothing(self) -> None:
        settings: dict = {}
        render_harness.merge_plugins(settings, [])
        self.assertEqual(settings, {})


class RendererSnapshotTests(unittest.TestCase):
    """The renderer must be deterministic and leave no template markers, for every blueprint and level."""

    def render(self, out: Path, blueprint: str, level: str, arch: str, db: str) -> None:
        subprocess.run([sys.executable, str(RENDER), "--blueprint-dir", str(BLUEPRINTS / blueprint), "--arch", arch,
                        "--db", db, "--level", level, "--name", "demo", "--today", "2026-01-01", "--out", str(out)],
                       capture_output=True, text=True, check=True)

    @staticmethod
    def tree(root: Path) -> dict:
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

    def test_same_input_gives_identical_output_and_no_markers(self) -> None:
        for bp in sorted(p.parent.name for p in BLUEPRINTS.glob("*/harness.json")):
            data = json.loads((BLUEPRINTS / bp / "harness.json").read_text(encoding="utf-8"))
            arch, db = sorted(data["architectures"])[0], sorted(data["database"])[0]
            for level in ("minimal", "standard", "full"):
                with self.subTest(blueprint=bp, level=level), tempfile.TemporaryDirectory() as tmp:
                    a, b = Path(tmp) / "a", Path(tmp) / "b"
                    self.render(a, bp, level, arch, db)
                    self.render(b, bp, level, arch, db)
                    first = self.tree(a)
                    self.assertEqual(first, self.tree(b))
                    for rel, content in first.items():
                        if rel.endswith(".py"):
                            continue  # hooks are copied verbatim and may legitimately contain braces
                        self.assertIsNone(re.search(rb"\{\{|\}\}|\{%|%\}", content), f"template marker left in {rel}")


if __name__ == "__main__":
    unittest.main()
