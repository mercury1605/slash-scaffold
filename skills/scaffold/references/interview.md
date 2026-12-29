# Interview script

Three waves for a new project, one for an existing one, each one AskUserQuestion call with up to 4 questions. Each question has 2 to 4
options; the tool adds "Other" automatically, which is how users type a custom answer.
Keep `header` labels at 12 characters or fewer. Put the recommended option first with
"(Recommended)" in its label, and give every option a one-line `description` that explains the
trade-off in plain words for a student or solo developer.

Skip a question when its answer is already known (from `$ARGUMENTS`, Step 0, or an earlier wave).
If every question of a wave is known, skip the wave entirely and mention the values in the
pre-flight table instead.

## Argument keys

`key=value` pairs in `$ARGUMENTS` pre-answer questions. Unknown keys are ignored with a warning.

| Key | Values | Question it answers |
| --- | --- | --- |
| `name` | kebab-case project name | Project name |
| `stack` | a blueprint `id` (e.g. `nextjs-fullstack`, `fastapi`, `nestjs-api`, `react-spa`) or free text | Stack |
| `arch` | `modular-monolith`, `layered` | Architecture |
| `team` | `solo`, `team` | Who is building |
| `db` | `sqlite`, `postgres`, `none` | Database |
| `pm` | a value from the blueprint's `package-managers` (v1: `npm`, `uv`) | Package manager |
| `layout` | `single` (default with `--yes`), `monorepo` | API plus React web in one repository (`fastapi`, `nestjs-api` only) |
| `hub` | path to a context hub, e.g. `../hub` | Registers this service in that hub (experimental, see `hub.md`); implies `layout=single`. With `layout=monorepo` too: with `--yes` stop and report the conflict, otherwise point it out in the pre-flight and ask which to keep |
| `quality` | `standard`, `standard-ci` | Quality and CI |
| `depth` | `slice`, `skeleton` | Boilerplate depth |
| `harness` | `minimal`, `standard`, `full` | AI harness level |
| `extras` | comma list of `openapi`, `docker`, `team-kit`, `context7` | Extras |
| `skills` | `default` (default for a new project), `none` (default for an existing one), or a comma list of `code-review`, `commit-commands`, `context7`, `skill-creator`, `ui-ux-pro-max`, `impeccable` | Skills (project-scope plugins). `none` skips them all |
| `hooks` | `none` (default), or a comma list of `stop-verify`, `guard-harness` | Extra hooks (standard and full harness only) |
| `roles` | `none` (default), `review` | Agent roles: `review` adds the read-only `reviewer` subagent (harness `standard` or `full` only) |
| `tools` | `none` (default), or a comma list of `jira`, `github` | Team tools (existing project, harness `standard` or `full` only) |
| `git` | `true` (default), `false` | Not asked. `false` skips `git init` and the first commit |

Example: `/slash-scaffold:scaffold todo app stack=fastapi arch=layered db=sqlite harness=standard --yes`.
With `--yes` and all required keys present (`stack`, `arch`), use the recommended default for every
other question and do not call AskUserQuestion at all. This is how headless runs (`claude -p`) and
CI use the skill. In retrofit mode no key is required.

## Hub hint (greenfield and retrofit, every stack)

Not a question. When `hub` is not given, and `../hub/workspace.json` exists or (retrofit) the README or
code shows this service calling, or called by, a service kept in another repository, add one pre-flight
line: "This looks like one of several repositories. A context hub (experimental) keeps their contracts and
backlog in one place: run `/scaffold hub` in the parent folder, then `hub=../hub` here." If the hub already
exists, only the second step is needed. Never add `hub=` without the user asking.

## Retrofit: the only wave

For an existing project, ask only what the inspector cannot find out. State what was detected in one line
("Detected: Next.js 15 with pnpm, no tests configured."), then ask these four in one call. A wrong detection
is corrected in the pre-flight ("Change something").

