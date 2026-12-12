# `agents=` Option Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `/scaffold` can add Codex and Antigravity support, with `AGENTS.md` as the shared source (v0.6.0).

**Architecture:** `render_harness.py` gets `--agents`. The existing `CLAUDE.md` template is rendered with a
`claude` tag (today's output) or an `agents` tag (written as `AGENTS.md`, plus a thin `CLAUDE.md`). Harness
skills are copied to `.agents/skills/` with portable frontmatter. Lock and upgrade carry the choice.

**Tech Stack:** Python 3.9+ standard library, `unittest`, the harness templates' `<!-- if:tag -->` and `{{NAME}}` syntax.

**Spec:** `docs/superpowers/specs/2026-12-12-agents-option-design.md`

## Global Constraints

- With the default (`claude` only), generated files are byte-identical to 0.5.1.
- Claude Code is always included. Allowed extra agents: `codex`, `antigravity`.
- `AGENTS.md` never claims a protection that exists only as a Claude hook.
- One source per text: no hand-maintained duplicates between `CLAUDE.md` and `AGENTS.md`.
- `AGENTS.md` and each `.agents/skills/*/SKILL.md` stay under 24,000 bytes.
- Tests are offline; Python 3.9+ standard library; no symlinks.
- Retrofit and upgrade never overwrite user files.
- Conventional Commits, no AI attribution trailers. Commit per task on `feat/agents-option`; do not push.
- Every new test goes in the existing test files; run all with `python -m unittest discover -s tests`.

## Review Focus

- `agents` written loosely (`Codex, antigravity`, `claude`, `codex,,codex`, empty) is normalised, not rejected (Task 1).
- A retrofit project with its own `AGENTS.md` keeps it; ours arrives as a proposal (Task 4).
- A lock storing `agents` as a JSON list upgrades the same as a comma string (Task 4).
- Minimal level with another agent: no `.agents/`, and `AGENTS.md` names no skill that was not generated (Task 2).
- Team kit with another agent: `AGENTS.md` itself forbids running deploys and migrations, since `block_deploy.py` only stops Claude (Task 2).

## File map

| File | Responsibility |
|---|---|
| `skills/scaffold/scripts/render_harness.py` | `--agents`, tags, `AGENTS.md`/wrapper routing, skill copies |
| `skills/scaffold/harness/minimal/CLAUDE.md` | Shared context template, `claude`/`agents` wording |
| `skills/scaffold/harness/partials/claude-workflow.md` (new) | Claude workflow and guardrails sections |
| `skills/scaffold/harness/partials/claude-wrapper.md` (new) | Thin `CLAUDE.md`: `@AGENTS.md` plus the workflow partial |
| `skills/scaffold/harness/partials/agents-doc.md` (new) | `docs/agents.md` |
| `scripts/upgrade_project.py`, `scripts/write_lock.py`, `references/lockfile.md` (under `skills/scaffold/`) | Remember the choice |

---

### Task 1: `--agents` flag and shared-text mechanism, default output unchanged

**Files:**
- Modify: `skills/scaffold/scripts/render_harness.py`
- Modify: `skills/scaffold/harness/minimal/CLAUDE.md` and every template under `harness/` that names `CLAUDE.md` as the rules file
- Create: `skills/scaffold/harness/partials/claude-workflow.md`
- Test: `tests/test_harness.py`

**Interfaces:**
- Produces: `parse_agents(value: str) -> list[str]` returning the extra agents in the order `["codex", "antigravity"]`;
  CLI `--agents <comma list>` (default `claude`); placeholders `{{CONTEXT_FILE}}` and `{{CLAUDE_WORKFLOW}}`;
  tags `claude` or `agents`, plus one tag per extra agent; test helper `render(..., agents: Optional[str] = None)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_agents_value_is_normalised(self) -> None:
    mod = load_renderer()  # importlib, as test_pins loads check_pins
    self.assertEqual(mod.parse_agents("claude"), [])
    self.assertEqual(mod.parse_agents(""), [])
    self.assertEqual(mod.parse_agents(" Antigravity, codex,,codex, claude "), ["codex", "antigravity"])
    with self.assertRaises(SystemExit) as ctx:
        mod.parse_agents("cursor")
    self.assertIn("codex", str(ctx.exception))

def test_claude_only_render_has_no_other_agent_files(self) -> None:
    render(self.out, level="full", team=True, agents="claude")
    for rel in ("AGENTS.md", ".agents", "docs/agents.md"):
        self.assertFalse((self.out / rel).exists(), rel)
    self.assertIn("## Workflow with Claude Code", (self.out / "CLAUDE.md").read_text(encoding="utf-8"))
```

- [ ] **Step 2: Run them; expect failure** (`parse_agents` missing, `--agents` unrecognised)

- [ ] **Step 3: Implement**
  - `parse_agents` beside `parse_skills`, same error style.
  - Move everything from `## Workflow with Claude Code` through the Guardrails paragraph into the partial
    (keep its inner `if:full` block); leave `{{CLAUDE_WORKFLOW}}` inside `if:standard` / `if:claude`.
    The partial is rendered with the same values and tags before substitution.
  - Replace literal `CLAUDE.md` with `{{CONTEXT_FILE}}` in harness templates where it means "the rules file".
    The wording inside `claude-workflow.md` and the hooks, scripts and `metrics` skill stays.

- [ ] **Step 4: Run all tests; expect PASS**

- [ ] **Step 5: Prove byte-identity against `main`**

Add a throwaway script in the scratchpad that renders every blueprint x architecture x level, with and without
`--team`, using `--today 2026-01-01`, once from a `git worktree` of `main` and once from the branch, then
`diff -r`. Expected: no differences. Remove the worktree afterwards. Put the result in the PR description.

- [ ] **Step 6: Commit** `refactor: prepare harness templates for other agents`

---

### Task 2: `AGENTS.md`, thin `CLAUDE.md`, `docs/agents.md`

**Files:**
- Modify: `render_harness.py`, `harness/minimal/CLAUDE.md`
- Create: `harness/partials/claude-wrapper.md`, `harness/partials/agents-doc.md`
- Test: `tests/test_harness.py`

**Interfaces:**
- Consumes: `parse_agents`, tags, `{{CONTEXT_FILE}}`, `{{CLAUDE_WORKFLOW}}` from Task 1.
- Produces: with extra agents, the rendered context template is written to `AGENTS.md`, the wrapper to
  `CLAUDE.md`, and `docs/agents.md` is written; all three go through `write()` so existing files become proposals.

- [ ] **Step 1: Write the failing tests**

```python
def test_other_agent_moves_shared_text_to_agents_md(self) -> None:
    render(self.out, level="full", team=True, agents="codex")
    shared = (self.out / "AGENTS.md").read_text(encoding="utf-8")
    claude = (self.out / "CLAUDE.md").read_text(encoding="utf-8")
    self.assertTrue(claude.startswith("@AGENTS.md\n"))
    self.assertIn("## Workflow with Claude Code", claude)
    self.assertNotIn("## Definition of done", claude)
    self.assertIn("## Definition of done", shared)
    self.assertIn("## Things agents get wrong", shared)
    self.assertIn("lockfiles", shared)
    for text in (".claude/hooks", "/plan-feature", "/verify", "Workflow with Claude Code"):
        self.assertNotIn(text, shared)
    self.assertRegex(shared, r"(?i)do not run deploy.*migration")  # team kit
    self.assertLess(len(shared.encode("utf-8")), 24_000)

def test_agents_doc_lists_only_chosen_agents(self) -> None:
    render(self.out, agents="antigravity")
    doc = (self.out / "docs/agents.md").read_text(encoding="utf-8")
    self.assertIn("Antigravity", doc)
    self.assertNotIn("Codex", doc)

def test_minimal_level_with_other_agent_names_no_missing_skill(self) -> None:
    render(self.out, level="minimal", agents="codex", default_skills=False)
    shared = (self.out / "AGENTS.md").read_text(encoding="utf-8")
    self.assertNotIn("skill", shared)
    self.assertFalse((self.out / ".agents").exists())
    self.assertEqual((self.out / "CLAUDE.md").read_text(encoding="utf-8"), "@AGENTS.md\n")
```

Also extend `test_no_template_markers_and_short_claude_md` (or add a loop beside it) over every blueprint,
level and agent combination: no `{{` or `<!-- if` left, and two renders with the same `--today` are equal.

- [ ] **Step 2: Run; expect FAIL** (no `AGENTS.md`)

- [ ] **Step 3: Implement**
  - `agents` tag content in the context template, inside `if:standard` where it names skills: "Run them with the
    `verify` skill"; a `## Workflow` section (plan with `plan-feature`, implement, check with `verify` and `verifier`);
    `## Protected files` (do not edit `.env` files or lockfiles by hand; format edited files); under `if:team`,
    "Do not run deploy, publish or database migration commands; give the person the command."
  - `agents-doc.md`: per agent (tags `codex`, `antigravity`) where it reads rules and skills and how to check
    they loaded; then what stays Claude-only (hooks, `verifier` subagent, `skills=` plugins).
  - Verify every vendor path and check command against current vendor docs before writing it. Leave out what
    cannot be verified and say so in the PR.

- [ ] **Step 4: Run all tests; expect PASS**, then repeat Task 1 Step 5 (default still identical)

- [ ] **Step 5: Commit** `feat: render AGENTS.md for other coding agents`

---

### Task 3: Skill copies in `.agents/skills/`

**Files:**
- Modify: `render_harness.py`
- Test: `tests/test_harness.py`

**Interfaces:**
- Produces: `agent_skill(text: str) -> str`: keeps only the `name` and `description` frontmatter lines and
  replaces `$ARGUMENTS` with `the user's request`.

- [ ] **Step 1: Write the failing test**

```python
def test_skills_are_copied_with_portable_frontmatter(self) -> None:
    render(self.out, level="full", team=True, agents="codex,antigravity")
    skills = {p.parent.name: p.read_text(encoding="utf-8") for p in self.out.glob(".agents/skills/*/SKILL.md")}
    self.assertEqual(set(skills), {"plan-feature", "verify", "metrics", "capture-intent", "postmortem", "verifier"})
    for name, text in skills.items():
        head = text.split("---\n")[1].strip().splitlines()
        self.assertEqual([line.split(":")[0] for line in head], ["name", "description"], name)
        self.assertNotIn("$ARGUMENTS", text, name)
        self.assertLess(len(text.encode("utf-8")), 24_000, name)
    self.assertIn("do not edit", skills["verifier"].lower())
    self.assertIn("new session", skills["verifier"].lower())
```

- [ ] **Step 2: Run; expect FAIL** (empty set)

- [ ] **Step 3: Implement** — in the harness loop, when extra agents are chosen, also write
  `.agents/skills/<name>/SKILL.md` for each `.claude/skills/<name>/SKILL.md`, and `verifier` from
  `.claude/agents/verifier.md` with one added paragraph: if you cannot verify with a clean context, ask the
  person to run this skill in a new session.

- [ ] **Step 4: Run all tests; expect PASS**

- [ ] **Step 5: Commit** `feat: copy harness skills to .agents/skills`

---

### Task 4: Lock, upgrade, retrofit

**Files:**
- Modify: `skills/scaffold/scripts/write_lock.py`, `upgrade_project.py`, `skills/scaffold/references/lockfile.md`
- Test: `tests/test_upgrade.py`, `tests/test_retrofit.py`

**Interfaces:**
- Consumes: CLI `--agents`.
- Produces: `choices.agents` in `scaffold.lock.json` (string or list; missing or null means `claude`).

- [ ] **Step 1: Write the failing tests**

```python
# test_upgrade.py
def test_upgrade_keeps_the_recorded_agents(self) -> None:
    for recorded in ("codex", ["codex"]):
        with self.subTest(recorded=recorded):
            self.edit_lock(agents=recorded)
            result = upgrade(self.project, "--dry-run")
            self.assertIn("AGENTS.md", result["created"])
            self.assertIn(".agents/skills/verify/SKILL.md", result["created"])

def test_upgrade_of_an_older_lock_adds_no_agent_files(self) -> None:
    self.assertNotIn("AGENTS.md", upgrade(self.project, "--dry-run")["created"])

# test_retrofit.py, next to test_rerun_only_overwrites_own_proposals
def test_existing_agents_md_is_kept(self) -> None:
    self.retrofit({"package.json": json.dumps(NEXT_PKG), "AGENTS.md": "# ours\n"})
    run("render_harness.py", "--harness-file", str(self.harness), "--arch", "existing", "--db", "existing",
        "--level", "minimal", "--no-slice", "--name", "shop", "--agents", "codex", "--out", str(self.dir))
    self.assertEqual((self.dir / "AGENTS.md").read_text(), "# ours\n")
    self.assertTrue((self.dir / "AGENTS.md.scaffold-proposed").exists())
```

Also assert in the existing lock tests that `write_lock` keeps `choices["agents"]`.

- [ ] **Step 2: Run; expect the upgrade test to FAIL** (the retrofit one may already pass through `write()`)

- [ ] **Step 3: Implement** — add `"agents"` to `CHOICE_KEYS`, the docstring and `lockfile.md`; in
  `plan_render`, pass `--agents` the same way `skills` is passed, defaulting to `claude`.

- [ ] **Step 4: Run all tests; expect PASS**

- [ ] **Step 5: Commit** `feat: record chosen agents and keep them on upgrade`

---

### Task 5: Skill instructions, docs, version 0.6.0

**Files:**
- Modify: `skills/scaffold/SKILL.md`, `references/interview.md`, `README.md`, `docs/vi/huong-dan.md`,
  `docs/roadmap.md`, `docs/handoff.md`, `CHANGELOG.md`, `.claude-plugin/plugin.json`, `.claude/CLAUDE.md`

**Interfaces:**
- Consumes: everything above.

- [ ] **Step 1: Interview** — add `agents` to the argument table (`claude` default; `codex`, `antigravity`) and a
  fourth Wave 3 question, header `Other agents`, multiSelect "Codex" / "Antigravity"; none means Claude only;
  `--yes` uses `claude`.

- [ ] **Step 2: SKILL.md** — show the choice in pre-flight; pass `--agents` to the renderer; with another agent,
  post-render edits and Context7 rules go into `AGENTS.md`, and the final report points to `docs/agents.md`.
  Record `agents` in the lock choices.

- [ ] **Step 3: Docs and version** — README table of paths per agent with vendor source links; Vietnamese guide;
  roadmap and handoff; CHANGELOG `## 0.6.0 - <date>`; `0.6.0` in `plugin.json`, README status, `.claude/CLAUDE.md`.

- [ ] **Step 4: Verify**

Run: `python -m unittest discover -s tests` and `claude plugin validate . --strict`. Expected: PASS.
Then `scripts/verify-blueprint.sh` cannot check harness choices, so render one multi-agent project by hand and
read `AGENTS.md` and `docs/agents.md` through once.

- [ ] **Step 5: Commit** `feat: offer Codex and Antigravity in the interview; release 0.6.0`
