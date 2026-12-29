# Contributing to slash-scaffold

Thanks for helping! This project is young, so issues describing a failed scaffold are as valuable
as code.

## Ways to contribute

- **Report a broken scaffold.** Open an issue with your OS, the command you ran, and the `verify`
  block from the generated `scaffold.lock.json`.
- **Improve detection** (`skills/scaffold/scripts/inspect_project.py`) for a project whose stack, commands or generated
  folders it gets wrong. Add a small project like yours to `tests/fixtures/repos/`.
- **Improve the orchestrator** (`skills/scaffold/SKILL.md` and `references/`). Please open an
  issue first for larger changes to the interview or the safety rules.

## Develop locally

Load the plugin straight from your clone, without installing it:

```bash
git clone https://github.com/mercury1605/slash-scaffold
cd /path/to/a/project   # a copy, or one with a clean git status
claude --plugin-dir /path/to/your/clone/of/slash-scaffold
```

Then run `/slash-scaffold:scaffold` inside that session. After editing the skill, run
`/reload-plugins` or start a new session.

Run the offline tests (standard library only, Python 3.9+; with PyYAML installed they also run `scripts/check_harness.py`):

```bash
python3 -m unittest discover -s tests -v
```

Check the manifests and skill before opening a PR:

```bash
claude plugin validate . --strict
```

CI runs both on every pull request, on Linux and Windows.

## Running `/scaffold` headless (scripts and CI)

Pass every answer as `key=value` plus `--yes` (see `skills/scaffold/references/interview.md`) and
pre-approve what the skill needs. Use a throwaway copy of a project:

```bash
claude --plugin-dir /path/to/slash-scaffold -p \
  "/slash-scaffold:scaffold harness=standard --yes" \
  --permission-mode acceptEdits \
  --allowedTools "Bash(uv *)" "Bash(python3 *)" "Bash(git status*)" "Bash(ls*)"
```

Nothing is overwritten: files that already exist get a `*.scaffold-proposed` sibling.

To run the same end-to-end check the weekly workflow runs (it calls the API, roughly $0.3 to $1
per run):

```bash
scripts/e2e-scaffold.sh
```

## Ground rules for all changes

- Everything is written in English.
- The defaults must run on a student laptop with no paid services, accounts or Docker.
- Never weaken the safety rules: no overwriting user files, no skipping Verify,
  no "fixing" a failure by disabling tests or lint rules.
- Keep `SKILL.md` lean. Long procedures belong in `references/`.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`,
`chore:`). For example `fix: keep the health URL on upgrade`.

## License

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
