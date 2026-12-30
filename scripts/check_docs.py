#!/usr/bin/env python3
"""Compare the names the harness relies on with the current docs of Claude Code and Atlassian.

    python3 scripts/check_docs.py        (needs network access; standard library only)

The names come from docs/claude-code-paths.md ("Hook events" and "Names the docs watch looks for") and, for the
Jira recipe, from tests/fixtures/atlassian-tools.json. Only names are compared, not prose, so a reworded page
can still give a false alarm, and a change of behaviour under the same name is not seen.

Prints a Markdown list. Exit code 0: nothing changed. 10: changes. 20: no changes, but a page could not be read.
30: both. Any other code is a crash (Python itself uses 1 and 2). A page that is gone (404 or 410) is a change.
Used by .github/workflows/docs-watch.yml.
"""

from __future__ import annotations

import fnmatch
import html
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATHS_DOC = ROOT / "docs/claude-code-paths.md"
TOOLS = ROOT / "tests/fixtures/atlassian-tools.json"
RECIPE = ROOT / "skills/scaffold/harness/tools/jira/recipe.json"
DOCS = "https://code.claude.com/docs/en/{}.md"
ATLASSIAN_START = "https://support.atlassian.com/atlassian-ai-gateway/docs/get-started-with-the-atlassian-remote-mcp-server/"


def names(text: str) -> list[str]:
    return re.findall(r"`([^`]+)`", text)


def section(text: str, heading: str) -> str:
    """The text under a heading, up to the next one of the same or a higher level. Empty when there is no such heading."""
    # A comment in a code block is not a heading.
    text = re.sub(r"^ *```.*?^ *```", lambda block: re.sub(r"^#", " #", block[0], flags=re.M), text, flags=re.M | re.S)
    start = re.search(rf"^(#+) {re.escape(heading)}\s*$", text, re.M)
    if not start:
        return ""
    rest = text[start.end():]
    end = re.search(rf"^#{{1,{len(start[1])}}} ", rest, re.M)
    return rest[: end.start()] if end else rest


def rows(text: str) -> list[list[str]]:
    """The cells of every Markdown table row."""
    return [[cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]] for line in text.splitlines() if line.startswith("|")]


def expected() -> tuple[set[str], dict[str, tuple[list[str], list[str]]]]:
    """The hook events, and per docs page (or `page#Heading`) the names it defines and the names it mentions."""
    doc = PATHS_DOC.read_text(encoding="utf-8")
    events = set(names(section(doc, "Hook events").partition("The same list")[0]))
    pages = {names(page)[0]: (names(defined), names(mentioned))
             for page, defined, mentioned in rows(section(doc, "Names the docs watch looks for"))[2:]}
    return events, pages


def missing_names(page: str, defined: list[str], mentioned: list[str]) -> list[str]:
    """Defined: the name alone is a heading or the first cell of a table row. Mentioned: it is anywhere on the page."""
    first_cells = {row[0] for row in rows(page)}
    headings = set(re.findall(r"^#+ (.+?)\s*$", page, re.M))
    gone = [name for name in defined if f"`{name}`" not in first_cells | headings]
    # Whole names only: `stop_hook_active` is not in `stop_hook_active_count`.
    return gone + [name for name in mentioned if not re.search(
        (r"(?<!\w)" if name[0].isalnum() else "") + re.escape(name) + (r"(?!\w)" if name[-1].isalnum() else ""), page)]


def page_changes(page: str, wanted: dict[str, tuple[list[str], list[str]]]) -> list[str]:
    """`wanted`: heading ("" for the whole page) -> the names defined and mentioned under it."""
    changes = []
    for heading, (defined, mentioned) in wanted.items():
        text = section(page, heading) if heading else page
        where = f' under "{heading}"' if heading else ""
        changes += [f"`{name}` is gone{where}" for name in missing_names(text, defined, mentioned)] if text else [
            f'the section "{heading}" is gone']
    return changes


def event_changes(page: str, events: set[str]) -> list[str]:
    listed = {row[0] for row in rows(page)}  # the table of events; other headings are not events
    current = {name for name in re.findall(r"^### `?(\w+)`?\s*$", section(page, "Hook events"), re.M)
               if name in events or f"`{name}`" in listed}
    return ([f"hook event `{name}` is gone" for name in sorted(events - current)]
            + [f"new hook event `{name}`" for name in sorted(current - events)])


