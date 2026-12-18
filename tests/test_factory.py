import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import factory  # noqa: E402

MINIMAL = "version: 1\nchecks: pnpm validate\n"


def write(tmp: Path, text: str) -> Path:
    p = tmp / "factory.yaml"
    p.write_text(text)
    return p


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_minimal_config_gets_defaults(self):
        cfg = factory.load_config(write(self.tmp, MINIMAL))
        self.assertEqual(cfg["agent"], "claude-code")
        self.assertEqual(cfg["max_minutes"], 30)
        self.assertEqual(cfg["trusted_bots"], [])
        self.assertEqual(cfg["base_branch"], "dev")

    def test_missing_file_is_an_error(self):
        with self.assertRaises(factory.ConfigError):
            factory.load_config(self.tmp / "nope.yaml")

    def test_missing_checks_is_an_error(self):
        with self.assertRaises(factory.ConfigError):
            factory.load_config(write(self.tmp, "version: 1\n"))

    def test_unknown_key_is_an_error(self):
        with self.assertRaises(factory.ConfigError):
            factory.load_config(write(self.tmp, MINIMAL + "auto_merge: true\n"))

    def test_unknown_agent_is_an_error(self):
        with self.assertRaises(factory.ConfigError):
            factory.load_config(write(self.tmp, MINIMAL + "agent: codex\n"))

    def test_grok_is_an_allowed_agent(self):
        cfg = factory.load_config(write(self.tmp, MINIMAL + "agent: grok\nmodel: grok-4.7\n"))
        self.assertEqual(cfg["agent"], "grok")
        self.assertEqual(cfg["model"], "grok-4.7")

    def test_time_limit_is_bounded(self):
        with self.assertRaises(factory.ConfigError):
            factory.load_config(write(self.tmp, MINIMAL + "max_minutes: 500\n"))

    def test_unknown_role_is_an_error(self):
        with self.assertRaises(factory.ConfigError):
            factory.load_config(write(self.tmp, MINIMAL + "trigger_roles: [owner]\n"))

    def test_example_configs_are_valid(self):
        for path in (ROOT / "templates/app/factory.yaml", ROOT.parent / "the-selector/factory.yaml"):
            if path.exists():
                factory.load_config(path)


class TrustTests(unittest.TestCase):
    cfg = {"trigger_roles": ["admin", "write"], "trusted_bots": ["linear[bot]"]}

    def test_writer_is_trusted(self):
        self.assertTrue(factory.is_trusted("hrvoje", "User", "write", self.cfg))

    def test_reader_is_not_trusted(self):
        self.assertFalse(factory.is_trusted("someone", "User", "read", self.cfg))

    def test_unknown_person_is_not_trusted(self):
        self.assertFalse(factory.is_trusted("someone", "User", "", self.cfg))

    def test_listed_bot_is_trusted(self):
        self.assertTrue(factory.is_trusted("linear[bot]", "Bot", "", self.cfg))

    def test_other_bot_is_not_trusted(self):
        self.assertFalse(factory.is_trusted("evil[bot]", "Bot", "write", self.cfg))


