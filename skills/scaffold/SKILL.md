---
name: scaffold
description: Interview the user, then scaffold a new project (or retrofit an existing one) with the framework's native CLI, an architecture overlay, a tested golden vertical slice, and an AI-native SDLC harness (CLAUDE.md, docs, settings, commands). Verifies build, test and lint before reporting done. Use when the user asks to start, bootstrap or scaffold a project, or to add structure and an AI harness to an existing repo.
argument-hint: "[project idea or name | upgrade | hub] [key=value ...] [--yes]"
disable-model-invocation: true
allowed-tools: Read Glob Bash(python3 *skills/scaffold/scripts/*) Bash(git init*) Bash(git add*) Bash(git commit*) Bash(git rev-parse*) Bash(git -C hub *) Bash(python3 hub/scripts/setup.py*)
---

# /scaffold orchestrator

You are running the `slash-scaffold` orchestrator. Your job is to turn a short interview into a
working, verified project. Follow the steps below in order. Do not skip Step 0, the pre-flight
confirmation, or the Verify step.

Reference files (read them only when the step says so, to save context):

- Interview script: [references/interview.md](references/interview.md)
- Retrofit rules: [references/retrofit.md](references/retrofit.md)
- Lock file format: [references/lockfile.md](references/lockfile.md)
- Upgrade rules: Upgrade mode below, and the docstring of `scripts/upgrade_project.py`
- Fallback for stacks without a blueprint: [references/fallback.md](references/fallback.md)
- Context hub for multi-repo projects (`/scaffold hub`, `hub=<path>`): [references/hub.md](references/hub.md)
- Blueprints: `${CLAUDE_SKILL_DIR}/blueprints/<stack-id>.md` (load exactly one; two in the monorepo layout)

User arguments: `$ARGUMENTS`

## Ground rules

1. **Ask with the AskUserQuestion tool**, never by asking the user to type codes like "1B, 2A".
   Batch up to 4 related questions per call, never more. Put the recommended option first and add
   "(Recommended)" to its label. The tool adds an "Other" choice automatically, so do not add one.
2. **At most 3 question waves** plus one pre-flight confirmation. A wave may add a short follow-up
   call that [references/interview.md](references/interview.md) names (Layout, Roles). Skip any
   question whose answer is already known from `$ARGUMENTS`, from Step 0, or from an earlier answer.
3. **Never overwrite, move or delete a file that existed before this run.** In retrofit mode follow
   [references/retrofit.md](references/retrofit.md) exactly.
4. **Defaults must run instantly** on a student laptop: SQLite over Postgres, no paid services,
   no cloud accounts, no secrets required to boot.
5. **Prefer the native CLI** (`create-next-app`, `uv init`, ...) for the base project, always with
   non-interactive flags. Then add the architecture and harness on top.
6. **Explain briefly.** The audience is solo developers and student teams. When you show a choice
   or a generated file, give one sentence on why it is there.
7. **Never claim success you did not verify.** "Done" means the Verify step passed.

## Step 0: Silent inspection (no questions)

Gather facts quietly before asking anything. Use read-only commands and the Read/Glob tools.

If `python3` is available, run the inspector first. It is read-only and does steps 1 to 4 below
deterministically; then only fill in what it could not determine:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/inspect_project.py" .
```

It prints JSON: `mode`, `stack` (with the matching `blueprint` id when there is one), the
`packageManager`, the project's own `commands` and ordered `verify` list (taken from
`package.json` scripts, the Python tool config, the Makefile or GitHub Actions, never invented),
`signals` (generated and vendored folders, `.env*` file names, migrations, CI commands, Makefile targets, formatters), an
`architecture` guess with evidence, existing `harnessFiles`, `protectedPaths`, `worktreeInclude`, `github`, `warnings` and `tools` versions. Treat the architecture
guess as a hypothesis, not a fact: say in the pre-flight that it was inferred.

1. **Directory state.** List the working directory (including hidden files). Classify:
   - `greenfield`: empty, or only contains `.git/`, `README*`, `LICENSE*`, `.gitignore`, `.DS_Store`.
   - `retrofit`: contains source code, an `AGENTS.md` or a manifest (`package.json`, `pyproject.toml`,
     `requirements.txt`, `pom.xml`, `build.gradle*`, `go.mod`, `Cargo.toml`, `composer.json`, ...).
   - `already-scaffolded`: `scaffold.lock.json` exists. Read it, tell the user what it records
     (generator version, harness level), and offer (via AskUserQuestion) to run the upgrade flow
     below (recommended when the lock's generator version is older than this plugin's), to run in
     retrofit mode for other missing pieces, or to stop.
2. **Detect the stack** in retrofit mode from manifests and lock files (for example `next` in
   `package.json` dependencies, `fastapi` in `pyproject.toml`). Note the package manager from lock
   files (`pnpm-lock.yaml`, `package-lock.json`, `yarn.lock`, `uv.lock`, `poetry.lock`).
3. **Detect the existing commands** in retrofit mode (`scripts` in `package.json`, `Makefile`,
   `pyproject.toml` tool sections) so Verify can reuse them.
4. **Toolchain.** Check which tools exist and their versions, ignoring failures:
   `git --version`, `node --version`, `npm --version`, `pnpm --version`, `python3 --version`,
   `uv --version`, `docker --version`, `docker compose version`, `gh --version`.
5. **List blueprints**: read the YAML frontmatter of each file in `${CLAUDE_SKILL_DIR}/blueprints/`
   whose name does not start with `_` (skip `README.md`). Keep `id`, `name`, `status`, `architectures`, `requires`.
6. **Parse `$ARGUMENTS`.** Free text is the project idea or name, except a leading `upgrade` or `hub`
   word (not `hub=`), which selects Upgrade mode or Hub mode below. `key=value` pairs pre-answer
   questions (keys are listed in [references/interview.md](references/interview.md)). `--yes`
   skips the pre-flight confirmation, and is only honoured when every required choice is known (in
   retrofit mode nothing is required).

Do not print the raw inspection output. Summarise it in one or two lines at the start of Wave 1,
for example: "Empty folder, Node 22 and Python 3.12 found, Docker not found."

If a tool the user would need is missing, do not offer options that depend on it as
"(Recommended)". Mention how to install it instead of failing later.

## Upgrade mode (`/scaffold upgrade`)

Runs when `$ARGUMENTS` starts with `upgrade`, or the user picked it in the `already-scaffolded`
case. It brings a project scaffolded by an older version (for example 0.1.x) up to the current
harness. It skips the interview and Steps 1 to 5, and never overwrites anything. If there is no
`scaffold.lock.json`, say so and suggest plain `/scaffold` (retrofit).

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
2. **Apply.** Run the same command without `--dry-run`. It creates only missing files, writes
   conflicts as `<file>.scaffold-proposed`, and updates `scaffold.lock.json` (generator version,
   new files, an `upgrades` history entry). Files the lock says an earlier run created are never
   touched, even if the user edited them (a generated hook that differs gets a
   proposal), and files the user deleted stay deleted.
3. **Verify.** Run the project's own check commands from the `commands`/`verify` entries in the
   lock (or the generated `CLAUDE.md` or rules file), following Step 6's rules. The upgrade must not add new
   failures; if a check was already failing, report it as pre-existing. Do not edit existing files.
4. **Report** like Step 8: what was created (one line each on why: hooks, `verifier`,
   `REVIEW.md`, `specs/`, ...), every `*.scaffold-proposed` file with
   `diff -u <file> <file>.scaffold-proposed` to review, and that proposals are safe to delete.
   Never commit.

## Hub mode (`/scaffold hub`) and `hub=<path>` (experimental)

Hub mode runs when `$ARGUMENTS` starts with the word `hub` (not `hub=<path>`). `/scaffold hub` creates
a context hub for a project whose services live in separate repositories; it runs in the parent folder,
skips the interview and Steps 1 to 7, and uses `scripts/hub.py`. A normal run with `hub=<path>` scaffolds one service and registers it in that hub. Both follow
[references/hub.md](references/hub.md); read it before starting either.

## Steps 1 to 3: Interview waves

Read [references/interview.md](references/interview.md) and run its waves:

- **Retrofit: one wave only** (gotchas, files never to touch, steps that need approval), then Step 4. The
  three waves below are for greenfield.
- **Wave 1, Foundation:** stack, architecture, project name, solo or team.
- **Wave 2, Data and quality:** database, package manager, quality and CI level, boilerplate depth,
  and, for `fastapi` or `nestjs-api`, how many separately running parts there are and the layout
  (one app, API and React web in one repository, or a context hub for separate repositories).
- **Wave 3, AI-native harness:** harness level, extras, which skills (plugins) to enable and extra hooks;
  then a follow-up call for agent roles (`roles=none|review`).

If the chosen stack has no blueprint in `blueprints/`, or the blueprint's `status` is
`experimental`, say so plainly in the next message and follow
[references/fallback.md](references/fallback.md).

## Step 4: Pre-flight confirmation

**Retrofit:** the plan comes from a dry run, not from memory. With the commands of Step 5, "Retrofit":

- Run the inspector with `--emit-harness` **once**. It overwrites `harness.json`, so never run it again after
  the next step.
- Put the wave's answers in `harness.json`, as [references/interview.md](references/interview.md) describes.
- Run the renderer with `--dry-run`. If it stops with an error, nothing was written: tell the user and fix that first.

Then show:

1. What was detected (stack, package manager, check commands, the inferred architecture) and the settings in
   use: harness level, team, skills, hooks, roles, tools.
2. `created`: files to create. `proposed`: files that already exist, so the new version goes next to them as
   `*.scaffold-proposed`. `unchanged`: files skipped because they already have this content.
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

**Greenfield:** before running any command that writes files, show:

1. A short table of every choice (stack, architecture, database, package manager, quality/CI,
   boilerplate depth, harness level, extras, skills, hooks, roles, mode) and the blueprint file that will be used.
2. The exact native CLI command(s) that will run.
3. The top-level files and folders that will be created.
4. Anything experimental, and anything the user must install first. Add the hub hint line when
   [references/interview.md](references/interview.md) says so.

Then ask with AskUserQuestion: "Proceed with this scaffold?" with options
"Proceed (Recommended)", "Change a choice", "Cancel". On "Change a choice", ask only about the
part the user wants to change, then show the pre-flight again. On "Cancel", stop without writing.

## Step 5: Generate

Load the single blueprint for the chosen stack, then work through it in this order. If the
blueprint has a reference folder (`${CLAUDE_SKILL_DIR}/blueprints/<id>/`), copy its files as the
blueprint describes and replace the placeholders; do not rewrite them from memory, because they
are the verified version. Use the task
list to show progress if it is available. In retrofit mode do only the "Retrofit" part of item 5; `--team` there
covers item 6.

1. **Native init** (greenfield only): blueprint section 2. Never run a native init in retrofit mode.
2. **Architecture overlay**: blueprint section 3 for the chosen architecture.
3. **Production overlay**: blueprint section 4, limited to what the user chose (Docker and
   Postgres only if chosen; `.env.example` always; never write a real `.env` with secrets).
4. **Golden vertical slice**: blueprint section 5 (`/health` plus the `tasks` CRUD module and its
   tests). With "Skeleton only", create just `/health` and its test.
5. **AI-native harness** (greenfield and blueprint-based; for retrofit and fallback see below): render it from the templates in `${CLAUDE_SKILL_DIR}/harness/` and the
   blueprint's `harness.json` (commands, verify steps, architecture, gotchas). If `python3` is
   available, run the renderer instead of writing the files yourself:

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/render_harness.py" \
     --blueprint-dir "${CLAUDE_SKILL_DIR}/blueprints/<id>" --arch <architecture> --db <database> \
     --level <minimal|standard|full> [--team] [--hooks <list>] [--roles review] --name <project-name> --out .
   ```

   It prints the created and proposed files for the lock file, and never overwrites an existing
   file (it writes `<file>.scaffold-proposed` instead). Without `python3`, render the templates by
   hand following the rules in the renderer's docstring: keep `<!-- if:<tag> -->` blocks whose tag
   is active (`standard` for standard and full, `full`, `team`, and `rules` in retrofit or else `claudemd`), fill every `{{PLACEHOLDER}}`
   from `harness.json`, and build `.claude/settings.json` from its `verify`, `allow`, `ask`, `deny` and
   `secretFiles`. What each level adds:
   - `minimal`: `CLAUDE.md` (commands, definition of done, architecture rules, conventions, gotchas). In
     retrofit mode `.claude/rules/slash-scaffold.md` instead (commands, definition of done, gotchas).
   - **Skills** (every level, unless `skills=none`; the user picks groups in Wave 3, default is all; in retrofit the default is `none`):
     `.claude/settings.json` also enables up to six plugins at project scope: `code-review`, `commit-commands` (`/commit`), `context7`,
     `skill-creator` (all from the official marketplace), `ui-ux-pro-max` and `impeccable`
     (`extraKnownMarketplaces` points at their GitHub repos). Only this project's committed
     settings change; the user's global config is never touched or overridden. Claude Code asks
     each person to install them when they trust the folder, or they run
     `claude plugin install <name>@<marketplace> --scope project`. Pass `--skills <comma list|default|none>` to the
     renderer with the user's selection. In the pre-flight table list them as "Skills".
   - `standard`: plus `docs/architecture.md`, `REVIEW.md`, `specs/` (workflow and template),
     `.claude/settings.json` (pre-approves exactly the verify and other safe commands, denies
     reading `.env` files, registers the hooks), `.claude/hooks/` (block edits to `.env` files and
     lockfiles, and format the edited file when the project has a formatter), the
     `verifier` subagent, and two project skills:
     `/plan-feature` (plan before coding, saved as a spec) and `/check` (run the checks). There is
     no `/plan` skill because Claude Code already has a built-in `/plan`.
   - `full`: plus `intent/` (workflow and template) and `/capture-intent`; `/plan-feature` then
     reads the accepted intent and the spec records which intent it came from.
   - **Extra hooks** (standard and full, off unless the user picked them in Wave 3 or passed
     `hooks=`): `--hooks stop-verify` adds `.claude/hooks/stop_verify.py` (runs the `/check` commands
     when Claude ends a turn that changed files; on while `.claude/verify-on-stop.on` exists) and
     `--hooks guard-harness` adds `.claude/hooks/guard_harness.py` (blocks Edit and Write on
     `.claude/settings*.json`, hooks, agents, hook state and the `/check` skill until the user
     creates `.claude/harness-edit.on`, which `.claude/.gitignore` keeps out of commits; not shell
     commands, so it is a speed bump, not a boundary). Record the list as `choices.hooks` in the
     lock file.
   - **Roles** (`roles=review`, standard or full only; pass `--roles review`, in retrofit and the
     monorepo layout too): plus `.claude/agents/reviewer.md`, a read-only subagent that reviews the
     diff against the spec, its Bash guard `.claude/hooks/guard_reviewer_bash.py` (registered in
     `.claude/settings.json`; it acts only on the reviewer's Bash calls and allows read-only git) and
     a "Review log" section in `specs/_template.md`. Record it as `choices.roles` in the lock file.
     `roles=none` (default) changes nothing. Never set the agent teams flag.
   **Retrofit** (existing project, even when its stack has a blueprint): never copy the blueprint's
   slice or reference files. Generate the harness from the project's own facts, then render it with
   `--no-slice`, so nothing refers to a `tasks` slice that does not exist:

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/inspect_project.py" . --emit-harness "$TMPDIR/harness.json"
   python3 "${CLAUDE_SKILL_DIR}/scripts/render_harness.py" --harness-file "$TMPDIR/harness.json" \
     --arch existing --db existing --level <level> [--team] [--hooks <list>] [--roles review] [--tools <list>] --no-slice \
     --skills <none|chosen list> --name <name> --out . [--dry-run]
   ```

   Run the first command once, in Step 4: running it again throws away what you added to `harness.json`.
   The emitted `harness.json` uses the project's real check commands. Review it before rendering,
   and edit it when the project needs something the inspector could not know (for example a
   `make check` target). If the inspector found no checks, the harness says so honestly; suggest adding
   some instead of inventing commands. For an existing `.claude/settings.json`, `REVIEW.md` and the like
   the new version becomes `*.scaffold-proposed`; the settings proposal is the user's file with the new
   permission rules merged in. The instructions go in `.claude/rules/slash-scaffold.md`, which Claude Code loads
   next to the user's own `CLAUDE.md` or `AGENTS.md`. `.worktreeinclude` lists the git-ignored `.env*` files, so a
   new worktree gets a copy. Never write `permissions.defaultMode` or touch `.claude/settings.local.json`.
   Never create a `CLAUDE.md` here: Claude Code stops reading
   `AGENTS.md` once one exists. (A `CLAUDE.md` that an earlier `/scaffold` run generated stays the instructions
   file; the renderer detects it.) Tell the user every entry of the inspector's `warnings`; when one suggests a line for
   `.claude/rules/slash-scaffold.md`, add it to that file after rendering. Also mention existing `.cursorrules` or Copilot instructions in the report.

   **Team tools** (`tools=jira,github`, standard or full; pass `--tools`): `github` adds permission rules for `gh`.
   `jira` adds the Atlassian MCP server to `.mcp.json`, `ask` rules for the tools that change something, and the
   `/ticket` skill. When `.mcp.json` exists, the merged version is a proposal, and `/ticket` works only after the user
   accepts it. When git ignores the existing file there is no proposal: give the user `mcpAdds` to add by hand. Never
   put a token or password in `.mcp.json`. Record the list as `choices.tools` in the lock file.

   **Fallback** (no blueprint): write a `harness.json` for the stack following the keys in
   `docs/blueprint-spec.md` section 6 (one architecture entry, with the same shape as a blueprint),
   after you have verified the commands, then render it the same way with `--harness-file`.
   The renderer rejects incomplete data with a list of what is missing; fix and re-run.

   **Context hub** (`hub=<path>`, greenfield or retrofit): after Verify (Step 6) passes, run the
   `hub.py register` step from [references/hub.md](references/hub.md).
6. **Team kit** (`--team`, when the user is a team or picked it as an extra): `docs/team.md`
   (ownership table per module or layer, branches, PR flow, branch-protection steps, parallel work
   with `claude --worktree`), `.github/CODEOWNERS` (placeholders to replace with real GitHub
   logins), `.github/pull_request_template.md` and issue templates. With the standard or full
   harness it also adds the `block_deploy.py` hook (blocks deploy and migration commands), the
   `/postmortem` skill and a `lessons/` folder. In the report, tell the user to fill in the
   CODEOWNERS logins and enable branch protection on `main`.
7. **CI** (quality = standard + GitHub Actions): the blueprint's `ci/` folder.

### Monorepo layout (`layout=monorepo`)

Only greenfield, with `fastapi` or `nestjs-api` as the stack; the web app is always `react-spa`, the
database is SQLite and Docker is not offered. Load both blueprint files. This replaces items 1 to 7:

1. For `apps/api` (the chosen blueprint) and `apps/web` (`react-spa`), run that blueprint's sections 2
   to 5 inside the folder, with the same architecture. Do not create a git repository there, and do not
   copy its `ci/` folder or write `.claude/` or `.github/` in it.
2. In `apps/web/.env.example` set `VITE_API_URL=<the API's devUrl>/api` (from its `harness.json`), and
   tell the user that copying it to `.env.local` connects the two apps. Never write a real `.env`.
3. Render one harness for the root (`--ci` only when quality includes GitHub Actions):

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/render_harness.py" \
     --app api="${CLAUDE_SKILL_DIR}/blueprints/<api-id>" --app web="${CLAUDE_SKILL_DIR}/blueprints/react-spa" \
     --arch <architecture> --db sqlite --level <minimal|standard|full> [--team] [--ci] [--hooks <list>] \
     [--roles review] --name <project-name> --out .
   ```

   It also writes `apps/api/CLAUDE.md` and `apps/web/CLAUDE.md`. Without `python3`, offer `layout=single`.
4. In Step 6 run the `verify` commands listed in the root `CLAUDE.md` (both apps), from the root.
   In Step 7 add `"apps": {"api": "<api-id>", "web": "react-spa"}` and `choices.layout: "monorepo"`.

Every generated file must be consistent with the others: the commands in `CLAUDE.md`, in
`.claude/skills/check/SKILL.md`, in CI and in `scaffold.lock.json` all come from the `verify` list
in the blueprint's `harness.json`, which matches blueprint section 7.

## Step 6: Verify (mandatory)

Run the blueprint's **Verify commands** (section 7) in the listed order, from the project root.
In the monorepo layout, use the `verify` commands of the root `CLAUDE.md` instead.
In fallback mode, use the commands you recorded in the generated `CLAUDE.md`.

For each command:

1. Run it non-interactively with a reasonable timeout and capture the exit code.
2. If it fails, read the error, fix the **generated** code or config, and run it again.
   You may make at most 3 fix attempts per command.
3. Allowed fixes: correct code, imports, config, versions, or missing dependencies.
   Not allowed: deleting or skipping tests, adding `skip`/`xfail`/`.only`, adding lint-disable or
   type-ignore comments, loosening compiler or linter strictness, or editing files that existed
   before this run.

In retrofit mode, compare with the **baseline** you ran before generating (Step 4). If something already
failed there, record it and do not try to fix the user's code. Your job is only to make sure you did not
add new failures.

The scaffold is **done** only when every Verify command passes. If any still fails after
3 attempts, stop, record it in the lock file as failed, and report it honestly with the last
20 lines of output and your best guess at the cause. Do not describe a failed scaffold as working.

## Step 7: Write `scaffold.lock.json`

Write `scaffold.lock.json` at the project root following
[references/lockfile.md](references/lockfile.md). If `python3` is available, let the script do it,
so the format and validation are always right: pipe a JSON object with your choices, toolchain,
commands, verify results and file lists into
`python3 "${CLAUDE_SKILL_DIR}/scripts/write_lock.py" --out .` (the object's shape is in the
script's docstring). It adds the generator, version and time, rejects inconsistent data, and never
overwrites an existing lock file. It also records a hash of every created file, so write the lock last.
Record every choice, the blueprint id and
version, the toolchain versions found in Step 0, the verify commands and their results, and the
lists of created and proposed files (without an earlier lock file, also list the renderer's `unchanged`
files as created: an interrupted run wrote them). Write it even if Verify failed, so the run can be resumed.
In retrofit mode, if `scaffold.lock.json` already exists, write `scaffold.lock.json.scaffold-proposed`.

## Step 7b: Initial git commit (greenfield only)

Run this only when all of these hold: mode is `greenfield`, every Verify command passed, the
`git` argument is not `false`, `git` is installed, and the directory is not already inside a
repository (`git rev-parse --is-inside-work-tree` fails). Otherwise skip it silently, and never
do it in retrofit mode or after a failed Verify.

1. `git init -b main` (fall back to `git init` plus `git symbolic-ref HEAD refs/heads/main` on
   git older than 2.28).
2. `git add -A`. The blueprint's `.gitignore` keeps `node_modules`, `.venv`, `.env`, build output
   and local databases out. Do not add anything by name.
3. `git commit -m "chore: scaffold with slash-scaffold"`. If git has no `user.name` or
   `user.email`, do not invent one: leave the files staged and tell the user to run the commit
   themselves.
4. Record `"git": {"initialized": true, "commit": "<short sha>"}` in the report. Never add a
   remote and never push.

## Step 8: Final report

Keep it short and concrete:

1. One line with the result: "Verified: build, test and lint pass" or what failed.
2. How to run it: the dev server command and the URL of `/health`.
3. What was created, grouped by purpose (app, slice, harness, team kit). In retrofit mode, list
   every `*.scaffold-proposed` file and how to review it (for example
   `diff REVIEW.md REVIEW.md.scaffold-proposed`).
4. Skills, when any were enabled: say they are enabled for this project only, and that on first launch Claude
   Code will ask to install them (accept once, or run the `claude plugin install ... --scope project`
   lines from the report). Say that `skills=none` skips them.
5. Standard or full harness: say that the `allow` rules and hooks in `.claude/settings.json` start working on each
   teammate's machine once they trust the folder in Claude Code (`ask` and `deny` rules always apply), and that the safety
   hooks block the call when they crash or time out.
6. Jira, when chosen: each person approves the Atlassian server when Claude Code asks, runs `/mcp` once to sign in,
   and can then use `/ticket PROJ-123`. Say that this was not tested against a real Jira site.
7. Suggested next steps: say whether Step 7b created the repository and first commit. If it was
   skipped because there is no repository and `git=false` or no git identity, suggest `git init`
   and a first commit. Never commit in retrofit mode. Then try `/plan-feature` on a first feature if the harness includes it.
