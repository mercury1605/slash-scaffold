"""Offline consistency checks for every blueprint: files, frontmatter, CI coverage and the stable gate.

Run: python3 -m unittest discover -s tests -v
"""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLUEPRINTS = ROOT / "skills/scaffold/blueprints"
WORKFLOW = (ROOT / ".github/workflows/blueprints.yml").read_text(encoding="utf-8")
SECTIONS = ["1. Metadata & Prerequisites", "2. Native CLI Initialization", "3. Architecture Directory Mapping",
            "4. Production Overlay & Dependencies", "5. Golden Vertical Slice", "6. AI Harness Injections",
            "7. Verify Commands"]


def frontmatter(path: Path) -> dict:
    """The few scalar and list keys we need, parsed without PyYAML (standard library only)."""
    block = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S).group(1)
    meta: dict = {}
    for line in block.splitlines():
        m = re.match(r"^([\w-]+):\s*(.*)$", line)
        if not m:
            continue
        key, value = m.group(1), m.group(2).split(" #")[0].strip()
        if value.startswith("[") and value.endswith("]"):
            meta[key] = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        else:
            meta[key] = value.strip('"')
    verified = re.search(r"verified-with:\n  date: (\S+)", block)
    meta["verified-date"] = None if not verified or verified.group(1) == "null" else verified.group(1).strip('"')
    return meta


BLUEPRINT_FILES = sorted(p for p in BLUEPRINTS.glob("*.md") if not p.name.startswith("_") and p.name != "README.md")


class BlueprintTests(unittest.TestCase):
    def test_there_are_four_blueprints(self) -> None:
        self.assertEqual([p.stem for p in BLUEPRINT_FILES], ["fastapi", "nestjs-api", "nextjs-fullstack", "react-spa"])

    def test_each_blueprint_is_complete(self) -> None:
        for path in BLUEPRINT_FILES:
            meta, text = frontmatter(path), path.read_text(encoding="utf-8")
            with self.subTest(blueprint=path.stem):
                self.assertEqual(meta["id"], path.stem)
                self.assertIn(meta["status"], ("stable", "experimental"))
                self.assertTrue((BLUEPRINTS / path.stem / "harness.json").is_file())
                self.assertEqual(meta["architectures"], ["modular-monolith", "layered"])
                for arch in meta["architectures"]:
                    self.assertTrue((BLUEPRINTS / path.stem / arch).is_dir(), arch)
                for section in SECTIONS:
                    self.assertIn(f"\n## {section}\n", text)

    def test_section_7_matches_the_harness_verify_steps(self) -> None:
        for path in BLUEPRINT_FILES:
            text = path.read_text(encoding="utf-8")
            table = text.split("## 7. Verify Commands")[1]
            harness = json.loads((BLUEPRINTS / path.stem / "harness.json").read_text(encoding="utf-8"))
            with self.subTest(blueprint=path.stem):
                for step in harness["verify"]:
                    self.assertIn(f"`{step['run']}`", table, step["name"])

    def test_every_blueprint_is_in_the_ci_matrix_with_all_combinations(self) -> None:
        matrix = re.search(r"verify:.*?stack: \[(.*?)\]\n\s+architecture: \[(.*?)\]\n\s+database: \[(.*?)\]", WORKFLOW, re.S)
        stacks, archs, dbs = ([v.strip() for v in group.split(",")] for group in matrix.groups())
        for path in BLUEPRINT_FILES:
            meta = frontmatter(path)
            with self.subTest(blueprint=path.stem):
                self.assertIn(path.stem, stacks)
                self.assertLessEqual(set(meta["architectures"]), set(archs))
                self.assertLessEqual(set(meta["databases"]), set(dbs))
                self.assertIn(f"for stack in {' '.join(stacks)}; do", WORKFLOW)

    def test_stable_blueprints_record_when_they_were_verified(self) -> None:
        for path in BLUEPRINT_FILES:
            meta = frontmatter(path)
            with self.subTest(blueprint=path.stem):
                if meta["status"] == "stable":
                    self.assertIsNotNone(meta["verified-date"], "a stable blueprint needs verified-with.date")

    def test_readme_lists_every_blueprint(self) -> None:
        readme = (BLUEPRINTS / "README.md").read_text(encoding="utf-8")
        for path in BLUEPRINT_FILES:
            self.assertIn(f"`{path.name}`", readme)


class DefaultDatabaseTests(unittest.TestCase):
    def test_render_defaults_to_the_only_database_a_stack_offers(self) -> None:
        import subprocess, sys, tempfile
        render = ROOT / "skills/scaffold/scripts/render_harness.py"
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run([sys.executable, str(render), "--blueprint-dir", str(BLUEPRINTS / "react-spa"),
                                   "--arch", "layered", "--level", "minimal", "--name", "demo", "--out", tmp],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
