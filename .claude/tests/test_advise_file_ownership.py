import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).parents[1] / "hooks" / "advise-file-ownership-continuity.py"
SPEC = importlib.util.spec_from_file_location("advise_file_ownership", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
ownership = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ownership)


def tool_use_line(name: str, prompt: str) -> str:
    block = {"type": "tool_use", "name": name, "input": {"prompt": prompt}}
    return json.dumps({"message": {"content": [block]}})


class FileOwnershipTests(unittest.TestCase):
    def asks(self, transcript_lines: list[str], file_path: str) -> bool:
        with tempfile.TemporaryDirectory() as directory:
            transcript = Path(directory) / "transcript.jsonl"
            transcript.write_text("\n".join(transcript_lines) + "\n")
            payload = {
                "tool_name": "Edit",
                "tool_input": {"file_path": file_path},
                "transcript_path": str(transcript),
            }
            output = io.StringIO()
            with (
                patch("sys.stdin", io.StringIO(json.dumps(payload))),
                redirect_stdout(output),
            ):
                self.assertEqual(0, ownership.main())
        return "FILE_OWNERSHIP_CONTINUITY" in output.getvalue()

    def test_edit_asks_only_when_an_agent_call_names_the_file(self):
        """The ask needs an Agent tool_use that names the basename; other tools and files do not count."""
        cases = {
            "agent names file": ([tool_use_line("Agent", "edit hooks/foo.py")], True),
            "agent after noise": (
                ["not json", tool_use_line("Agent", "fix foo.py")],
                True,
            ),
            "other tool names file": ([tool_use_line("Read", "foo.py")], False),
            "agent names other file": ([tool_use_line("Agent", "edit bar.py")], False),
        }
        for label, (lines, expected) in cases.items():
            with self.subTest(label=label):
                self.assertEqual(expected, self.asks(lines, "/repo/hooks/foo.py"))


if __name__ == "__main__":
    unittest.main()
