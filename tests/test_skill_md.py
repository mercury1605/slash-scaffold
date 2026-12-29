"""Offline checks that stand in for a paid end-to-end run: the orchestrator skill, its references,
and the harness skills must agree with the files that actually exist.

Run: python3 -m unittest discover -s tests -v
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills/scaffold"
SKILL_MD = SKILL_DIR / "SKILL.md"


def frontmatter(path: Path) -> dict:
    block = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    assert block, f"{path} has no frontmatter"
    return dict(m.groups() for m in re.finditer(r"^([\w-]+):\s*(.*)$", block.group(1), re.M))


class OrchestratorSkillTests(unittest.TestCase):
    def test_frontmatter_is_complete(self) -> None:
        meta = frontmatter(SKILL_MD)
        self.assertEqual(meta["name"], "scaffold")
        for key in ("description", "argument-hint", "allowed-tools"):
            self.assertTrue(meta.get(key), key)
        self.assertLess(len(meta["description"]), 1024)

    def test_every_file_the_skill_mentions_exists(self) -> None:
        text = SKILL_MD.read_text(encoding="utf-8")
        mentioned = set(re.findall(r"\$\{CLAUDE_SKILL_DIR\}/([\w./-]+)", text))
        mentioned |= set(re.findall(r"`((?:references|scripts)/[\w.-]+\.(?:md|py))`", text))
        self.assertTrue(mentioned)
        for rel in sorted(mentioned):
            with self.subTest(path=rel):
                self.assertTrue((SKILL_DIR / rel.rstrip("/")).exists(), f"SKILL.md mentions {rel} which does not exist")

    def test_retrofit_command_offers_a_dry_run_and_names_the_plugins(self) -> None:
        commands = re.findall(r"render_harness\.py\" --harness-file.*?```", SKILL_MD.read_text(encoding="utf-8"), re.S)
        self.assertEqual(len(commands), 1)
        for option in ("--skills <none|", "--dry-run"):
            self.assertIn(option, commands[0])

    def test_every_reference_and_script_is_used_by_the_skill(self) -> None:
        text = SKILL_MD.read_text(encoding="utf-8")
        for folder in ("references", "scripts"):
            for path in sorted((SKILL_DIR / folder).glob("*")):
                if path.is_file() and not path.name.startswith("_"):
                    with self.subTest(file=f"{folder}/{path.name}"):
                        self.assertIn(path.name, text, f"{folder}/{path.name} is not mentioned in SKILL.md")


class HarnessSkillTests(unittest.TestCase):
    def test_generated_project_skills_have_matching_names_and_descriptions(self) -> None:
        skills = sorted((SKILL_DIR / "harness").glob("**/.claude/skills/*/SKILL.md"))
        self.assertGreaterEqual(len(skills), 5)
        for path in skills:
            with self.subTest(skill=path.parent.name):
                meta = frontmatter(path)
                self.assertEqual(meta["name"], path.parent.name)
                self.assertTrue(meta.get("description"))

    def test_every_hook_script_is_registered_or_a_helper(self) -> None:
        render = (SKILL_DIR / "scripts/render_harness.py").read_text(encoding="utf-8")
        for hook in sorted((SKILL_DIR / "harness").glob("*/.claude/hooks/*.py")):
            with self.subTest(hook=hook.name):
                self.assertIn(hook.name, render, f"{hook.name} is never registered in settings.json")


if __name__ == "__main__":
    unittest.main()
