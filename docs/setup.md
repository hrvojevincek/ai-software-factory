# One-time setup

## 1. Create the factory's GitHub App

GitHub, Settings, Developer settings, GitHub Apps, New GitHub App.

| Setting | Value |
| --- | --- |
| Name | `hrvoje-ai-factory` (any unique name) |
| Homepage URL | `https://github.com/hrvojevincek/ai-software-factory` |
| Webhook | Off |
| Repository permissions | Contents: Read and write; Issues: Read and write; Pull requests: Read and write; Metadata: Read |
| Where can it be installed | Only on this account |

Then note the **App ID**, generate a **private key** (a `.pem` file), and install the App on the repositories the
factory works on (The-Selector first).

The App's token is what pushes the branch and opens the PR. A PR opened with the default Actions token would not
start the repository's CI on its own; one opened by an App does.

## 2. Create the builder token

For Claude Code, on your own computer, with a Claude Pro or Max plan:

```sh
claude setup-token
```

For Grok, create an API key at https://console.x.ai (API Keys). The factory reads it from the `xai_api_key` secret.

## 3. Add the secrets to each app repository

Repository, Settings, Secrets and variables, Actions, New repository secret:

| Secret | Value |
| --- | --- |
| `CLAUDE_CODE_OAUTH_TOKEN` | the Claude token from step 2; used when `agent` is `claude-code`, and for Claude review when present |
| `xai_api_key` | the xAI API key from step 2, when `agent` is `grok` |
| `FACTORY_APP_ID` | the App ID from step 1 |
| `FACTORY_APP_PRIVATE_KEY` | the full contents of the `.pem` file |

With the GitHub CLI: `gh secret set CLAUDE_CODE_OAUTH_TOKEN --repo hrvojevincek/The-Selector`, and so on.

## 4. Linear (optional in phase 1)

Connect your Linear workspace to the repository with Linear's GitHub integration and turn on issue sync. Test once:
add the `ai` label in Linear and check that it appears on the GitHub issue. The run's first log line shows which bot
added the label; put that exact login in `trusted_bots` in `factory.yaml` (expected `linear[bot]`). If the label does
not sync, label the GitHub issue yourself.

## 5. First run

1. Check that the repository's `checks` command passes on the default branch.
2. Open an issue such as "Add unit tests for the Mixcloud search in src/lib/server/jobs/find-mixes.ts".
3. Add the `ai` label and watch the Actions tab.

## Security notes

- The sandbox job runs the agent and the repository's own install and check scripts with the model token in its
  environment but no GitHub credential. Use it only on repositories whose dependencies you trust.
- On a public repository, run logs and artifacts are public: never print secrets, and keep personal data out of
  issues and reports.
- Only people with write access, or bots listed in `trusted_bots`, can start a run.
