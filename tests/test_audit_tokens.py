"""Offline tests for scripts/audit_tokens.py on a redacted transcript fixture.

Run: python3 -m unittest discover -s tests -v   (standard library only, no network)
"""

import contextlib
import io
import json
import os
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

    def test_program_name_powershell_backslashes(self):
        self.assertEqual(audit.program_name(r".\private\run.ps1 -x", "PowerShell"), "run.ps1")
        self.assertEqual(audit.program_name(r"node_modules\.bin\vitest run", "PowerShell"), "vitest")
        self.assertEqual(audit.program_name(r"node_modules\.bin\vitest run", "Bash"), "vitest")

    def test_program_name_skips_redirect_targets(self):
        self.assertEqual(audit.program_name("> private.txt npm test"), "npm")
        self.assertEqual(audit.program_name("2>&1 npm test"), "npm")
        self.assertEqual(audit.program_name("npm test > private.txt"), "npm")
        self.assertEqual(audit.program_name("> private.txt"), "?")

    def test_program_name_never_prints_values(self):
        for command in ("TOKENS=(ghp_FAKEsecret123 other)", "arr=(hunter2); echo", "arr+=( hunter2 )",
                        "KEY=`echo hunter2 | base64`", "TOKEN=`pass show prodsecret`",
                        "cd `cat f | grep hunter2`; ls", "N=$((hunter2+1))", "> >(tee hunter2) npm test"):
            self.assertEqual(audit.program_name(command), "?", command)
        self.assertEqual(audit.program_name("X=$(date) npm test"), "date")
        self.assertEqual(audit.program_name('git commit -m "use `x`"'), "git")
        self.assertEqual(audit.program_name(r".\secret-\x"), "x")


class TurnTest(unittest.TestCase):
    def test_only_prompts_start_a_turn_and_numbers_are_kept(self):
        def prompt(content, **extra):
            return {"type": "user", "message": {"content": content}, **extra}

        def reply(key):
            return {"type": "assistant", "message": {"id": key, "content": [], "usage": usage(1, 0, 0, 1)}}

        records = [prompt("first, never answered"), prompt("second"), reply("a"),
                   prompt("done", origin={"kind": "task-notification"}), reply("b"),
                   prompt("summary", isCompactSummary=True), reply("c"),
                   prompt("<local-command-stdout>ok</local-command-stdout>"), reply("d"),
                   prompt([{"type": "text", "text": "[Request interrupted by user]"}]), reply("e")]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.jsonl"
            path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
            data = audit.load(path)
        self.assertEqual(data["turns"], [usage(5, 0, 0, 5)])
        self.assertIn("turn 2 ", audit.render(data))


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = audit.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTest(unittest.TestCase):
    def test_render_never_prints_content(self):
        code, out, _ = run(str(SESSION))
        self.assertEqual(code, 0)
        self.assertTrue(out.isascii())
        for secret in ("SECRET", "/x", "npm test"):
            self.assertNotIn(secret, out)
        for expected in ("257920", "npm", "verifier a1", "estimate", "skipped 1 unreadable line"):
            self.assertIn(expected, out)

    def test_compare_shows_delta(self):
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / "b.jsonl"
            message = {"id": "m", "content": [], "usage": usage(1, 0, 0, 10)}
            other.write_text(json.dumps({"type": "assistant", "message": message}) + "\n", encoding="utf-8")
            code, out, _ = run("--compare", str(SESSION), str(other))
        self.assertEqual(code, 0)
        self.assertIn("-2470", out)
        self.assertIn("verifier", out)

    def test_compare_keeps_warnings(self):
        code, out, _ = run("--compare", str(SESSION), str(SESSION))
        self.assertEqual(code, 0)
        self.assertIn("A: warning: skipped 1 unreadable line", out)
        self.assertIn("B: warning: skipped 1 unreadable line", out)

    def test_latest_picks_newest_for_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "D--my-app"
            folder.mkdir()
            for name, age in (("old", 100), ("new", 10)):
                (folder / f"{name}.jsonl").write_text("", encoding="utf-8")
                os.utime(folder / f"{name}.jsonl", (1_000_000 - age,) * 2)
            self.assertEqual(audit.latest_transcript(Path("D:/my app"), Path(tmp)).stem, "new")
            self.assertIsNone(audit.latest_transcript(Path("D:/other"), Path(tmp)))

    def test_no_usage_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "e.jsonl"
            empty.write_text("", encoding="utf-8")
            code, _, err = run(str(empty))
        self.assertEqual(code, 1)
        self.assertIn("no usage", err)

    def test_missing_path_exits_1(self):
        code, _, err = run("does-not-exist.jsonl")
        self.assertEqual(code, 1)
        self.assertIn("does-not-exist.jsonl", err)

    def test_latest_without_transcripts_names_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("HOME"), os.environ.get("USERPROFILE")
            os.environ["HOME"] = os.environ["USERPROFILE"] = tmp
            try:
                code, _, err = run("--latest")
            finally:
                for key, value in zip(("HOME", "USERPROFILE"), old):
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
        self.assertEqual(code, 1)
        self.assertIn(".claude", err)


if __name__ == "__main__":
    unittest.main()
