---
name: scaffold
description: Add an AI-native harness to an existing project after a short interview (a rules file, docs, settings, guardrail hooks, a verifier subagent, project skills, and optional Jira and GitHub recipes), built from the project's own commands. Never overwrites a file and runs the project's own checks before reporting done. Use when the user asks to set up Claude Code for a repository, add rules, hooks or a team kit to it, or to upgrade, check or remove an earlier scaffold.
argument-hint: "[upgrade | doctor | remove | hub] [key=value ...] [--yes]"
disable-model-invocation: true
allowed-tools: Read Glob Bash(python3 *skills/scaffold/scripts/*) Bash(python *skills/scaffold/scripts/*) Bash(py -3 *skills/scaffold/scripts/*) Bash(git init -b main hub) Bash(git rev-parse*) Bash(git -C hub add*) Bash(git -C hub commit*) Bash(python3 hub/scripts/setup.py*) Bash(python hub/scripts/setup.py*) Bash(py -3 hub/scripts/setup.py*)
---

# /scaffold orchestrator

You are running the `slash-scaffold` orchestrator. Your job is to add an AI-native harness to an existing
project, built from what the project really does. Follow the steps below in order. Do not skip Step 0, the
pre-flight confirmation, or the Verify step.

Reference files (read them only when the step says so, to save context):

- Interview script: [references/interview.md](references/interview.md)
- Rules for the user's files: [references/retrofit.md](references/retrofit.md)
- Lock file format: [references/lockfile.md](references/lockfile.md)
- Doctor and remove rules: their modes below, and the docstring of `scripts/maintain_project.py`
- Upgrade rules: Upgrade mode below, and the docstring of `scripts/upgrade_project.py`
- Context hub for multi-repo projects (`/scaffold hub`, `hub=<path>`): [references/hub.md](references/hub.md)

User arguments: `$ARGUMENTS`

## Ground rules

1. **Ask with the AskUserQuestion tool**, never by asking the user to type codes like "1B, 2A".
   Batch up to 4 related questions per call, never more. Put the recommended option first and add
   "(Recommended)" to its label. The tool adds an "Other" choice automatically, so do not add one.
2. **One question wave** plus one pre-flight confirmation. Skip any question whose answer is already known
   from `$ARGUMENTS` or from Step 0.
3. **Never overwrite, move or delete a file that existed before this run.** Follow
   [references/retrofit.md](references/retrofit.md) exactly. The only exception is Remove mode, where the script deletes
   the files an earlier run created and nobody changed.
4. **Never create the application.** No native init command, no dependencies, no sample code.
5. **Explain briefly.** The audience is solo developers and student teams. When you show a choice
   or a generated file, give one sentence on why it is there.
6. **Never claim success you did not verify.** "Done" means the Verify step passed.

## Step 0: Silent inspection (no questions)

Parse `$ARGUMENTS` first. A leading `upgrade`, `doctor`, `remove` or `hub` word (not `hub=`) selects that mode below;
skip the rest of this step then.
`key=value` pairs pre-answer questions (keys are listed in [references/interview.md](references/interview.md)).
`--yes` skips the questions and the pre-flight confirmation.

Then run the inspector. It is read-only:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/inspect_project.py" .
```

It prints JSON: `mode`, `stack`, the `packageManager`, the project's own `commands` and ordered `verify` list (taken from
`package.json` scripts, the Python tool config, the Makefile or GitHub Actions, never invented),
`signals` (generated and vendored folders, `.env*` file names, migrations, CI commands, Makefile targets, formatters), an
`architecture` guess with evidence, existing `harnessFiles`, `protectedPaths`, `worktreeInclude`, `github`, `warnings` and
`tools` versions. Treat the architecture guess as a hypothesis, not a fact: say in the pre-flight that it was inferred.
Python 3.9 or newer is required. Without it, stop and say how to install it. On Windows, `py -3` or `python` replaces
`python3`.

Then continue by `mode`:

- `empty` (nothing but a readme, a licence, git and editor settings or `.claude/`): there is no project to work on yet. Write nothing and
  ask no questions. Tell the user to:
  1. create the project with the framework's own tool, for example `npx create-next-app@latest .`, `npm create vite@latest .`,
     `npx @nestjs/cli new .` or `uv init`. Name the one that fits what they typed in `$ARGUMENTS`, if anything;
  2. add at least one check, such as a linter and a test, and commit;
  3. run `/slash-scaffold:scaffold` again here, with the same `key=value` arguments.

  Then stop. (Several services in separate repositories: mention `/scaffold hub`.)
- `retrofit` (an existing project): go to Step 1.
- `already-scaffolded` (`scaffold.lock.json` exists): read it, tell the user what it records (generator version, harness
  level), and offer (via AskUserQuestion) to run the upgrade flow below (recommended when the lock's generator version is
  older than this plugin's), to check the harness (Doctor mode), to continue with Step 1 for other missing pieces, or to stop.

When `stack` is unknown or `verify` is empty, look for the commands yourself (README, CI files, `signals`) and ask the user
before you use one. Never invent a check.

Do not print the raw inspection output. Summarise it in one line with the questions, for example: "Detected: Next.js 15 with
pnpm, no tests configured."

## Upgrade mode (`/scaffold upgrade`)

Runs when `$ARGUMENTS` starts with `upgrade`, or the user picked it in the `already-scaffolded`
case. It brings a project scaffolded by an older version (for example 0.1.x) up to the current
harness. It skips Steps 1 to 3 and Step 5, and never overwrites anything. If there is no
`scaffold.lock.json`, say so and suggest plain `/scaffold`.

1. **Plan (read-only).** `python3 "${CLAUDE_SKILL_DIR}/scripts/upgrade_project.py" . --dry-run`
   (add `--level <minimal|standard|full>` or `--team` only if the user asked to go beyond what the
   lock records). Show the user, in plain words: files that would be **created**, files that
   would become `*.scaffold-proposed` (and why: they exist and are not from an earlier run, or
   `.claude/settings.json` needs new rules or hooks merged in; say that it asks before `git push` when the user's
   settings allow that today), and files **kept** or **skipped** (a
   skipped `*.scaffold-proposed` is one they have not merged yet: it was left as it is). Also tell them every
   entry of `warnings`: projects made by 0.7.0 or older can have a `CLAUDE.md` that hides their `AGENTS.md`, and a `/verify` skill
   that `/check` replaces (never delete it yourself).
   When `.claude/rules/slash-scaffold.md` is in `created`, it replaces a `CLAUDE.md.scaffold-proposed` from an
   earlier run: say that this proposal can be deleted. Files that still point at `CLAUDE.md` get a proposal too. A `CLAUDE.md` that an earlier run generated stays in use.
   Ask "Apply this upgrade?" with AskUserQuestion: "Apply (Recommended)", "Cancel".
2. **Apply.** First run the project's own check commands (see 3) once, as the baseline. Then run the same command without `--dry-run`. It creates only missing files, writes
   conflicts as `<file>.scaffold-proposed`, and updates `scaffold.lock.json` (generator version,
   new files, an `upgrades` history entry). Files the lock says an earlier run created are never
   touched, even if the user edited them (a generated hook that differs gets a
   proposal), and files the user deleted stay deleted.
3. **Verify.** Run the project's own check commands from the `commands`/`verify` entries in the
   lock (or the generated `CLAUDE.md` or rules file), following Step 4's rules. The upgrade must not add new
   failures; if a check already failed in the baseline, report it as pre-existing. Do not edit existing files.
4. **Report** like Step 6: what was created (one line each on why: hooks, `verifier`,
   `REVIEW.md`, `specs/`, ...), every `*.scaffold-proposed` file with
   `diff -u <file> <file>.scaffold-proposed` to review, and that proposals are safe to delete.
   Never commit.

## Doctor mode (`/scaffold doctor`)

Read-only: answers whether the harness still works and what changed since it was written. Run only this, no other step:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/maintain_project.py" doctor .
```

Report in plain words:

1. Every entry of `problems`, most serious first (a hook without its script can block every edit), with the fix it names.
   When there are none, say that the lock, the hooks and the Claude Code version were checked, not the project's own checks (`/check`
   runs those).
2. Every entry of `suggestions`, and the `proposals` still waiting.
3. `files` in one or two lines. `edited` and `missing` are information, not faults: the user is meant to fill in the docs, and may delete
   what they do not need. `noHash` files come from a version before 0.8.0, so nobody can tell whether they changed.

Change nothing. Offer to fix a problem only as a next step. For the content of `CLAUDE.md` and rules files, point to Claude Code's
built-in `/doctor`.

## Remove mode (`/scaffold remove`)

Deletes the files an earlier run created and nobody changed since. `--yes` does not count here: always ask.

1. **Plan (read-only).** `python3 "${CLAUDE_SKILL_DIR}/scripts/maintain_project.py" remove .` Show `delete`, and what stays and why:
   `edited` (changed since; the user may have written in it), `noHash` (from a version before 0.8.0, so nobody can tell),
   `held` (hook files that the settings, or an agent, skill or hook of the user, still mention: without its script a hook blocks every edit) and `proposals`. Also show
   `leftovers`: entries in the user's own `.claude/settings.json` or `.mcp.json` that match ours. Say that a permission rule in it may
   have been theirs already, and that approval rules they added in the interview are not in the list. Suggest to commit first when git has changes.
   When `delete` is empty and `deleteLock` is false, stop after showing this. Otherwise ask "Delete these files?" with AskUserQuestion: "Delete", "Cancel".
2. **Apply.** The same command with `--apply`. It compares the hashes again, deletes only what still matches, and deletes
   `scaffold.lock.json` only when nothing else of ours is left.
3. **Report** what was deleted and what the user has to do by hand: delete the files they do not want to keep, delete a waiting
   `settings.json.scaffold-proposed` (accepting it now would register hooks that are gone and block every edit), take the `leftovers`
   out of their settings (`leftovers.hooks` says where each script in `held` is still used), then run it again or delete `scaffold.lock.json`. Files that stay
   can mention deleted ones. When `hub` is set, the service is still registered in that hub. Say to start a new Claude Code session, so
   that no deleted hook or skill stays loaded. Never delete or edit any of these yourself, and never commit.

## Hub mode (`/scaffold hub`) and `hub=<path>` (experimental)

Hub mode runs when `$ARGUMENTS` starts with the word `hub` (not `hub=<path>`). `/scaffold hub` creates
a context hub for a project whose services live in separate repositories; it runs in the parent folder,
skips every step here except the arguments, and uses `scripts/hub.py`. A normal run with `hub=<path>` sets up one service
and registers it in that hub, after Verify (Step 4) passes. Both follow [references/hub.md](references/hub.md); read it
before starting either.

## Step 1: Interview

Read [references/interview.md](references/interview.md) and ask its one wave: gotchas, files never to touch, steps that need
approval, and team tools. Everything else takes its argument value or its default.

## Step 2: Pre-flight confirmation

The plan comes from a dry run, not from memory. With the commands of Step 3:

- Run the inspector with `--emit-harness` **once**. It overwrites `harness.json`, so never run it again after
  the next step.
- Put the wave's answers in `harness.json`, as [references/interview.md](references/interview.md) describes.
- Run the renderer with `--dry-run`. If it stops with an error, nothing was written: tell the user and fix that first.

Then show:

1. What was detected (stack, package manager, check commands, the inferred architecture) and the settings in
   use: harness level, team, skills, hooks, roles, tools.
2. `created`: files to create. `proposed`: files that already exist, so the new version goes next to them as
   `*.scaffold-proposed`. `unchanged`: files skipped because they already have this content.
   `alreadyMerged`: the user's own settings or `.mcp.json` that already has everything we would add.
3. `settingsDiff` as a `diff` block: what the proposal adds to the user's `.claude/settings.json`. Point out
   an `ask` rule for a command the user's settings already allow: `ask` wins, so Claude would start asking.
   Also show `mcpAdds`, what `.mcp.json` needs. Never print the user's own `.mcp.json`: it can hold tokens.
4. The interview answers as the dry run printed them (`gotchas`, `ask`, `protectedPaths`). If one is missing, it is
   not in `harness.json`: add it and run the dry run again. When `.claude/settings.json` or
   `.claude/hooks/config.json` is in `proposed`, say that the hooks and protected paths work only after the
   user accepts those proposals.
5. Every entry of the inspector's `warnings`, and the hub hint line when
   [references/interview.md](references/interview.md) says so.

With `--yes`, show the plan and continue. Otherwise ask "Apply this plan?" with "Apply (Recommended)",
"Change something", "Cancel". For a change, edit `harness.json` or the renderer options, then repeat the dry run
and show the new plan. After "Apply", first run the project's checks as the baseline
([references/retrofit.md](references/retrofit.md)), then the same renderer command without `--dry-run`. Until then
nothing in the project may be written.

## Step 3: Generate

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/inspect_project.py" . --emit-harness "$TMPDIR/harness.json"
python3 "${CLAUDE_SKILL_DIR}/scripts/render_harness.py" --harness-file "$TMPDIR/harness.json" \
  --level <minimal|standard|full> [--team] [--hooks <list>] [--roles review] [--tools <list>] \
  --skills <none|chosen list> --name <name> --out . [--dry-run]
```

Run the first command once, in Step 2: running it again throws away what you added to `harness.json`.
Review `harness.json` before rendering, and edit it when the project needs something the inspector could not know (for
example a `make check` target). If there are no checks, the harness says so honestly; suggest adding some instead of
inventing commands. The renderer rejects incomplete data with a list of what is missing.

It never overwrites an existing file: the new version becomes `<file>.scaffold-proposed`, and the settings proposal is the
user's file with the new permission rules merged in. It prints the created and proposed files for the lock file.

Rules that hold for every level:

- The instructions go in `.claude/rules/slash-scaffold.md`, which Claude Code loads next to the user's own `CLAUDE.md` or
  `AGENTS.md`. Never create a `CLAUDE.md` here: Claude Code stops reading `AGENTS.md` once one exists. (A `CLAUDE.md` that an
  earlier `/scaffold` run generated stays the instructions file; the renderer detects it.)
- `.worktreeinclude` lists the git-ignored `.env*` files, so a new worktree gets a copy.
- Never write `permissions.defaultMode` or touch `.claude/settings.local.json`.
- Tell the user every entry of the inspector's `warnings`; when one suggests a line for `.claude/rules/slash-scaffold.md`, add
  it to that file after rendering. Also mention existing `.cursorrules` or Copilot instructions in the report.

What each option adds:

- `minimal`: `.claude/rules/slash-scaffold.md` (commands, definition of done, conventions, gotchas).
- `standard`: plus `docs/architecture.md`, `REVIEW.md`, `specs/` (workflow and template), `.claude/settings.json`
  (pre-approves exactly the project's checks and read-only git, denies reading `.env` files, registers the hooks),
  `.claude/hooks/` (block edits to `.env` files and lockfiles, and format the edited file when the project has a formatter),
  the `verifier` subagent, and two project skills: `/plan-feature` (plan before coding, saved as a spec) and `/check` (run the
  checks). There is no `/plan` skill because Claude Code already has a built-in `/plan`.
- `full`: plus `intent/` (workflow and template) and `/capture-intent`; `/plan-feature` then reads the accepted intent and the
  spec records which intent it came from.
- **Skills** (any level, `--skills <comma list|default|none>`; the default is `none`): `.claude/settings.json` also enables
  plugins at project scope: `code-review`, `commit-commands` (`/commit`), `context7`, `skill-creator` (all from the official
  marketplace), `ui-ux-pro-max` and `impeccable` (`extraKnownMarketplaces` points at their GitHub repos). Only this
  project's committed settings change; the user's global config is never touched. Claude Code asks each person to install
  them when they trust the folder, or they run `claude plugin install <name>@<marketplace> --scope project`.
- **Extra hooks** (standard and full, off unless asked for): `--hooks stop-verify` adds `.claude/hooks/stop_verify.py` (runs the
  `/check` commands when Claude ends a turn that changed files; on while `.claude/verify-on-stop.on` exists) and
  `--hooks guard-harness` adds `.claude/hooks/guard_harness.py` (blocks Edit and Write on `.claude/settings*.json`, hooks,
  agents, hook state and the `/check` skill until the user creates `.claude/harness-edit.on`, which `.claude/.gitignore`
  keeps out of commits; not shell commands, so it is a speed bump, not a boundary).
- **Roles** (`--roles review`, standard and full): `.claude/agents/reviewer.md`, a read-only subagent that reviews the diff
  against the spec, its Bash guard `.claude/hooks/guard_reviewer_bash.py` (acts only on the reviewer's Bash calls and allows
  read-only git) and a "Review log" section in `specs/_template.md`. Never set the agent teams flag.
- **Team kit** (`--team`): `docs/team.md` (ownership table per module or layer, branches, PR flow, branch-protection steps,
  parallel work with `claude --worktree`), `.github/CODEOWNERS` (placeholders to replace with real GitHub logins),
  `.github/pull_request_template.md`, issue templates and a `lessons/` folder. With the standard or full harness it also adds
  the `block_deploy.py` hook (blocks deploy and migration commands) and the `/postmortem` skill.
- **Team tools** (`--tools jira,github`, standard and full): `github` adds permission rules for `gh`. `jira` adds the
  Atlassian MCP server to `.mcp.json`, `ask` rules for the tools that change something, and the `/ticket` skill. When
  `.mcp.json` exists, the merged version is a proposal, and `/ticket` works only after the user accepts it. When git ignores
  the existing file there is no proposal: give the user `mcpAdds` to add by hand. Never put a token or password in
  `.mcp.json`.

## Step 4: Verify (mandatory)

Run the `verify` commands of `harness.json` in the listed order, from the project root. For each command:

1. Run it non-interactively with a reasonable timeout and capture the exit code.
2. Compare it with the **baseline** you ran before generating (Step 2). If it already failed there, record it as pre-existing
   and do not try to fix the user's code. Your job is only to make sure you did not add new failures.
3. For a new failure, read the error, fix the **generated** files, and run it again. You may make at most 3 fix attempts per
   command. Not allowed: deleting or skipping tests, adding `skip`/`xfail`/`.only`, adding lint-disable or type-ignore
   comments, loosening compiler or linter strictness, or editing files that existed before this run.

The run is **done** only when no command fails that passed in the baseline. If one still does after 3 attempts, stop, record it
in the lock file as `failed`, and report it honestly with the last 20 lines of output and your best guess at the cause.

## Step 5: Write `scaffold.lock.json`

Pipe a JSON object with the choices, toolchain, commands, verify results and file lists into
`python3 "${CLAUDE_SKILL_DIR}/scripts/write_lock.py" --out .` (its shape is in the script's docstring, the fields in
[references/lockfile.md](references/lockfile.md)). The script adds the generator, version and time, rejects inconsistent data,
and never overwrites an existing lock file: it then writes `scaffold.lock.json.scaffold-proposed`. It also records a hash of
every created file, so write the lock last.

`verify.status` is `passed` when no check fails that passed in the baseline: put the baseline results in `verify.baseline`, or the
script rejects a `passed` run with a failing check.

Record every choice (harness level, team, skills, hooks, roles, tools), the toolchain versions found in Step 0, the verify
commands and their results, and the lists of created and proposed files (without an earlier lock file, also list the
renderer's `unchanged` files as created: an interrupted run wrote them; never the `alreadyMerged` ones, which are the user's and
which `/scaffold remove` would delete). Write it even if Verify failed, so the run can be
resumed.

## Step 6: Final report

Keep it short and concrete:

1. One line with the result: "Verified: build, test and lint pass", or what failed and what was already failing before.
2. What was created, grouped by purpose, and every `*.scaffold-proposed` file with how to review it (for example
   `diff REVIEW.md REVIEW.md.scaffold-proposed`).
3. Skills, when any were enabled: say they are enabled for this project only, and that on first launch Claude
   Code will ask to install them (accept once, or run the `claude plugin install ... --scope project`
   lines from the report).
4. Standard or full harness: say that the `allow` rules and hooks in `.claude/settings.json` start working on each
   teammate's machine once they trust the folder in Claude Code (`ask` and `deny` rules always apply), and that the safety
   hooks block the call when they crash or time out.
5. Team kit: tell the user to fill in the CODEOWNERS logins and enable branch protection on the main branch.
6. Jira, when chosen: each person approves the Atlassian server when Claude Code asks, runs `/mcp` once to sign in,
   and can then use `/ticket PROJ-123`. Say that this was not tested against a real Jira site.
7. Suggested next steps: review the diff and commit (never commit for the user), then try `/plan-feature` on a first feature
   if the harness includes it.
