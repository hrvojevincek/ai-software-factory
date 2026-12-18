#!/usr/bin/env python3
"""Deterministic steps of a factory run. Agents judge; this script decides.

Subcommands:
  config    read and validate the app's factory.yaml, write its values as step outputs
  trust     decide whether the person or bot that labelled the issue may start a run
  prompt    build the sandbox prompt from the template, the issue and the config
  finalize  decide the run's status from the checks, the commits and the agent's report
  verdict   read the reviewer's VERDICT line; a missing file is failed, anything other than approve is changes

Every subcommand prints one line, so a log stays readable.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

SCHEMA_VERSION = 1
DEFAULTS = {
    "agent": "claude-code",
    "model": "sonnet",
    "node_version": "22",
    "setup": "",
    "max_minutes": 30,
    "trigger_roles": ["admin", "maintain", "write"],
    "trusted_bots": [],
    "lessons": ".factory/LESSONS.md",
    "playbook": "bug-fix",
    "sensitive_paths": [],
    "base_branch": "dev",
}
REQUIRED = ["version", "checks"]
AGENTS = {"claude-code", "grok"}
PLAYBOOKS = {"bug-fix", "feature", "refactoring"}
ROLE_RANK = {"read": 0, "triage": 1, "write": 2, "maintain": 3, "admin": 4}


class ConfigError(ValueError):
    pass


def load_config(path: Path) -> dict:
    if not path.is_file():
        raise ConfigError(f"{path} not found: add factory.yaml to the repository root")
    raw = yaml.safe_load(path.read_text()) or {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{path} must be a mapping")
    missing = [k for k in REQUIRED if k not in raw]
    if missing:
        raise ConfigError(f"{path} is missing: {', '.join(missing)}")
    if raw["version"] != SCHEMA_VERSION:
        raise ConfigError(f"{path}: version must be {SCHEMA_VERSION}")
    unknown = set(raw) - set(DEFAULTS) - set(REQUIRED)
    if unknown:
        raise ConfigError(f"{path}: unknown keys: {', '.join(sorted(unknown))}")
    cfg = {**DEFAULTS, **raw}
    if cfg["agent"] not in AGENTS:
        raise ConfigError(f"agent must be one of {sorted(AGENTS)}")
    if cfg["playbook"] not in PLAYBOOKS:
        raise ConfigError(f"playbook must be one of {sorted(PLAYBOOKS)}")
    if not isinstance(cfg["max_minutes"], int) or not 5 <= cfg["max_minutes"] <= 120:
        raise ConfigError("max_minutes must be a whole number from 5 to 120")
    for key in ("trigger_roles", "trusted_bots", "sensitive_paths"):
        if not isinstance(cfg[key], list) or not all(isinstance(v, str) for v in cfg[key]):
            raise ConfigError(f"{key} must be a list of strings")
    bad_roles = set(cfg["trigger_roles"]) - set(ROLE_RANK)
    if bad_roles:
        raise ConfigError(f"trigger_roles has unknown roles: {', '.join(sorted(bad_roles))}")
    if not str(cfg["checks"]).strip():
        raise ConfigError("checks must be a command")
    if not isinstance(cfg["base_branch"], str) or not cfg["base_branch"].strip():
        raise ConfigError("base_branch must be a branch name")
    return cfg


def is_trusted(sender: str, sender_type: str, permission: str, cfg: dict) -> bool:
    """A bot is trusted only by its exact login; a person only by their repository role."""
    if sender_type == "Bot":
        return sender in cfg["trusted_bots"]
    return permission in cfg["trigger_roles"]


def touched_sensitive(paths: list[str], patterns: list[str]) -> list[str]:
    return sorted({p for p in paths for pat in patterns if fnmatch.fnmatch(p, pat)})


PROTECTED = ["factory.yaml", ".github/*"]


def decide_status(*, checks_passed: bool, commits: int, agent_status: str,
                  sensitive_hits: list[str], lessons_touched: bool,
                  protected_hits: list[str] | None = None) -> tuple[str, str]:
    """Return (status, reason). status is done, stuck or needs-human."""
    if lessons_touched:
        return "stuck", "the run edited the lessons file, which only a person may change"
    if protected_hits:
        return "stuck", "the run edited factory or CI files: " + ", ".join(protected_hits)
    if commits == 0:
        return "stuck", "the run made no commits"
    if not checks_passed:
        return "stuck", "the repository checks failed after the run"
    if agent_status != "done":
        return "stuck", "the agent reported that it is stuck"
    if sensitive_hits:
        return "needs-human", "the change touches sensitive paths: " + ", ".join(sensitive_hits)
    return "done", "checks pass and the agent reports every criterion met"


def write_outputs(values: dict) -> None:
    out = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{k}={json.dumps(v) if isinstance(v, (list, dict)) else v}" for k, v in values.items()]
    if out:
        with open(out, "a") as fh:
            fh.write("\n".join(lines) + "\n")
    else:
        print("\n".join(lines))


def cmd_config(args) -> int:
    cfg = load_config(Path(args.path))
    write_outputs({k: cfg[k] for k in sorted(cfg)})
    print(f"factory.yaml ok: agent={cfg['agent']} model={cfg['model']} playbook={cfg['playbook']}")
    return 0


def cmd_trust(args) -> int:
    cfg = load_config(Path(args.path))
    ok = is_trusted(args.sender, args.sender_type, args.permission, cfg)
    write_outputs({"trusted": str(ok).lower()})
    print(f"trust: {args.sender} ({args.sender_type}, {args.permission or 'no role'}) -> {ok}")
    return 0


def cmd_prompt(args) -> int:
    cfg = load_config(Path(args.path))
    issue = json.loads(Path(args.issue).read_text())
    template = Path(args.template).read_text()
    prompt = (template
              .replace("{{PLAYBOOK}}", cfg["playbook"])
              .replace("{{CHECKS}}", str(cfg["checks"]))
              .replace("{{LESSONS}}", cfg["lessons"])
              .replace("{{SENSITIVE}}", ", ".join(cfg["sensitive_paths"]) or "none")
              .replace("{{RUN_DIR}}", args.run_dir)
              .replace("{{ISSUE_NUMBER}}", str(issue["number"]))
              .replace("{{ISSUE_TITLE}}", issue["title"])
              .replace("{{ISSUE_BODY}}", issue.get("body") or "(no description)"))
    if cfg["agent"] == "grok":
        # OpenCode cannot load the Claude Code pstack plugin; put the playbook in the prompt.
        if prompt.startswith("/pstack:poteto-mode"):
            prompt = prompt.split("\n", 1)[1].lstrip()
        if args.playbook_file:
            playbook = Path(args.playbook_file).read_text()
            prompt = (
                "Follow this pstack playbook. Factory rules below win on conflict. "
                "Do not open a pull request; the publish job does that.\n\n"
                + playbook + "\n\n" + prompt
            )
    Path(args.out).write_text(prompt)
    print(f"prompt written: {args.out} ({len(prompt)} characters)")
    return 0


def git(*cmd: str) -> str:
    return subprocess.run(["git", *cmd], check=True, capture_output=True, text=True).stdout


def read_verdict(text: str) -> str:
    """Fail closed: only a single explicit approve line lets the PR go ready."""
    found = [line.split(":", 1)[1].strip().lower()
             for line in text.splitlines() if line.lower().startswith("verdict:")]
    return "approve" if found == ["approve"] else "changes"


def cmd_verdict(args) -> int:
    path = Path(args.file)
    verdict = "failed" if not path.is_file() else read_verdict(path.read_text())
    write_outputs({"verdict": verdict})
    print(f"review verdict: {verdict}")
    return 0


def cmd_finalize(args) -> int:
    cfg = load_config(Path(args.path))
    commits = int(git("rev-list", "--count", f"{args.base}..HEAD").strip())
    changed = [p for p in git("diff", "--name-only", f"{args.base}..HEAD").splitlines() if p]
    run_dir = Path(args.run_dir)
    status_file = run_dir / "status.txt"
    agent_status = status_file.read_text().strip() if status_file.is_file() else "missing"
    status, reason = decide_status(
        checks_passed=args.checks_exit == 0,
        commits=commits,
        agent_status=agent_status,
        sensitive_hits=touched_sensitive(changed, cfg["sensitive_paths"]),
        lessons_touched=cfg["lessons"] in changed,
        protected_hits=touched_sensitive(changed, PROTECTED),
    )
    summary = {"status": status, "reason": reason, "commits": commits,
               "checks_exit": args.checks_exit, "agent_status": agent_status, "changed": changed}
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    write_outputs({"status": status, "commits": commits})
    print(f"run status: {status} ({reason})")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("config"); c.add_argument("--path", default="factory.yaml")
    t = sub.add_parser("trust"); t.add_argument("--path", default="factory.yaml")
    t.add_argument("--sender", required=True); t.add_argument("--sender-type", required=True)
    t.add_argument("--permission", default="")
    pr = sub.add_parser("prompt"); pr.add_argument("--path", default="factory.yaml")
    pr.add_argument("--issue", required=True); pr.add_argument("--template", required=True)
    pr.add_argument("--run-dir", required=True); pr.add_argument("--out", required=True)
    pr.add_argument("--playbook-file", default="")
    f = sub.add_parser("finalize"); f.add_argument("--path", default="factory.yaml")
    f.add_argument("--base", required=True); f.add_argument("--run-dir", required=True)
    f.add_argument("--checks-exit", type=int, required=True)
    v = sub.add_parser("verdict"); v.add_argument("--file", required=True)
    args = p.parse_args(argv)
    try:
        return {"config": cmd_config, "trust": cmd_trust, "prompt": cmd_prompt,
                "finalize": cmd_finalize, "verdict": cmd_verdict}[args.cmd](args)
    except ConfigError as e:
        print(f"::error::{e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