def agents_md_changes(page: str) -> list[str]:
    """Why an existing project gets a rules file and no CLAUDE.md."""
    changes = []
    if not any(len(row) == 2 and {"AGENTS.md", "CLAUDE.md"} <= set(names(row[0])) and "CLAUDE.md" in names(row[1])
               and "AGENTS.md" not in names(row[1]) and row[1].endswith("only") for row in rows(page)):
        changes.append("no table row says that a `CLAUDE.md` is read instead of `AGENTS.md`")
    if not any(re.search(r"alongside `AGENTS\.md`.*`\.claude/rules/`", line) for line in page.splitlines()):
        changes.append("no line says that `.claude/rules/` loads alongside `AGENTS.md`")
    return changes


def atlassian_changes(page: str) -> list[str]:
    """Known tools that are gone, and new tools that Claude sees by default ("Primary") or that are about Jira."""
    known = json.loads(TOOLS.read_text(encoding="utf-8"))
    relevant = {*known["visibleWrite"], *known["jiraWrite"], *(name for name in known["read"] if "Jira" in name)}
    current, primary = set(), set()
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)
    for cell in re.findall(r"<tr[^>]*>\s*<td[^>]*>(.*?)</td>", text, re.S):
        found = re.findall(r"\b[a-z]+(?:[A-Z][a-z]*)*\b", html.unescape(re.sub(r"<[^>]+>", " ", cell)).partition("(")[0])
        current |= set(found)
        if "(Primary)" in cell:
            primary |= set(found)
    new = {name for name in current if name in primary or ("Jira" in name and "JiraAlign" not in name)}
    ask = json.loads(RECIPE.read_text(encoding="utf-8"))["ask"]
    changes = [f"tool `{name}` is gone" for name in sorted(relevant - current)]
    if not primary:
        changes.append("no tool is marked (Primary) any more, so new default tools are not found")
    for name in sorted(new - {name for group in known.values() if isinstance(group, list) for name in group}):
        asks = any(fnmatch.fnmatchcase(name, rule.rpartition("__")[2]) for rule in ask)
        changes.append(f"new tool `{name}`, " + ("an `ask` rule covers it" if asks else "no `ask` rule covers it: does it write?"))
    return changes


def server_changes(page: str) -> list[str]:
    url = json.loads(RECIPE.read_text(encoding="utf-8"))["mcp"]["server"]["url"]
    return [] if url in page else [f"the server address `{url}` is gone"]


def fetch(url: str) -> str | None:
    """The page, or None when it is gone. OSError or HTTPException when it cannot be read."""
    request = urllib.request.Request(url, headers={"User-Agent": "docs-watch"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):
                return None
            error: Exception = exc
        except (OSError, http.client.HTTPException) as exc:  # a connection that drops midway is not an OSError
            error = exc
        if attempt < 2:
            time.sleep(5)
    raise error


def main() -> int:
    events, pages = expected()
    changes, unread = [], []
    wanted: dict[str, dict] = {}
    for name, lists in pages.items():
        page_name, _, heading = name.partition("#")
        wanted.setdefault(DOCS.format(page_name), {})[heading] = lists
    checks = {url: (lambda page, names=names: page_changes(page, names)) for url, names in wanted.items()}
    extra = {DOCS.format("hooks"): lambda page: event_changes(page, events), DOCS.format("memory"): agents_md_changes}
    checks[json.loads(TOOLS.read_text(encoding="utf-8"))["source"]] = atlassian_changes
    checks[ATLASSIAN_START] = server_changes
    for url, check in checks.items():
        try:
            page = fetch(url)
        except (OSError, http.client.HTTPException) as exc:
            unread.append(f"- {url}: could not be read ({type(exc).__name__}), so it was not compared")
            continue
        found = ["the page is gone"] if page is None else check(page) + extra.get(url, lambda _page: [])(page)
        changes += [f"- {url}: {change}" for change in found]
    print("\n".join(changes + unread) or f"No changes in {len(checks)} pages.")
    return (10 if changes else 0) + (20 if unread else 0)


if __name__ == "__main__":
    sys.exit(main())
