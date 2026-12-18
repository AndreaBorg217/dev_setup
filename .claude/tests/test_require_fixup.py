import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / "hooks" / "require-fixup.py"
SPEC = importlib.util.spec_from_file_location("require_fixup", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
fixup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fixup)


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        [
            "git",
            "-c", "user.name=Test",
            "-c", "user.email=test@example.com",
            "-c", "commit.gpgsign=false",
            *args,
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


class RequireFixupTests(unittest.TestCase):
    def setUp(self):
        """Synthetic repo: origin/master holds base.txt; branch feature holds a.txt and b.txt commits."""
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        origin = root / "origin.git"
        self.work = root / "work"
        git(root, "init", "--bare", "-b", "master", str(origin))
        git(root, "clone", str(origin), str(self.work))
        (self.work / "base.txt").write_text("base\n")
        git(self.work, "add", "base.txt")
        git(self.work, "commit", "-m", "base")
        git(self.work, "push", "origin", "HEAD:master")
        git(self.work, "remote", "set-head", "origin", "master")
        git(self.work, "checkout", "-b", "feature")
        (self.work / "a.txt").write_text("a\n")
        git(self.work, "add", "a.txt")
        git(self.work, "commit", "-m", "add a")
        self.sha_a = git(self.work, "rev-parse", "HEAD")
        (self.work / "b.txt").write_text("b\n")
        git(self.work, "add", "b.txt")
        git(self.work, "commit", "-m", "add b")
        self.sha_b = git(self.work, "rev-parse", "HEAD")
        self.base = git(self.work, "rev-parse", "origin/master")

    def stage(self, name: str):
        (self.work / name).write_text("changed " + name + "\n")
        git(self.work, "add", name)

    def run_hook(self, command: str, cwd: Path | None = None):
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "cwd": str(cwd or self.work),
        }
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(payload))), redirect_stdout(output):
            self.assertEqual(0, fixup.main())
        rendered = output.getvalue().strip()
        return json.loads(rendered) if rendered else None

    def reason(self, result) -> str:
        assert result is not None
        self.assertEqual("deny", result["hookSpecificOutput"]["permissionDecision"])
        return result["hookSpecificOutput"]["permissionDecisionReason"]

    def test_staged_file_already_changed_on_branch_is_denied_with_newest_sha(self):
        """A new commit for a file the branch already changed must become a fixup."""
        self.stage("a.txt")
        reason = self.reason(self.run_hook("git commit -m 'tweak a'"))
        self.assertIn(f"--fixup={self.sha_a[:10]}", reason)
        self.assertIn("GIT_SEQUENCE_EDITOR=: git rebase -i --autosquash " + self.base[:10], reason)
        self.assertNotIn("\n", reason)

    def test_newest_commit_touching_the_files_is_chosen(self):
        self.stage("a.txt")
        self.stage("b.txt")
        reason = self.reason(self.run_hook("git commit -m 'tweak both'"))
        self.assertIn(f"--fixup={self.sha_b[:10]}", reason)

    def test_staged_file_new_to_the_branch_is_allowed(self):
        self.stage("a.txt")
        self.stage("c.txt")
        self.assertIsNone(self.run_hook("git commit -m 'new file'"))

    def test_amend_fixup_and_squash_are_allowed(self):
        self.stage("a.txt")
        for command in (
            "git commit --amend --no-edit",
            f"git commit --fixup={self.sha_a}",
            f"git commit --squash={self.sha_a}",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.run_hook(command))

    def test_option_named_only_inside_the_message_does_not_exempt(self):
        """Regression: a quoted `--amend` in the message must not count as the flag."""
        self.stage("a.txt")
        for command in (
            "git commit -m 'explain --amend and --fixup'",
            'git commit -m "msg --squash"',
            "cd x && git commit -m y",
            "echo ok\ngit -C . commit -m y",
        ):
            with self.subTest(command=command):
                self.assertIn("--fixup=", self.reason(self.run_hook(command)))

    def test_other_commands_are_allowed(self):
        self.stage("a.txt")
        self.assertIsNone(self.run_hook("git status"))

    def test_default_branch_is_allowed(self):
        git(self.work, "checkout", "master")
        self.stage("base.txt")
        self.assertIsNone(self.run_hook("git commit -m 'edit base'"))

    def test_default_branch_with_unpushed_commits_is_allowed(self):
        """Unpushed commits on master are not a feature branch: no fixup demand."""
        git(self.work, "checkout", "master")
        (self.work / "x.txt").write_text("x\n")
        git(self.work, "add", "x.txt")
        git(self.work, "commit", "-m", "local x")
        self.stage("x.txt")
        self.assertIsNone(self.run_hook("git commit -m 'edit x'"))

    def test_git_error_is_allowed_silently(self):
        """No repository means no origin/HEAD: the hook must stay silent."""
        with tempfile.TemporaryDirectory() as empty:
            self.assertIsNone(self.run_hook("git commit -m x", cwd=Path(empty)))

    def test_nothing_staged_is_allowed(self):
        self.assertIsNone(self.run_hook("git commit -m x"))


if __name__ == "__main__":
    unittest.main()