1. **Gotchas** (header `Gotchas`): "What do Claude or new teammates keep getting wrong here?"
   - "Nothing yet (Recommended)": add them to `.claude/rules/slash-scaffold.md` later, when a mistake repeats.
   - A concrete candidate from the inspection, for example "Two package managers: use pnpm only". Without one:
     "I'll describe one", then ask for it in plain text.
   The user can also type their own through "Other".
2. **Never touch** (header `Never touch`, `multiSelect: true`): "Which files must Claude never edit?" Offer
   concrete paths, such as a legacy folder or generated files with their own name pattern. Say what is already
   blocked instead of offering it: `.env` files, lockfiles, and the committed folders the inspector put in
   `protectedPaths` (`vendor`, `src/__generated__`); name those folders and remove one from `protectedPaths` when the
   user says it holds their own code. One candidate: add
   "Nothing else". No candidate: skip this question.
3. **Ask first** (header `Ask first`, `multiSelect: true`): "Which steps need your approval?"
   - "Database migrations", when `signals.migrations` is not empty
   - "New dependencies"
   - "Deploy or release commands"
4. **Team tools** (header `Team tools`, `multiSelect: true`): "Which tools should Claude use for tickets and pull
   requests?" Skip it when `tools` is given or the harness is `minimal`.
   - "GitHub", first and "(Recommended)" when the inspector says `github: true`: uses the `gh` command. Reading issues,
     pull requests and CI runs needs no approval, changing them asks first.
   - "Jira": adds the Atlassian MCP server to `.mcp.json` and `/ticket PROJ-123`, which reads a ticket and drafts a
     spec. Say in the description that it was not tested against a real Jira site. Leave the option out when `.mcp.json`
     already has another Jira server, and say so.
   - "None"

Put the answers in the emitted `harness.json` before rendering:

- Gotchas: append them to `gotchas`.
- Never touch: add globs to `protectedPaths`. The edit hook of the standard and full harness blocks them. Write
  a folder as `vendor/*` (it covers subfolders; `vendor`, `vendor/` and `./vendor/*` match nothing) and a literal
  `[` as `[[]`, for example `app/[[]locale]/legacy/*`. Also append the gotcha "Never edit: ...", because the
  minimal harness has no hooks and an upgrade does not keep `protectedPaths`.
- Ask first: add permission rules to `ask`, next to `Bash(git push *)`, for the commands this project really uses:
  the package manager's add command (`Bash(npm install *)`, `Bash(uv add *)`), the migration command
  (`Bash(npx prisma migrate *)`, `Bash(alembic upgrade *)`), deploy targets from `signals.makeTargets` and
  `signals.ciCommands` (`Bash(make deploy *)`). Write only the `Bash(...)` form: the renderer adds the PowerShell one.
  An `ask` rule wins over `allow`, so it must not match a `verify` command. Also append one gotcha, "Ask the user
  before: ...", because a rule only matches the usual form of a command and the minimal harness has no rules.

- Team tools: pass them as `--tools jira,github` (`none` when nothing is selected or with "None").

Everything else takes the argument value or this default, is shown in the pre-flight and can be changed there:
`harness=standard`, `team=solo`, `hooks=none`, `roles=none`, `skills=none` (plugins are third-party code, so an
existing project gets them only when the user names them), project name = folder name. Keep the current
layout: `arch`, `db`, `pm`, `layout`, `quality` and `depth` do not apply.

## Wave 1 of 3: Foundation (greenfield)

Start the message with the one-line inspection summary, then ask.

1. **Stack** (header `Stack`)
   - "Next.js full-stack (Recommended)": TypeScript, App Router, API routes and UI in one app.
     Recommend when Node is installed or the idea mentions a web UI.
   - "FastAPI": Python 3.12+ API with uv. Recommend instead when Python is present and Node is
     not, or the idea is API-only, data or ML flavoured.
   - Any other stack arrives through "Other". Treat it as experimental (see fallback.md).
   List only stacks that have a blueprint with `status: stable`; add experimental blueprints with
   "(experimental)" in the label if there is room.
