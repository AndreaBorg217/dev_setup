import json
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "hooks" / "check-bash-read"


class CheckBashReadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        Path(self.tmp.name, "big").write_text("line\n" * 400)
        Path(self.tmp.name, "small").write_text("line\n" * 3)

    def decision(self, command: str) -> str:
        completed = subprocess.run(
            ["/bin/bash", str(SCRIPT)],
            input=json.dumps({"tool_input": {"command": command}}),
            capture_output=True,
            text=True,
            cwd=self.tmp.name,
            check=True,
        )
        if not completed.stdout.strip():
            return "allow"
        return json.loads(completed.stdout)["hookSpecificOutput"]["permissionDecision"]

    def test_large_file_read_is_denied_wherever_the_command_word_sits(self):
        """Regression: the old `^(cat|head|...) ` anchor let these shapes read a large file."""
        for command in (
            "cat big",
            " cat big",
            "FOO=1 cat big",
            "cd x && cat big",
            "echo $(cat big)",
            "(cat -n big)",
            "head -100 big",
            "echo a; tail big",
            "cat 'big'",
        ):
            with self.subTest(command=command):
                self.assertEqual("deny", self.decision(command))

    def test_small_or_piped_or_redirected_reads_are_allowed(self):
        """Pipes and redirects are targeted reads by design; a small file is cheap."""
        for command in ("cat small", "cat big | grep line", "cat big > out", "ls big"):
            with self.subTest(command=command):
                self.assertEqual("allow", self.decision(command))

    def test_unscoped_search_is_denied_wherever_the_command_word_sits(self):
        """Regression: the old anchor missed `$(rg x)`, `xargs find` and `(find .)`."""
        for command in (
            "find .",
            "rg x",
            "$(rg x)",
            "xargs find",
            "(find .)",
            "cd d && find . -name x",
            "grep -rn foo .",
            "grep --recursive foo .",
            "FOO=1 grep -R foo .",
        ):
            with self.subTest(command=command):
                self.assertEqual("deny", self.decision(command))

    def test_scoped_or_non_recursive_search_is_allowed(self):
        for command in (
            "find . -maxdepth 2",
            "grep -r foo -m 3 .",
            "grep --max-count=5 -r foo .",
            "grep foo file.txt",
            "ls -la",
        ):
            with self.subTest(command=command):
                self.assertEqual("allow", self.decision(command))


if __name__ == "__main__":
    unittest.main()
