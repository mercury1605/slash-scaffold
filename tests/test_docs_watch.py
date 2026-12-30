"""Offline tests for the docs watch (scripts/check_docs.py). Standard library only, no network.

Run: python3 -m unittest discover -s tests -v
"""

import contextlib
import http.client
import importlib.util
import io
import json
import re
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HARNESS = ROOT / "skills/scaffold/harness"
spec = importlib.util.spec_from_file_location("check_docs", ROOT / "scripts/check_docs.py")
check_docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_docs)

EVENTS, PAGES = check_docs.expected()
KNOWN = json.loads(check_docs.TOOLS.read_text(encoding="utf-8"))
SERVER = json.loads(check_docs.RECIPE.read_text(encoding="utf-8"))["mcp"]["server"]["url"]
AGENTS_RULE = """
| Your repository has | Claude reads |
| :- | :- |
| An `AGENTS.md`, and no `CLAUDE.md` | Your `AGENTS.md` |
| An `AGENTS.md` and a `CLAUDE.md` | Your `CLAUDE.md` files only |

* **Count, so Claude reads them instead of `AGENTS.md`**: a `CLAUDE.md`
* **Don't count, and keep loading alongside `AGENTS.md`**: your `~/.claude/CLAUDE.md` and `.claude/rules/` files

| Value | What Claude reads |
| :- | :- |
| `managed-only` | Only the managed `CLAUDE.md`. Your `AGENTS.md` and `.claude/rules/` files don't load |
"""


def tool_row(name: str, primary: bool = False) -> str:
    return f"<tr><td><p><code>{name}</code>{' (Primary)' if primary else ''}</p></td><td>Does createThings.</td></tr>"


def docs() -> dict[str, str]:
    """Pages in the shape of the real ones, with every name we expect."""
    pages: dict[str, str] = {}
    for key, (defined, mentioned) in PAGES.items():
        page, _, heading = key.partition("#")
        fields = "".join(f"| `{name}` | No | a \\| b |\n" for name in defined)
        text = f"{'## ' + heading if heading else ''}\n\n| Field | Required |\n| :- | :- |\n{fields}\n{' '.join(mentioned)}\n"
        url = check_docs.DOCS.format(page)
        pages[url] = pages.get(url, f"# {page}\n") + text + "\n```bash\n# a comment, not a heading\n```\n"
    pages[check_docs.DOCS.format("hooks")] += (
        "\n## Lifecycle\n\n| Event | When |\n| :- | :- |\n" + "".join(f"| `{name}` | x |\n" for name in sorted(EVENTS))
        + "\n## Hook events\n\n### Overview\n\n" + "".join(f"### {name}\n\n#### {name} example\n\n" for name in sorted(EVENTS))
        + "## Other\n\n| Field | Required |\n| :- | :- |\n| `onFailure` | No |\n| `command` | No |\n")
    pages[check_docs.DOCS.format("memory")] += AGENTS_RULE
    tools = [name for group in KNOWN.values() if isinstance(group, list) for name in group if name != "discover"]
    pages[KNOWN["source"]] = "<script>fakeJiraTool</script><table>" + tool_row("discover", True) + "".join(map(tool_row, tools)) + "</table>"
    pages[check_docs.ATLASSIAN_START] = f"Use {SERVER}."
    return pages


