# ai-software-factory

A reusable GitHub workflow that turns an issue labelled `ai` into a verified draft pull request, using Claude Code
or Grok (via OpenCode) with the pstack skills. Any repository plugs in with `factory.yaml` and one small workflow file.

## Map

- `.github/workflows/factory.yml`: the reusable workflow; jobs prepare, sandbox, publish, review, finish
- `scripts/factory.py`: every decision that moves a run (config, trust, prompt, status); agents never decide these
- `prompts/run.md`: the prompt the sandbox agent gets
- `templates/app/`: the files an app repository copies
- `docs/setup.md`: one-time setup (GitHub App, secrets, Linear)
- `tests/`: `python3 -m unittest discover tests`

## Rules

- The sandbox job never holds a GitHub credential. Only prepare and publish mint the GitHub App token.
- Pull requests open as drafts. After CI is green and the review approves, finish marks them ready and requests
  hrvojevincek. The factory never merges, never pushes a default branch and never overwrites a branch.
- A decision that moves a run lives in `scripts/factory.py` with a test, never in a prompt.
- Pin every third-party version (Claude Code, OpenCode, pstack commit, actions) and change pins in their own commit.
- Keep this file under one page: it is loaded on every run.
- OpenCode reads `AGENTS.md`, which has the same contents as this file.
