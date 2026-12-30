"""The team tool recipes (--tools jira,github): rules, .mcp.json, the /ticket skill, and what an upgrade keeps."""

from __future__ import annotations

import fnmatch
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills/scaffold/scripts"
TOOLS = ROOT / "skills/scaffold/harness/tools"
ROVO = {"type": "http", "url": "https://mcp.atlassian.com/v2/mcp"}
PROPOSED = ".mcp.json.scaffold-proposed"


class ToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name) / "shop"
        self.dir.mkdir()
        (self.dir / "package.json").write_text('{"name": "shop", "scripts": {"test": "node --test"}}', encoding="utf-8")
        self.harness = Path(self._tmp.name) / "harness.json"

    def script(self, name: str, *args: str, code: int = 0) -> dict:
        done = subprocess.run([sys.executable, str(SCRIPTS / name), *args], capture_output=True, text=True)
        self.assertEqual(done.returncode, code, done.stderr)
        return json.loads(done.stdout) if code == 0 else {"error": done.stderr}

    def render(self, *extra: str, code: int = 0) -> dict:
        self.script("inspect_project.py", str(self.dir), "--emit-harness", str(self.harness))
        return self.script("render_harness.py", "--harness-file", str(self.harness), "--skills", "none", "--name", "shop", "--out", str(self.dir), *extra, code=code)

    def read(self, rel: str) -> dict:
        return json.loads((self.dir / rel).read_text(encoding="utf-8"))

    def test_recipes_are_dated_and_hold_no_secrets(self) -> None:
        for path in TOOLS.glob("*/recipe.json"):
            recipe = json.loads(path.read_text(encoding="utf-8"))
            self.assertRegex(recipe["checked"], r"^\d{4}-\d\d-\d\d$")
            self.assertTrue(recipe["tested"] and recipe["source"].startswith("https://"))
            self.assertLessEqual(set(recipe.get("mcp", {}).get("server", {})), {"type", "url"})  # no headers, env or tokens
            self.assertEqual(set(recipe["allow"]) & set(recipe["ask"]), set())

    def test_every_documented_tool_that_writes_asks_first(self) -> None:
        tools = json.loads((ROOT / "tests/fixtures/atlassian-tools.json").read_text(encoding="utf-8"))
        rules = [r.replace("{server}", "x") for r in json.loads((TOOLS / "jira/recipe.json").read_text(encoding="utf-8"))["ask"]]
        for group, asks in (("visibleWrite", True), ("jiraWrite", True), ("read", False)):
            for tool in tools[group]:
                self.assertEqual(any(fnmatch.fnmatchcase(f"mcp__x__{tool}", rule) for rule in rules), asks, tool)
        skill = (TOOLS / "jira/.claude/skills/ticket/SKILL.md").read_text(encoding="utf-8")
        for tool in re.findall(r"- mcp__\{\{JIRA_SERVER\}\}__(\w+)", skill):  # allowed without a question: only reading
            self.assertIn(tool, tools["read"])

    def test_both_tools_in_a_project_without_mcp_json(self) -> None:
        created = self.render("--tools", "jira,github")["created"]
        self.assertIn(".claude/skills/ticket/SKILL.md", created)
        self.assertFalse([rel for rel in created if "recipe" in rel])
        self.assertEqual(self.read(".mcp.json"), {"mcpServers": {"atlassian": ROVO}})
        rules = self.read(".claude/settings.json")["permissions"]
        self.assertIn("mcp__atlassian__create*", rules["ask"])
        self.assertLessEqual({"Bash(git push *)", "Bash(gh pr merge *)", "PowerShell(gh pr merge *)"}, set(rules["ask"]))
        self.assertIn("Bash(gh pr view *)", rules["allow"])
        text = (self.dir / ".claude/rules/slash-scaffold.md").read_text(encoding="utf-8")
        self.assertIn("`/ticket PROJ-123`", text)
        self.assertIn("Use the `gh` command", text)

    def test_github_alone_adds_no_server_and_none_adds_nothing(self) -> None:
        self.assertNotIn(".mcp.json", self.render("--tools", "github", "--dry-run")["created"])
        self.render()
        text = (self.dir / ".claude/rules/slash-scaffold.md").read_text(encoding="utf-8") + json.dumps(self.read(".claude/settings.json"))
        self.assertNotRegex(text, r"Jira|gh |mcp__")

    def test_existing_mcp_json_is_merged_into_a_proposal(self) -> None:
        mine = {"mcpServers": {"đb": {"command": "db-server", "env": {"TOKEN": "s3cret"}}}, "note": "mine"}
        (self.dir / ".mcp.json").write_text(json.dumps(mine), encoding="utf-8")
        plan = self.render("--tools", "jira", "--dry-run")
        self.assertEqual(plan["mcpAdds"], {"atlassian": ROVO})
        self.assertNotIn("s3cret", json.dumps(plan))
        self.assertFalse((self.dir / PROPOSED).exists())
        self.render("--tools", "jira")
        self.assertEqual(self.read(".mcp.json"), mine)
        self.assertEqual(self.read(PROPOSED), {**mine, "mcpServers": {**mine["mcpServers"], "atlassian": ROVO}})

    def test_an_existing_atlassian_server_is_used_under_its_own_name(self) -> None:
        text = '{"mcpServers": {"my.jira": {"type": "sse", "url": "https://mcp.atlassian.com/v1/sse"}, "odd": null}}'
        (self.dir / ".mcp.json").write_text(text, encoding="utf-8")
        self.assertEqual(self.render("--tools", "jira")["alreadyMerged"], [".mcp.json"])  # the user's: not in the lock
        self.assertIn(".claude/settings.json", self.render("--tools", "jira")["unchanged"])
        self.assertIn("mcp__my_jira__create*", self.read(".claude/settings.json")["permissions"]["ask"])
        self.assertIn("mcp__my_jira__getJiraIssue", (self.dir / ".claude/skills/ticket/SKILL.md").read_text(encoding="utf-8"))

    def test_other_ways_to_reach_atlassian_are_recognised(self) -> None:
        for server in ({"command": "npx", "args": ["-y", "mcp-remote", "https://mcp.atlassian.com/v2/mcp"]},
                       {"type": "http", "url": "${ATLASSIAN_MCP_URL:-https://MCP.atlassian.com/v2/mcp}"}):
            servers = {"odd": {"type": "http", "url": "http://[::1/mcp"}, "work": server, "home": ROVO}
            (self.dir / ".mcp.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
            self.assertNotIn("mcpAdds", self.render("--tools", "jira", "--dry-run"))
        self.render("--tools", "jira")
        ask = self.read(".claude/settings.json")["permissions"]["ask"]
        self.assertLessEqual({"mcp__work__create*", "mcp__home__create*"}, set(ask))

    def test_a_server_without_a_type_gets_one(self) -> None:
        (self.dir / ".mcp.json").write_text(json.dumps({"mcpServers": {"jira": {"url": ROVO["url"]}}}), encoding="utf-8")
        self.assertEqual(self.render("--tools", "jira")["mcpAdds"], {"jira": {"type": "http"}})
        self.assertEqual(self.read(PROPOSED), {"mcpServers": {"jira": ROVO}})

    def test_other_servers_called_atlassian_are_left_alone(self) -> None:
        mine = {"atlassian": {"command": "docker"}, "atlassian-2": {"command": "mine"},
                "other": {"type": "http", "url": "https://mcp.atlassian.com.example.org/mcp"}}
        (self.dir / ".mcp.json").write_text(json.dumps({"mcpServers": mine}), encoding="utf-8")
        self.render("--tools", "jira")
        self.assertEqual(self.read(PROPOSED)["mcpServers"], {**mine, "atlassian-3": ROVO})

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_a_git_ignored_mcp_json_is_never_copied(self) -> None:
        subprocess.run(["git", "init", "-q"], cwd=self.dir, check=True)
        (self.dir / ".gitignore").write_text(".mcp.json\n", encoding="utf-8")
        (self.dir / ".mcp.json").write_text('{"mcpServers": {"x": {"headers": {"Authorization": "Bearer s3cret"}}}}', encoding="utf-8")
        result = self.render("--tools", "jira")
        self.assertEqual(result["mcpAdds"], {"atlassian": ROVO})
        self.assertNotIn("s3cret", json.dumps(result))
        self.lock(result, ["jira"])
        self.script("upgrade_project.py", str(self.dir))
        copies = [path.name for path in self.dir.rglob("*") if path.is_file() and b"s3cret" in path.read_bytes()]
        self.assertEqual(copies, [".mcp.json"])

    def test_gh_commands_that_write_or_print_the_environment_ask(self) -> None:
        recipe = json.loads((TOOLS / "github/recipe.json").read_text(encoding="utf-8"))

        def matches(key: str, command: str) -> bool:
            return any(fnmatch.fnmatchcase(f"Bash({command} )", rule) for rule in recipe[key])

        for command in ("gh pr new", "gh pr merge 5", "gh issue new -t x", "gh release new v1", "gh secret set A", "gh repo archive",
                        "gh pr list --json number --jq env.GH_TOKEN", "gh pr view 5 --json title -q $ENV.GH_TOKEN", "gh api user"):
            self.assertTrue(matches("ask", command), command)
        for command in ("gh pr list --search create", "gh issue view 5 --comments", "gh run view 5 --log-failed", "gh pr diff 5"):
            self.assertTrue(matches("allow", command), command)
            self.assertFalse(matches("ask", command), command)

    def test_bad_input_stops_before_writing(self) -> None:
        self.assertIn("unknown tool 'trello'", self.render("--tools", "trello", code=1)["error"])
        self.assertIn("standard or full", self.render("--tools", "jira", "--level", "minimal", code=2)["error"])
        for text in ("{", "[]", '{"mcpServers": []}'):
            (self.dir / ".mcp.json").write_text(text, encoding="utf-8")
            self.assertIn(".mcp.json", self.render("--tools", "jira", code=1)["error"])
        self.assertFalse((self.dir / ".claude").exists())

    def lock(self, result: dict, tools: list) -> None:
        run = {"project": "shop", "choices": {"harness": "standard", "tools": tools}, "files": result}
        subprocess.run([sys.executable, str(SCRIPTS / "write_lock.py"), "--out", str(self.dir)], input=json.dumps(run),
                       text=True, check=True, capture_output=True)

    def test_upgrade_keeps_the_tools_and_respects_a_removed_server(self) -> None:
        self.lock(self.render("--tools", "jira"), ["jira"])
        self.assertEqual(self.read("scaffold.lock.json")["choices"]["tools"], ["jira"])
        same = self.script("upgrade_project.py", str(self.dir))
        self.assertEqual((same["created"], same["proposed"]), ([], []))
        # Renamed: the skill and the rules follow. Replaced by another server or removed: nothing is offered again.
        (self.dir / ".mcp.json").write_text(json.dumps({"mcpServers": {"tickets": ROVO}}), encoding="utf-8")
        self.assertEqual(self.script("upgrade_project.py", str(self.dir), "--dry-run")["proposed"],
                         [".claude/settings.json.scaffold-proposed", ".claude/skills/ticket/SKILL.md.scaffold-proposed"])
        for servers in ({"atlassian": {"command": "docker"}}, {}):
            (self.dir / ".mcp.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
            self.assertEqual(self.script("upgrade_project.py", str(self.dir))["proposed"], [])
        (self.dir / ".mcp.json").write_text("{", encoding="utf-8")
        self.assertIn(str(self.dir / ".mcp.json"), self.script("upgrade_project.py", str(self.dir), code=1)["error"])

    def test_upgrade_merges_the_server_into_the_users_file(self) -> None:
        (self.dir / ".mcp.json").write_text('{"mcpServers": {"db": {"command": "db"}}}', encoding="utf-8")
        self.lock(self.render(), ["jira"])
        result = self.script("upgrade_project.py", str(self.dir))
        self.assertIn(PROPOSED, result["proposed"])
        self.assertEqual(set(self.read(PROPOSED)["mcpServers"]), {"db", "atlassian"})
        self.assertIn(PROPOSED, self.script("upgrade_project.py", str(self.dir))["kept"])
        (self.dir / PROPOSED).unlink()  # not merged and deleted: the user does not want it
        self.assertNotIn(PROPOSED, self.script("upgrade_project.py", str(self.dir))["proposed"])


if __name__ == "__main__":
    unittest.main()
