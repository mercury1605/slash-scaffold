"""Offline tests for scripts/check_pins.py (no network): the pins it watches must be found."""

import importlib.util
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("check_pins", ROOT / "scripts/check_pins.py")
check_pins = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_pins)


class PinTests(unittest.TestCase):
    def test_every_cli_pinned_blueprint_is_found(self) -> None:
        pins = check_pins.find_pins()
        self.assertEqual({k: v[0] for k, v in pins.items()}, {
            "nextjs-fullstack/render.sh": "create-next-app",
            "nestjs-api/render.sh": "@nestjs/cli",
            "react-spa/render.sh": "create-vite",
        })
        for package, major in pins.values():
            self.assertGreater(major, 0, package)

    def test_network_error_is_not_reported_as_drift(self) -> None:
        with mock.patch.object(check_pins, "latest_major", side_effect=OSError("timed out")):
            self.assertEqual(check_pins.main(), 2)

    def test_workflow_files_exist(self) -> None:
        for rel in (".github/dependabot.yml", ".github/workflows/pins.yml"):
            self.assertTrue((ROOT / rel).is_file(), rel)


if __name__ == "__main__":
    unittest.main()
