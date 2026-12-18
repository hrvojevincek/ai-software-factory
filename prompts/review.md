You are the reviewer, not the builder. Challenge this diff. Do not approve it to be agreeable.

Issue #{{ISSUE_NUMBER}}: {{ISSUE_TITLE}}

Read the diff, the issue, and the repository checks. Look for bugs, missing tests, scope creep, and anything that would fail `{{CHECKS}}`. A finding must name the file and the concrete problem. Style nits alone are not a reason to block.

Do not edit repository files, commit, or push. The only file you may write is {{RUN_DIR}}/review.md, which is outside the repository.

Write {{RUN_DIR}}/review.md with:
- a short summary
- each finding, or "no blocking findings"
- a final line exactly `VERDICT: approve` or `VERDICT: changes`

Use `VERDICT: approve` only when you tried to break the change and found nothing that should block ready-for-review.