2. **Architecture** (header `Architecture`)
   - "Modular monolith (Recommended)": code grouped by feature (`modules/tasks/...`). Easy to split
     work between team members, each owns a module.
   - "Layered": code grouped by role (`routes/`, `services/`, `repositories/`). Familiar from
     courses, fine for small apps.
   Microservices are not an architecture choice here. If the user asks for them via "Other", offer the
   modular monolith for this service and point to the Parts question in Wave 2: several services can
   share one repository (monorepo) or live in separate repositories around a context hub.
3. **Who is building** (header `Team`)
   - "Just me": solo side project.
   - "A team of 2 to 6": adds the team kit (module ownership guide, PR and issue templates).
4. **Project name** (header `Name`), only if not given in `$ARGUMENTS`:
   - "<folder name>" (the current directory name, kebab-cased), recommended when the folder is
     empty and has a meaningful name.
   - "<slug from the idea>" derived from the free text in `$ARGUMENTS`, if any.
   The user can type another name through "Other". Validate it as kebab-case.

## Wave 2 of 3: Data and quality

0. **Parts** (header `Parts`): only when the stack is `fastapi` or `nestjs-api`, greenfield, and
   neither `layout` nor `hub` is given. "How many separately running parts will the project have?"
   - "2: an API and a React web app (Recommended)": `layout=monorepo`, `apps/api` and `apps/web` with
     one CI and one set of Claude settings. SQLite only, no Docker. End the description with: "If the
     two need separate repositories (different owners or release schedules), type 'hub' under Other."
     On that answer, handle it as "Context hub" in the Layout follow-up.
   - "1: just this API": `layout=single`, one app at the repository root.
   - "3 or more": ask the follow-up **Layout** question below in its own call, then continue.
   With `--yes` and no `layout`, use `single`.

   **Layout** follow-up (header `Layout`), only after "3 or more":
   - "Monorepo (Recommended)": for one person or a small team that is not required to split
     repositories. Generates `apps/api` and `apps/web` now; more services go under `apps/` later.
   - "Context hub (experimental)": one repository per service plus a hub repository with the shared
     context (contracts, knowledge, backlog). Recommend instead when services have separate owners or
     releases, or repositories must be split. If `../hub/workspace.json` exists, continue with
     `hub=../hub` and `layout=single`; otherwise stop without writing anything and explain the two
     commands from `hub.md` (`/scaffold hub` in the parent folder, then `/scaffold hub=../hub` here).
   - "Just this service": `layout=single`, one service now.
   Microservices do not force several repositories by themselves; the hub is for when the
   organisation does.

   Parts and Database are asked in the same call, so a monorepo can come with another database
   answer (or `db=`). The monorepo uses SQLite whatever that answer is: if they differ, say so in
   the pre-flight and let the user switch to "1: just this API" through "Change a choice". With
   `--yes` and `layout=monorepo` plus a non-SQLite `db=`, stop and report the conflict. Do not offer
   the Docker extra in a monorepo.

1. **Database** (header `Database`). Skip this question when the blueprint's `databases` lists only
   `none` (the `react-spa` blueprint): the value is `none` and tasks live in the browser's localStorage.
   - "SQLite (Recommended)": a file on disk, nothing to install, perfect for coursework and demos.
   - "PostgreSQL via Docker": closer to production; needs Docker. Only recommend if Docker exists.
   - "No database": the slice keeps tasks in memory.
2. **Package manager** (header `Packages`): only ask when the blueprint's `package-managers`
   lists more than one, and then in a follow-up call (with Parts the batch would be 5). In v1 every
   blueprint has one (`npm` for Next.js, `uv` for FastAPI), so this question is skipped; if the
   required tool is missing, say how to install it.
3. **Quality and CI** (header `Quality`)
   - "Standard + GitHub Actions (Recommended)": lint, format, type check, tests, and a CI workflow
     that runs them on every push and PR.
   - "Standard, no CI": the same checks locally only.