class StatusTests(unittest.TestCase):
    ok = dict(checks_passed=True, commits=2, agent_status="done", sensitive_hits=[], lessons_touched=False)

    def test_all_good_is_done(self):
        self.assertEqual(factory.decide_status(**self.ok)[0], "done")

    def test_no_commits_is_stuck(self):
        self.assertEqual(factory.decide_status(**{**self.ok, "commits": 0})[0], "stuck")

    def test_failed_checks_is_stuck_even_if_agent_says_done(self):
        self.assertEqual(factory.decide_status(**{**self.ok, "checks_passed": False})[0], "stuck")

    def test_agent_stuck_is_stuck(self):
        self.assertEqual(factory.decide_status(**{**self.ok, "agent_status": "stuck"})[0], "stuck")

    def test_missing_status_file_is_stuck(self):
        self.assertEqual(factory.decide_status(**{**self.ok, "agent_status": "missing"})[0], "stuck")

    def test_sensitive_paths_need_a_human(self):
        status, reason = factory.decide_status(**{**self.ok, "sensitive_hits": ["src/hooks.server.ts"]})
        self.assertEqual(status, "needs-human")
        self.assertIn("src/hooks.server.ts", reason)

    def test_editing_lessons_is_stuck(self):
        self.assertEqual(factory.decide_status(**{**self.ok, "lessons_touched": True})[0], "stuck")

    def test_editing_ci_is_stuck(self):
        status = factory.decide_status(**self.ok, protected_hits=[".github/workflows/ci.yml"])[0]
        self.assertEqual(status, "stuck")

    def test_review_verdict_fails_closed(self):
        self.assertEqual(factory.read_verdict("Looks fine.\nVERDICT: approve\n"), "approve")
        self.assertEqual(factory.read_verdict("VERDICT: changes\n"), "changes")
        self.assertEqual(factory.read_verdict("no verdict here\n"), "changes")
        self.assertEqual(factory.read_verdict("VERDICT: approve\nVERDICT: changes\n"), "changes")
        missing = Path(tempfile.mkdtemp()) / "missing-review.md"
        r = subprocess.run([sys.executable, str(ROOT / "scripts/factory.py"), "verdict", "--file", str(missing)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("review verdict: failed", r.stdout)

    def test_sensitive_matching(self):
        hits = factory.touched_sensitive(
            ["src/lib/server/auth/session.ts", "src/lib/utils.ts", ".github/workflows/ci.yml"],
            ["src/lib/server/auth/**", ".github/*"])
        self.assertEqual(hits, [".github/workflows/ci.yml", "src/lib/server/auth/session.ts"])


class EndToEndTests(unittest.TestCase):
    """Runs the script against a real git repository, as the sandbox job does."""

    def run_cli(self, *args, cwd):
        return subprocess.run([sys.executable, str(ROOT / "scripts/factory.py"), *args],
                              cwd=cwd, capture_output=True, text=True)

    def test_finalize_and_prompt(self):
        repo = Path(tempfile.mkdtemp())
        run_dir = repo.parent / (repo.name + "-run")
        run_dir.mkdir()
        git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
        git("init", "-q"); git("config", "user.email", "t@t"); git("config", "user.name", "t")
        (repo / "factory.yaml").write_text(MINIMAL + "sensitive_paths: [auth/**]\n")
        git("add", "."); git("commit", "-qm", "base")
        base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()

        (repo / "auth").mkdir(); (repo / "auth" / "x.ts").write_text("x")
        git("add", "."); git("commit", "-qm", "change")
        (run_dir / "status.txt").write_text("done\n")
        r = self.run_cli("finalize", "--path", "factory.yaml", "--base", base,
                         "--run-dir", str(run_dir), "--checks-exit", "0", cwd=repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        summary = json.loads((run_dir / "summary.json").read_text())
        self.assertEqual(summary["status"], "needs-human")
        self.assertEqual(summary["commits"], 1)

        issue = run_dir / "issue.json"
        issue.write_text(json.dumps({"number": 7, "title": "Add tests", "body": "Cover search"}))
        out = run_dir / "prompt.md"
        r = self.run_cli("prompt", "--path", "factory.yaml", "--issue", str(issue),
                         "--template", str(ROOT / "prompts/run.md"), "--run-dir", "/tmp/run",
                         "--out", str(out), cwd=repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        text = out.read_text()
        self.assertIn("issue #7", text)
        self.assertIn("Cover search", text)
        self.assertNotIn("{{", text)

        (repo / "factory.yaml").write_text(MINIMAL + "agent: grok\nmodel: grok-4.7\n")
        playbook = run_dir / "bug-fix.md"
        playbook.write_text("### Bug fix\nReproduce it yourself.\n")
        r = self.run_cli("prompt", "--path", "factory.yaml", "--issue", str(issue),
                         "--template", str(ROOT / "prompts/run.md"), "--run-dir", "/tmp/run",
                         "--out", str(out), "--playbook-file", str(playbook), cwd=repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        grok_text = out.read_text()
        self.assertIn("Reproduce it yourself.", grok_text)
        self.assertIn("issue #7", grok_text)
        self.assertFalse(grok_text.startswith("/pstack:poteto-mode"))

    def test_bad_config_exits_2(self):
        repo = Path(tempfile.mkdtemp())
        (repo / "factory.yaml").write_text("version: 1\n")
        r = self.run_cli("config", "--path", "factory.yaml", cwd=repo)
        self.assertEqual(r.returncode, 2)
        self.assertIn("::error::", r.stdout)


if __name__ == "__main__":
    unittest.main()
