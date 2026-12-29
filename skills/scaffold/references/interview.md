# Interview script

One wave: a single AskUserQuestion call with up to 4 questions. Each question has 2 to 4
options; the tool adds "Other" automatically, which is how users type a custom answer.
Keep `header` labels at 12 characters or fewer. Put the recommended option first with
"(Recommended)" in its label, and give every option a one-line `description` that explains the
trade-off in plain words for a student or solo developer.

Skip a question when its answer is already known (from `$ARGUMENTS` or Step 0). If every question is known, skip the
wave and mention the values in the pre-flight instead.

## Argument keys

`key=value` pairs in `$ARGUMENTS` pre-answer questions. Unknown keys are ignored with a warning; that includes `stack`,
`arch`, `db`, `pm`, `layout`, `quality`, `depth` and `extras`, which 0.7.0 and older used to create a project.

| Key | Values | What it sets |
| --- | --- | --- |
| `name` | kebab-case project name | Project name (default: the folder name) |
| `harness` | `minimal`, `standard` (default), `full` | AI harness level |
| `team` | `solo` (default), `team` | `team` adds the team kit |
| `tools` | `none`, or a comma list of `jira`, `github` | Team tools (harness `standard` or `full` only) |
| `skills` | `none` (default), `default` (all of them), or a comma list of `code-review`, `commit-commands`, `context7`, `skill-creator`, `ui-ux-pro-max`, `impeccable` | Skills (project-scope plugins). They are third-party code, so enable them only when the user names them |
| `hooks` | `none` (default), or a comma list of `stop-verify`, `guard-harness` | Extra hooks (harness `standard` or `full` only) |
| `roles` | `none` (default), `review` | Agent roles: `review` adds the read-only `reviewer` subagent (harness `standard` or `full` only) |
| `hub` | path to a context hub, e.g. `../hub` | Registers this service in that hub (experimental, see `hub.md`) |
| `git` | `true` (default), `false` | `/scaffold hub` only: `false` skips `git init` and the first commit of the hub |

Example: `/slash-scaffold:scaffold harness=full team=team tools=github --yes`. With `--yes`, use the default for every
other question (gotchas, paths and approvals: none) and do not call AskUserQuestion at all. This is how headless runs
(`claude -p`) and CI use the skill. `roles=review`, `hooks=` or `tools=` together with `harness=minimal` is a conflict: stop and
report it.

## Hub hint

Not a question. When `hub` is not given, and `../hub/workspace.json` exists or the README or
code shows this service calling, or called by, a service kept in another repository, add one pre-flight
line: "This looks like one of several repositories. A context hub (experimental) keeps their contracts and
backlog in one place: run `/scaffold hub` in the parent folder, then `hub=../hub` here." If the hub already
exists, only the second step is needed. Never add `hub=` without the user asking.

## The questions

Ask only what the inspector cannot find out. State what was detected in one line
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
     pull requests and CI runs needs no approval, changing them asks first. When the inspector finds no `gh` (`tools.gh`
     is null), do not recommend it, and say how to install it.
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

Everything else takes its argument value or its default, is shown in the pre-flight and can be changed there.