4. **Boilerplate depth** (header `Depth`)
   - "Golden vertical slice (Recommended)": `/health` plus a complete `tasks` CRUD module with
     tests. It is the reference pattern Claude and teammates copy for new features.
   - "Skeleton only": folder structure, config and `/health` with its test.

## Wave 3 of 3: AI-native harness

1. **Harness level** (header `AI harness`)
   - "Standard (Recommended)": CLAUDE.md, `docs/architecture.md`, `REVIEW.md`, `specs/`,
     `.claude/settings.json` with safe pre-approved commands, guardrail hooks, a `verifier`
     subagent, and the `/plan-feature` and `/check` project skills.
   - "Minimal": just CLAUDE.md with commands, folder map and gotchas.
   - "Full, spec-driven": Standard plus `intent/` and `/capture-intent`, so an idea becomes an
     intent, then a spec, then code, all committed. Several people (or several Claude sessions)
     can work in parallel. Recommend for teams.
2. **Extras** (header `Extras`, `multiSelect: true`), only show options that apply:
   - "OpenAPI docs": interactive API docs page (FastAPI only, built in at `/docs`).
   - "Docker dev setup": Dockerfile and docker-compose.yml (forced on if Postgres was chosen).
   - "Team kit": module ownership guide, PR and issue templates (pre-selected for teams; mention
     that in the description since multiSelect has no default state).
   - "Context7 rules": tells Claude in CLAUDE.md to look up current library docs via Context7 MCP
     before using an unfamiliar API.

3. **Skills** (header `Skills`, `multiSelect: true`): project-scope plugins enabled in
   `.claude/settings.json`; they are installed per project, never globally. Ask the question only
   when `skills` is not in `$ARGUMENTS`; it makes the batch 3 questions (4 with Extra hooks). The user selects the groups
   they want; selecting none means `skills=none`. Because multiSelect has no default state, say in
   the question text that the recommendation is to pick all four.
   - "Code workflow (Recommended)": `code-review` and `commit-commands` (`/commit`), for reviewing
     and committing changes.
   - "Library docs (Recommended)": `context7`, fetches current docs for the libraries you use.
   - "UI and design (Recommended)": `ui-ux-pro-max` and `impeccable`, design guidance for front
     ends. Fine to leave out for a pure API project.
   - "Skill authoring": `skill-creator`, for writing your own skills. Mostly for advanced users.
   Map the selected groups to the comma list of plugin names and pass it as `--skills` (no groups:
   `none`; every group: `default`). With `--yes` use `default`.
4. **Extra hooks** (header `Hooks`, `multiSelect: true`): only for the standard or full harness, and
   only when `hooks` is not in `$ARGUMENTS`. Both are off unless selected; say so in the question text.
   - "Verify on stop": when Claude ends a turn that changed files, run the `/check` commands and send
     it back on a failure. Slower turns (up to 5 minutes); best when the checks are quick.
   - "Protect harness files": block Claude from editing `.claude/settings*.json`, hooks, agents,
     hook state and the `/check` skill until you create `.claude/harness-edit.on`. Covers the Edit
     and Write tools only, not shell commands.
   Pass the selection as `--hooks stop-verify,guard-harness` (nothing selected: `none`). With `--yes`
   use `none`.

5. **Agent roles** (header `Roles`): asked in a follow-up call after the Wave 3 batch, which already
   holds 4 questions. Ask it only when `roles` is not in `$ARGUMENTS` and the harness level is
   `standard` or `full`; for `minimal` the value is `none`.
   - "Verifier only (Recommended)": `none`, the same harness as without this question.
   - "Add a reviewer": `review`, a read-only `reviewer` subagent that checks the diff against the
     spec (correctness, missing tests, risks) and answers `pass` or `needs-changes`, at most 2
     rounds. Costs an extra subagent run per reviewed change.
   With `--yes` use `none`. `roles=review` together with `harness=minimal` is a conflict: stop and
   report it.

Authentication boilerplate is intentionally not offered in v1: it is easy to get subtly wrong and
hard to verify automatically.
