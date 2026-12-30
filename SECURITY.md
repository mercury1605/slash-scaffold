# Security policy

slash-scaffold is a Claude Code plugin. It runs your project's own checks and generates files and
hooks (for example `protect_paths.py` and `block_deploy.py`) that run on your machine.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private reporting:
**Security > Report a vulnerability** on this repository. Include the plugin version, what you
did, and what you expected. You should get a first reply within about a week.

Examples of in-scope problems: a generated hook that can be bypassed in a way that exposes
secrets or runs a blocked command, a retrofit, upgrade or `/scaffold remove` that overwrites or deletes user files,
or generated code that writes secrets to disk or git.

## Supported versions

Only the latest release receives fixes.

## Scope note

The guardrail hooks reduce mistakes; they are not a sandbox. Review what Claude does before
approving commands.