class DocsWatchTests(unittest.TestCase):
    def run_check(self, pages: dict) -> tuple[int, str]:
        def fetch(url: str) -> "str | None":
            if isinstance(pages[url], Exception):
                raise pages[url]
            return pages[url]

        out = io.StringIO()
        with mock.patch.object(check_docs, "fetch", fetch), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return check_docs.main(), out.getvalue()

    def changed(self, page: str, old: str, new: str) -> list[str]:
        pages = docs()
        url = page if page.startswith("https:") else check_docs.DOCS.format(page)
        self.assertIn(old, pages[url])
        pages[url] = pages[url].replace(old, new)
        code, out = self.run_check(pages)
        lines = out.splitlines()
        self.assertEqual(code, 10, out)
        self.assertTrue(all(line.startswith(f"- {url}: ") for line in lines), out)
        return [line.partition(f"{url}: ")[2] for line in lines]

    def test_no_change(self) -> None:
        self.assertEqual(self.run_check(docs()), (0, f"No changes in {len(docs())} pages.\n"))

    def test_changed_names_are_listed(self) -> None:
        self.assertEqual(self.changed("hooks", "### Stop\n", "### TurnEnd\n\n| `TurnEnd` | x |\n"),
                         ["hook event `Stop` is gone", "new hook event `TurnEnd`"])
        self.assertEqual(self.changed("hooks", "| `onFailure` | No | a", "| `failure` | No | a"),  # another table still has it
                         ['`onFailure` is gone under "Command hook fields"'])
        self.assertEqual(self.changed("hooks", "stop_hook_active", "stop_hook_active_count"), ['`stop_hook_active` is gone under "Stop input"'])
        self.assertEqual(self.changed("hooks", "## Common fields", "## Shared fields"), ['the section "Common fields" is gone'])
        self.assertEqual(self.changed("tools-reference", "| `Edit` |", "| `Change` |"), ["`Edit` is gone"])
        self.assertEqual(self.changed("skills", "CLAUDE_SKILL_DIR", ""), ["`CLAUDE_SKILL_DIR` is gone"])
        for old, new in (("`CLAUDE.md` files only", "`CLAUDE.md` and `AGENTS.md` files"),
                         ("`CLAUDE.md` files only", "`CLAUDE.md` files first, then the other one"),
                         (" and `.claude/rules/` files", ""),
                         ("a `CLAUDE.md`\n* **Don't count, and keep loading alongside `AGENTS.md`**: your `~/.claude/CLAUDE.md` and `.claude/rules/`",
                          "a `CLAUDE.md` and `.claude/rules/`\n* **Don't count, and keep loading alongside `AGENTS.md`**: your `~/.claude/CLAUDE.md`")):
            self.assertEqual(len(self.changed("memory", old, new)), 1, new)
        self.assertEqual(len(self.changed(check_docs.ATLASSIAN_START, "/v2/", "/v3/")), 1)

    def test_atlassian_tools(self) -> None:
        source = KNOWN["source"]
        self.assertEqual(self.changed(source, "<code>editJiraIssue</code>", "<code>x</code>"), ["tool `editJiraIssue` is gone"])
        self.assertEqual(len(self.changed(source, "(Primary)", "(Default)")), 1)
        new = "".join([tool_row("moveJiraIssue"), tool_row("createJiraThing"), tool_row("wipe", primary=True),
                       tool_row("createGoal"), tool_row("createJiraAlignItem")])  # the last two: hidden, other products
        self.assertEqual(self.changed(source, "</table>", new + "</table>"), [
            "new tool `createJiraThing`, an `ask` rule covers it", "new tool `moveJiraIssue`, no `ask` rule covers it: does it write?",
            "new tool `wipe`, no `ask` rule covers it: does it write?"])

    def test_a_missing_page_is_a_change_and_an_outage_is_not(self) -> None:
        url = check_docs.DOCS.format("skills")
        self.assertEqual(self.run_check({**docs(), url: None}), (10, f"- {url}: the page is gone\n"))
        for error in (OSError("timed out"), http.client.IncompleteRead(b"")):
            code, out = self.run_check({**docs(), url: error})
            self.assertEqual(code, 20)
            self.assertIn(f"{url}: could not be read ({type(error).__name__})", out)
        code, out = self.run_check({**docs(), url: OSError("timed out"), check_docs.ATLASSIAN_START: None})
        self.assertEqual((code, len(out.splitlines())), (30, 2))

    def test_fetch_retries_and_tells_gone_from_broken(self) -> None:
        def error(code: int) -> urllib.error.HTTPError:
            return urllib.error.HTTPError("https://x", code, "", None, None)

        with mock.patch("time.sleep"):
            with mock.patch("urllib.request.urlopen", side_effect=error(404)) as opened:
                self.assertIsNone(check_docs.fetch("https://x"))
                self.assertEqual(opened.call_count, 1)
            with mock.patch("urllib.request.urlopen", side_effect=[error(503), http.client.IncompleteRead(b""), io.BytesIO(b"ok")]):
                self.assertEqual(check_docs.fetch("https://x"), "ok")
            with mock.patch("urllib.request.urlopen", side_effect=error(503)), self.assertRaises(OSError):
                check_docs.fetch("https://x")


class WatchedNamesTests(unittest.TestCase):
    """docs/claude-code-paths.md lists every hook event and frontmatter field the harness uses."""

    def test_hook_events_are_the_ones_check_harness_knows(self) -> None:
        source = (ROOT / "scripts/check_harness.py").read_text(encoding="utf-8")
        self.assertEqual(EVENTS, set(re.findall(r'"(\w+)"', source.partition("HOOK_EVENTS = {")[2].partition("}")[0])))

    def test_frontmatter_fields_are_watched(self) -> None:
        files = [*HARNESS.rglob("SKILL.md"), *HARNESS.rglob("agents/*.md"), ROOT / "skills/scaffold/SKILL.md"]
        self.assertGreater(len(files), 6)
        for path in files:
            page = ("sub-agents" if path.parent.name == "agents" else "skills") + "#Frontmatter reference"
            block = path.read_text(encoding="utf-8").split("---\n")[1]
            with self.subTest(file=path.relative_to(ROOT).as_posix()):
                self.assertLessEqual(set(re.findall(r"^([\w-]+):", block, re.M)), set(PAGES[page][0]))


if __name__ == "__main__":
    unittest.main()
