#!/usr/bin/env python3
"""Report where a Claude Code session spent tokens (#52). Offline, read-only, standard library only.

Only numbers and identifiers (tool, program, agent type, block type) leave load():
transcripts are plaintext and can hold secrets, so content is never printed.

Usage: audit_tokens.py TRANSCRIPT.jsonl | --latest | --compare A.jsonl B.jsonl [--top N]
"""

import argparse
import json
import re
import shlex
import sys
from pathlib import Path

KEYS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")
BLOCK_ATTACHMENTS = ("instructions", "skill_listing", "prompt_snapshot", "mcp_instructions_delta",
                     "deferred_tools_delta", "agent_listing_delta")


def _zero() -> dict:
    return dict.fromkeys(KEYS, 0)


def _add(into: dict, usage: dict, share: float = 1) -> None:
    for key in KEYS:
        into[key] += usage[key] if share == 1 else usage[key] * share


def program_name(command: str, tool: str = "Bash") -> str:
    """First program of a shell command, without arguments, paths or env assignments."""
    # PowerShell never escapes with a backslash; in Bash an unquoted one before a word is a Windows path
    command = command.replace("\\", "/") if tool == "PowerShell" else re.sub(r"(?<=[\w.~-])\\(?=[\w.])", "/", command)
    try:
        lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        return "?"
    segment: list = []
    redirected = False
    for word in words + [";"]:
        operator = bool(word) and set(word) <= set("();<>|&")
        # arrays, arithmetic and process substitution put values where a program name would be
        if operator and "(" in word and (set(word) & set("<>") or "((" in word
                                         or (segment and segment[-1].endswith("="))):
            return "?"
        if operator and set(word) & set("<>"):
            if segment and segment[-1].isdigit():
                segment.pop()
            redirected = True
        elif redirected:
            redirected = False  # the redirect target is a file name, not a program
        elif operator:
            while segment and re.match(r"[A-Za-z_]\w*\+?=", segment[0]):
                if segment.pop(0).count("`") % 2:
                    return "?"  # an open backtick: the next words belong to the value
            if segment and segment[0] == "cd" and "".join(segment).count("`") % 2:
                return "?"
            if segment and segment[0] != "cd":
                name = re.split(r"[/\\]", segment[0])[-1]
                name = re.sub(r"\.(exe|cmd)$", "", name)
                return name if re.fullmatch(r"[\w.+-]+", name) else "?"
            segment = []
        else:
            segment.append(word)
    return "?"


def _read(path: Path, data: dict) -> list:
    records = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except ValueError:
                record = None
            if isinstance(record, dict):
                records.append(record)
            else:
                data["bad_lines"] += 1
    return records


def _is_prompt(record: dict, content, blocks: list) -> bool:
    """A user record someone typed, not a tool result, notification, summary or command output."""
    if record.get("isSidechain") or record.get("isCompactSummary"):
        return False
    if (record.get("origin") or {}).get("kind") == "task-notification":
        return False
    if any(b.get("type") == "tool_result" for b in blocks):
        return False
    text = content if isinstance(content, str) else next((b.get("text", "") for b in blocks), "")
    return not str(text).startswith(("<local-command-stdout>", "<local-command-stderr>", "<bash-stdout>",
                                     "<task-notification>", "[Request interrupted"))


def _parse(path: Path, data: dict) -> list:
    """Return the responses of one file, one entry per message.id."""
    responses: dict = {}
    turn = -1
    for record in _read(path, data):
        kind = record.get("type")
        if kind == "attachment":
            attachment = record.get("attachment") or {}
            name = attachment.get("type")
            if name in BLOCK_ATTACHMENTS:
                data["blocks"][name] = data["blocks"].get(name, 0) + len(json.dumps(attachment))
            continue
        message = record.get("message")
        if kind not in ("user", "assistant") or not isinstance(message, dict):
            continue
        content = message.get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if kind == "user":
            if record.get("isMeta"):
                size = len(content) if isinstance(content, str) else sum(len(b.get("text", "")) for b in blocks)
                data["blocks"]["skill or command text"] = data["blocks"].get("skill or command text", 0) + size
            elif _is_prompt(record, content, blocks):
                turn += 1
            continue
        key = message.get("id") or record.get("uuid") or len(responses)
        response = responses.setdefault(key, {"usage": None, "tools": {}, "turn": max(turn, 0)})
        usage = message.get("usage")
        if isinstance(usage, dict):
            response["usage"] = {k: usage.get(k) or 0 for k in KEYS}
        for index, block in enumerate(blocks):
            if block.get("type") == "tool_use":
                response["tools"][block.get("id") or f"{key}:{index}"] = block
    data["missing_usage"] += sum(r["usage"] is None for r in responses.values())
    found = [r for r in responses.values() if r["usage"] is not None]
    data["responses"] += len(found)
    return found


