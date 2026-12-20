#!/usr/bin/env python3
"""Read-only delivery metrics from git history: how the project is actually moving.

Usage: python3 .claude/scripts/git_metrics.py [--days 30] [--json]

When .claude/logs/hooks.jsonl exists (written by the log_event hook on this machine), it also reports
successful tool calls, sessions, blocks per hook and red Stop-verify runs.

Reports, for the window: commits, active days, commits per author, median commit size (lines
changed), share of commits that touch tests, share of commits with a Claude co-author trailer,
share of conventional-commit subjects, and revert/fix counts. Standard library only, Python 3.9+.
It never changes the repository and exits 0 with a short note when there is nothing to measure.
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

SEP = "\x1e"  # marks the start of a commit in the log output
FIELD = "\x1f"
TEST_RE = re.compile(
    r"(^|/)(tests?|__tests__)/|(^|/)test_[^/]*\.py$|_test\.py$|\.(test|spec)\.[jt]sx?$", re.I
)
CONVENTIONAL_RE = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([^)]*\))?!?: ", re.I
)
CLAUDE_RE = re.compile(r"^co-authored-by:.*(claude|anthropic)", re.I | re.M)


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git failed")
    return result.stdout


def read_commits(days: int) -> list[dict]:
    fmt = f"{SEP}%H{FIELD}%an{FIELD}%ad{FIELD}%s{FIELD}%b{FIELD}"
    out = git(
        "-c",
        "core.quotepath=off",
        "log",
        f"--since={days} days ago",
        "--no-merges",
        "--date=short",
        "--numstat",
        f"--format={fmt}",
    )
    commits = []
    for chunk in out.split(SEP)[1:]:
        sha, author, date, subject, body, stats = chunk.split(FIELD, 5)
        files, lines = [], 0
        for row in stats.strip().splitlines():
            added, removed, path = [*row.split("\t", 2), "", ""][:3]
            files.append(path)
            lines += (int(added) if added.isdigit() else 0) + (int(removed) if removed.isdigit() else 0)
        commits.append(
            {
                "sha": sha,
                "author": author,
                "date": date,
                "subject": subject,
                "body": body,
                "files": files,
                "lines": lines,
            }
        )
    return commits


def percent(part: int, whole: int) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def summarize(commits: list[dict], days: int) -> dict:
    n = len(commits)
    sizes = [c["lines"] for c in commits]
    touches_tests = sum(any(TEST_RE.search(f) for f in c["files"]) for c in commits)
    code_and_tests = sum(
        any(TEST_RE.search(f) for f in c["files"]) and any(not TEST_RE.search(f) for f in c["files"])
        for c in commits
    )
    days_active = len({c["date"] for c in commits})
    return {
        "window_days": days,
        "commits": n,
        "active_days": days_active,
        "commits_per_active_day": round(n / days_active, 1) if days_active else 0.0,
        "authors": dict(Counter(c["author"] for c in commits).most_common()),
        "median_commit_lines": int(statistics.median(sizes)) if sizes else 0,
        "largest_commit_lines": max(sizes, default=0),
        "commits_touching_tests_pct": percent(touches_tests, n),
        "commits_with_code_and_tests_pct": percent(code_and_tests, n),
        "claude_coauthored_pct": percent(sum(bool(CLAUDE_RE.search(c["body"])) for c in commits), n),
        "conventional_subjects_pct": percent(
            sum(bool(CONVENTIONAL_RE.match(c["subject"])) for c in commits), n
        ),
        "reverts": sum(c["subject"].lower().startswith("revert") for c in commits),
        "fix_commits": sum(bool(re.match(r"^fix(\(|:|!)", c["subject"], re.I)) for c in commits),
    }


def render(m: dict) -> str:
    authors = ", ".join(f"{name} ({count})" for name, count in m["authors"].items())
    return "\n".join(
        [
            f"Git metrics, last {m['window_days']} days (merge commits excluded)",
            f"- Commits: {m['commits']} on {m['active_days']} active days "
            f"({m['commits_per_active_day']} per active day)",
            f"- Authors: {authors}",
            f"- Commit size: median {m['median_commit_lines']} lines changed, "
            f"largest {m['largest_commit_lines']}",
            f"- Commits touching tests: {m['commits_touching_tests_pct']}% "
            f"(code and tests together: {m['commits_with_code_and_tests_pct']}%)",
            f"- Co-authored by Claude: {m['claude_coauthored_pct']}%",
            f"- Conventional commit subjects: {m['conventional_subjects_pct']}%",
            f"- Fix commits: {m['fix_commits']}, reverts: {m['reverts']}",
        ]
    )


def read_hook_log(days: int, path: Path = Path(".claude/logs/hooks.jsonl")) -> dict:
    """Summary of the hook log for the window; {} when there is nothing."""
    since = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(max(0, time.time() - days * 86400)))
    lines = []
    for log in (path.with_name(path.name + ".1"), path):  # the rotated log first: oldest records
        try:
            lines += log.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
    records = []
    for line in lines:
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            continue  # a half-written or damaged line
        if (
            isinstance(record, dict)
            and isinstance(record.get("event"), str)
            and str(record.get("time", "")) >= since
        ):
            records.append(record)
    if not records:
        return {}
    events = Counter(r.get("event") for r in records)
    blocks = Counter(str(r.get("hook")) for r in records if r.get("event") == "Block")
    streak = longest = 0
    results = [r.get("result") for r in records if r.get("event") == "Verify"]
    for result in results:
        streak = streak + 1 if result == "fail" else 0
        longest = max(longest, streak)
    return {
        "tool_calls": events["PostToolUse"],
        "sessions_ended": events["SessionEnd"],
        "turns_failed": events["StopFailure"],
        "blocks": dict(blocks.most_common()),
        "verify_runs": len(results),
        "verify_red": results.count("fail"),
        "verify_longest_red_streak": longest,
        "verify_current_red_streak": streak,
    }


def render_hooks(h: dict, days: int) -> str:
    blocks = ", ".join(f"{name} {count}" for name, count in h["blocks"].items()) or "none"
    lines = [
        f"Hook log on this machine, last {days} days",
        f"- Successful tool calls: {h['tool_calls']}, sessions ended: {h['sessions_ended']}, "
        f"turns ended by an error: {h['turns_failed']}",
        f"- Blocks per hook: {blocks}",
    ]
    if h["verify_runs"]:
        lines.append(
            f"- Stop-verify: {h['verify_red']} red of {h['verify_runs']} runs, longest red streak "
            f"{h['verify_longest_red_streak']}, current {h['verify_current_red_streak']}"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--days", type=int, default=30, help="window in days (default 30)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = parser.parse_args()
    notices = sys.stderr if args.json else sys.stdout  # --json keeps stdout parseable
    hooks = read_hook_log(args.days)
    try:
        commits = read_commits(args.days)
    except (RuntimeError, OSError) as exc:
        print(f"No git metrics: {exc}", file=notices)
        commits = None
    if not commits:
        if commits is not None:
            print(f"No commits in the last {args.days} days, nothing to measure.", file=notices)
        if args.json:
            print(json.dumps({"hooks": hooks} if hooks else {}, indent=2))
        elif hooks:
            print(render_hooks(hooks, args.days))
        return 0
    metrics = summarize(commits, args.days)
    if args.json:
        print(json.dumps({**metrics, "hooks": hooks} if hooks else metrics, indent=2))
    else:
        print(render(metrics))
        if hooks:
            print("\n" + render_hooks(hooks, args.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
