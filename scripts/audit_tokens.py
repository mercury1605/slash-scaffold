#!/usr/bin/env python3
"""Report where a Claude Code session spent tokens (#52). Offline, read-only, standard library only.

Only numbers and identifiers (tool, program, agent type, block type) leave load():
transcripts are plaintext and can hold secrets, so content is never printed.
"""

import json
import re
import shlex
from pathlib import Path

KEYS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")
BLOCK_ATTACHMENTS = ("instructions", "skill_listing", "prompt_snapshot", "mcp_instructions_delta",
                     "deferred_tools_delta", "agent_listing_delta")


def _zero() -> dict:
    return dict.fromkeys(KEYS, 0)


def _add(into: dict, usage: dict, share: float = 1) -> None:
    for key in KEYS:
        into[key] += usage[key] if share == 1 else usage[key] * share


def program_name(command: str) -> str:
    """First program of a shell command, without arguments, paths or env assignments."""
    try:
        lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        return "?"
    segment: list = []
    for word in words + [";"]:
        if word and set(word) <= set("();<>|&"):
            while segment and re.match(r"[A-Za-z_]\w*=", segment[0]):
                segment.pop(0)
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
            elif not record.get("isSidechain") and not any(b.get("type") == "tool_result" for b in blocks):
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
    data: dict = {"turns": [], "total": _zero(), "tools": {}, "programs": {}, "subagents": {},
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
                _add(data["programs"].setdefault(program_name(command), _zero()), usage, 1 / len(calls))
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
