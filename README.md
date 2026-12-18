# ai-software-factory

Label an issue `ai`, get back a draft pull request whose checks pass, with a report of what changed and why.

```
issue labelled "ai"
  -> prepare   reads factory.yaml, checks who asked, labels the issue ai:implementing, builds the prompt
  -> sandbox   Claude Code or Grok/OpenCode + pstack bug-fix playbook, read-only, no GitHub credential;
               then the repository's own checks run, independently of the agent
  -> publish   pushes factory/issue-N, opens a draft PR with the report
  -> review    one review: Claude Code, or grok-4.7 if no Claude token. Findings are posted on the PR.
  -> finish    if CI is green and the review approves, marks the PR ready and requests hrvojevincek;
               if the review flags issues, the pull request is converted back to a draft and hrvojevincek is pinged
```

You approve two things: the issue you label, and the merge. The factory never merges.

## Plug a repository in

1. Copy `templates/app/factory.yaml` to the repository root and set `checks` to the command that defines green.
2. Copy `templates/app/.github/workflows/ai-factory.yml` and `templates/app/.factory/LESSONS.md`.
3. Add the three repository secrets from [docs/setup.md](docs/setup.md).
4. Make sure `checks` passes on the default branch, then label an issue `ai`.

## How a run is judged

`scripts/factory.py finalize` decides the status, not the agent:

| Status | When |
| --- | --- |
| `done` | commits exist, the repository's checks pass, the agent reports every criterion met |
| `needs-human` | as `done`, but the change touches a `sensitive_paths` pattern |
| `stuck` | no commits, checks fail, the agent reports a blocker, or the run edited the lessons file, `factory.yaml` or `.github/` |

## Memory

Each app keeps `.factory/LESSONS.md`. Every run reads it first. Runs only suggest new lessons in their report; you
decide what goes in.

## Roadmap

1. Issue to draft PR (this release)
2. When CI is green, mark the draft ready and request hrvojevincek. Slack, approve, and reject buttons are deferred.
3. Planning front: grill, spec, Linear tickets
4. Review: one Claude Code review, or grok-4.7 if no Claude token. Flagged issues stop for hrvojevincek.
5. Plug and play for any repository

## Credits

Uses [pstack](https://github.com/cursor/plugins/tree/main/pstack) by Lauren Tan (MIT), fetched at a pinned commit
at run time. Ideas from Vercel's eve software factory, falkobuttler/software-factory, Benny and others, rewritten
here. See [THIRD_PARTY.md](THIRD_PARTY.md).