def load(path: Path) -> dict:
    path = Path(path)
    data: dict = {"turns": [], "turn_numbers": [], "total": _zero(), "tools": {}, "programs": {}, "subagents": {},
                  "blocks": {}, "responses": 0, "missing_usage": 0, "bad_lines": 0}
    turns: dict = {}
    for response in _parse(path, data):
        usage, calls = response["usage"], list(response["tools"].values())
        _add(data["total"], usage)
        _add(turns.setdefault(response["turn"], _zero()), usage)
        for call in calls:
            _add(data["tools"].setdefault(str(call.get("name", "?")), _zero()), usage, 1 / len(calls))
            command = (call.get("input") or {}).get("command")
            if call.get("name") in ("Bash", "PowerShell") and isinstance(command, str):
                _add(data["programs"].setdefault(program_name(command, call["name"]), _zero()), usage, 1 / len(calls))
    data["turn_numbers"] = [i + 1 for i in sorted(turns)]
    data["turns"] = [turns[i] for i in sorted(turns)]
    for file in sorted(path.with_suffix("").glob("subagents/agent-*.jsonl")):
        try:
            meta = json.loads(file.with_suffix(".meta.json").read_text(encoding="utf-8"))
            agent_type = str(meta.get("agentType", "agent"))
        except (OSError, ValueError, AttributeError):
            agent_type = "agent"
        spent = data["subagents"].setdefault(f"{agent_type} {file.stem[len('agent-'):]}", _zero())
        blocks = dict(data["blocks"])
        for response in _parse(file, data):
            _add(spent, response["usage"])
            _add(data["total"], response["usage"])
        data["blocks"] = blocks  # the report shows what the main session loaded
    return data


COLUMNS = f"{'':<34}{'input':>12}{'cache read':>12}{'cache write':>12}{'output':>12}"


def _row(label: str, usage: dict) -> str:
    label = label.encode("ascii", "replace").decode()[:33]
    return f"{label:<34}" + "".join(f"{round(usage[k]):>12}" for k in KEYS)


def _table(title: str, rows: dict) -> list:
    if not rows:
        return []
    ordered = sorted(rows.items(), key=lambda item: -sum(item[1].values()))
    return ["", title, COLUMNS] + [_row(name, usage) for name, usage in ordered]


def _warnings(data: dict) -> list:
    lines = []
    if data["missing_usage"]:
        lines.append(f"warning: {data['missing_usage']} responses have no usage and are not counted")
    if data["bad_lines"]:
        lines.append(f"warning: skipped {data['bad_lines']} unreadable line(s)")
    return lines


def render(data: dict, top: int = 5) -> str:
    lines = [f"{data['responses']} responses, {len(data['turns'])} turns", COLUMNS, _row("total", data["total"])]
    turns = sorted(zip(data["turn_numbers"], data["turns"]), key=lambda item: -sum(item[1].values()))[:max(top, 0)]
    if turns:
        lines += ["", "most expensive turns (main session)", COLUMNS]
        lines += [_row(f"turn {number}", usage) for number, usage in turns]
    lines += _table("tools (estimate: each response split evenly over its calls)", data["tools"])
    lines += _table("shell programs (estimate)", data["programs"])
    lines += _table("subagents", data["subagents"])
    if data["blocks"]:
        lines += ["", "loaded blocks (characters)"]
        lines += [f"{name:<34}{size:>12}" for name, size in sorted(data["blocks"].items(), key=lambda i: -i[1])]
    for warning in _warnings(data):
        lines += ["", warning]
    return "\n".join(lines)


def render_compare(a: dict, b: dict) -> str:
    def by_type(data: dict) -> dict:
        # agent ids differ between runs, so compare by agent type
        merged: dict = {}
        for name, usage in data["subagents"].items():
            _add(merged.setdefault(name.rsplit(" ", 1)[0], _zero()), usage)
        return merged

    first, second = by_type(a), by_type(b)
    groups = [("total", a["total"], b["total"])]
    groups += [(name, first.get(name, _zero()), second.get(name, _zero())) for name in sorted({*first, *second})]
    lines: list = []
    for name, left, right in groups:
        lines += ["", name, COLUMNS, _row("A", left), _row("B", right),
                  _row("B-A", {k: right[k] - left[k] for k in KEYS})]
    for side, data in (("A", a), ("B", b)):
        lines += [f"{side}: {warning}" for warning in _warnings(data)]
    return "\n".join(lines[1:])


def latest_transcript(cwd: Path, root: Path):
    folder = root / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
    return max(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, default=None)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Token usage of a Claude Code transcript (numbers only).")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("path", nargs="?", type=Path)
    source.add_argument("--latest", action="store_true", help="newest transcript of the current directory")
    source.add_argument("--compare", nargs=2, type=Path, metavar=("A", "B"))
    parser.add_argument("--top", type=int, default=5)
    args = parser.parse_args(argv)

    paths = args.compare or [args.path]
    if args.latest:
        root = Path.home() / ".claude/projects"
        newest = latest_transcript(Path.cwd(), root)
        if newest is None:
            print(f"no transcript for {Path.cwd()} under {root}", file=sys.stderr)
            return 1
        paths = [newest]
    loaded = []
    for path in paths:
        try:
            data = load(path)
        except OSError as error:
            print(f"cannot read {path}: {error.strerror}", file=sys.stderr)
            return 1
        if not data["responses"]:
            print(f"no usage found in {path}", file=sys.stderr)
            return 1
        loaded.append(data)
    print(render_compare(*loaded) if args.compare else render(loaded[0], args.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
