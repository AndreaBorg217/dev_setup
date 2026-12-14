import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / "hooks" / "lint-after-edit.py"
SPEC = importlib.util.spec_from_file_location("lint_after_edit", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
lint = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lint)


class LintAfterEditTests(unittest.TestCase):
    def run_hook(self, directory: Path, name: str, content: str):
        file_path = directory / name
        file_path.write_text(content)
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(file_path)}}
        output = io.StringIO()
        with (
            patch("sys.stdin", io.StringIO(json.dumps(payload))),
            redirect_stdout(output),
        ):
            self.assertEqual(0, lint.main())
        rendered = output.getvalue().strip()
        return json.loads(rendered) if rendered else None

    def test_lint_failures_block_and_clean_files_stay_silent(self):
        """The model must see every linter failure, and clean or unsupported files must stay silent."""
        cases = [
            ("clean python", "ok.py", "x = 1\n", None),
            ("python lint error", "lint.py", "import os\n", "ruff check"),
            ("python bad formatting only", "fmt.py", "x=1\n", "ruff format --check"),
            ("shell warning", "warn.sh", "#!/bin/sh\necho $1\n", "shellcheck"),
            ("valid yaml, relaxed mode", "ok.yaml", "key: value\n", None),
            ("unformatted go", "main.go", "package main\nfunc main(){}\n", "gofmt -l"),
            ("markdown is not linted", "notes.md", "#  bad   markdown\n", None),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for label, name, content, expected_command in cases:
                with self.subTest(label):
                    result = self.run_hook(Path(tmp), name, content)
                    if expected_command is None:
                        self.assertIsNone(result)
                        continue
                    assert result is not None
                    self.assertEqual("block", result["decision"])
                    self.assertIn(expected_command, result["reason"])
                    self.assertLessEqual(len(result["reason"].splitlines()), 41)


if __name__ == "__main__":
    unittest.main()
