"""Offline tests for scripts/audit_tokens.py on a redacted transcript fixture.

Run: python3 -m unittest discover -s tests -v   (standard library only, no network)
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import audit_tokens as audit  # noqa: E402

SESSION = ROOT / "tests/fixtures/transcript/session.jsonl"


def usage(inp, read, write, out):
    return dict(zip(audit.KEYS, (inp, read, write, out)))


class LoadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = audit.load(SESSION)

    def test_usage_counted_once_per_message_id(self):
        self.assertEqual(self.data["total"], usage(8, 257920, 117644, 2480))
        self.assertEqual(self.data["responses"], 4)
        self.assertEqual(self.data["turns"], [usage(6, 257920, 69233, 2219)])

    def test_tools_split_evenly_and_sum_back(self):
        tools = self.data["tools"]
        self.assertEqual(sorted(tools), ["Bash", "Read", "Write"])
        self.assertAlmostEqual(tools["Read"]["output_tokens"], 703 * 2 / 3)
        for key, expected in usage(4, 109725, 68985, 1035).items():
            self.assertAlmostEqual(sum(t[key] for t in tools.values()), expected)
        self.assertEqual(list(self.data["programs"]), ["npm"])

    def test_subagent_keyed_by_agent_type(self):
        self.assertEqual(self.data["subagents"], {"verifier a1": usage(2, 0, 48411, 261)})

    def test_loaded_blocks_sized(self):
        self.assertEqual(self.data["blocks"]["skill or command text"], 1)
        self.assertGreater(self.data["blocks"]["instructions"], 40)

    def test_bad_line_counted_not_fatal(self):
        self.assertEqual(self.data["bad_lines"], 1)

    def test_missing_usage_is_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.jsonl"
            path.write_text(json.dumps({"type": "assistant", "message": {"id": "m", "content": []}}) + "\n",
                            encoding="utf-8")
            data = audit.load(path)
        self.assertEqual((data["missing_usage"], data["responses"]), (1, 0))


class ProgramNameTest(unittest.TestCase):
    def test_program_name_hides_arguments_and_env(self):
        self.assertEqual(audit.program_name("cd /x && TOKEN=SECRET npm test"), "npm")
        self.assertEqual(audit.program_name('"C:/Program Files/nodejs/npm.cmd" ci'), "npm")
        self.assertEqual(audit.program_name('TOKEN="a b;c" git push'), "git")
        self.assertEqual(audit.program_name("echo 'unclosed SECRET"), "?")
        self.assertEqual(audit.program_name("$SECRET_CMD --x"), "?")
        self.assertEqual(audit.program_name(""), "?")


if __name__ == "__main__":
    unittest.main()
