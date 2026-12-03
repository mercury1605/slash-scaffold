# Contributing to slash-scaffold

Thanks for helping! This project is young, so issues describing a failed scaffold are as valuable
as code.

## Ways to contribute

- **Report a broken scaffold.** Open an issue with your OS, the command you ran, and the `verify`
  block from the generated `scaffold.lock.json`.
- **Improve a blueprint.** Framework CLIs change flags and versions often; keeping blueprints
  current is ongoing work.
- **Add a blueprint** for a new stack (see below).
- **Improve the orchestrator** (`skills/scaffold/SKILL.md` and `references/`). Please open an
  issue first for larger changes to the interview or the safety rules.

## Develop locally

Load the plugin straight from your clone, without installing it:

```bash
git clone https://github.com/mercury1605/slash-scaffold
mkdir /tmp/try-scaffold && cd /tmp/try-scaffold
claude --plugin-dir /path/to/your/clone/of/slash-scaffold
```

Then run `/slash-scaffold:scaffold` inside that session. After editing the skill, run
`/reload-plugins` or start a new session.

Run the offline tests (standard library only, Python 3.9+):

```bash
python3 -m unittest discover -s tests -v
```

Check the manifests and skill before opening a PR:

```bash
claude plugin validate . --strict
```

CI runs the same check on every pull request.

## Adding a blueprint

1. Copy `skills/scaffold/blueprints/_template.md` to `skills/scaffold/blueprints/<id>.md`.
2. Fill in all seven sections described in [docs/blueprint-spec.md](docs/blueprint-spec.md).
   Section 7 (Verify commands) is mandatory.
3. Put the verified source files in `skills/scaffold/blueprints/<id>/` and teach
   `scripts/verify-blueprint.sh` how to render them, so CI can check every combination without an
   LLM:

   ```bash
   scripts/verify-blueprint.sh <id> <architecture> <database>
   ```

4. Keep `status: experimental` until you have also run, in a clean empty folder, for every
   architecture and database the blueprint lists:

   ```
   /slash-scaffold:scaffold demo stack=<id> arch=<arch> db=<db> --yes
   ```

   and Verify passed each time.
5. Open a PR and paste the `verify` block of each `scaffold.lock.json` into the description.

## Running `/scaffold` headless (scripts and CI)

Pass every answer as `key=value` plus `--yes` (see `skills/scaffold/references/interview.md`) and
pre-approve what the skill needs. Use a throwaway folder:

```bash
cd "$(mktemp -d)"
claude --plugin-dir /path/to/slash-scaffold -p \
  "/slash-scaffold:scaffold demo stack=fastapi arch=layered db=sqlite harness=standard --yes" \
  --permission-mode acceptEdits \
  --allowedTools "Bash(uv *)" "Bash(python3 *)" "Bash(git status*)" "Bash(ls*)"
```

In an existing repository this is retrofit mode: nothing is overwritten, and files that already
exist get a `*.scaffold-proposed` sibling.

To run the same end-to-end check the weekly workflow runs (it calls the API, roughly $0.3 to $1
per run):

```bash
scripts/e2e-scaffold.sh greenfield fastapi layered sqlite
scripts/e2e-scaffold.sh retrofit
```

## Ground rules for all changes

- Everything is written in English.
- The defaults must run on a student laptop with no paid services, accounts or Docker.
- Never weaken the safety rules: no overwriting user files in retrofit mode, no skipping Verify,
  no "fixing" a failure by disabling tests or lint rules.
- Keep `SKILL.md` lean. Stack-specific detail belongs in a blueprint; long procedures belong in
  `references/`.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`,
`chore:`). Mention the blueprint in the scope when relevant, for example
`fix(fastapi): pin ruff to 0.8`.

## License

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
