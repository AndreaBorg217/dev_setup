import importlib.util
import io
import json
import subprocess
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / "hooks" / "warn-secret-output.py"
SPEC = importlib.util.spec_from_file_location("warn_secret_output", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
warn = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(warn)

REPO_ROOT = Path(__file__).parents[2]

# Synthetic, clearly fake values. The Airflow token is 44 base64-like characters.
FAKE_TOKEN = "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVowMTIzNDU2"
FAKE_CONNECTION = "postgres://svc_user:Zx9fake-pw@db.example.internal:5432/app"


def real_git_log() -> str:
    """Real tool output: the last 200 commit subjects of this repository."""
    return subprocess.run(
        ["git", "log", "--format=%s", "-n", "200"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


class WarnSecretOutputTests(unittest.TestCase):
    def run_hook(self, tool_response):
        output = io.StringIO()
        payload = {"tool_name": "Bash", "tool_response": tool_response}
        with patch("sys.stdin", io.StringIO(json.dumps(payload))), redirect_stdout(output):
            self.assertEqual(0, warn.main())
        rendered = output.getvalue().strip()
        return json.loads(rendered) if rendered else None

    def context(self, tool_response) -> str:
        result = self.run_hook(tool_response)
        assert result is not None
        self.assertEqual({"hookSpecificOutput"}, set(result))
        self.assertEqual("PostToolUse", result["hookSpecificOutput"]["hookEventName"])
        return result["hookSpecificOutput"]["additionalContext"]

    def test_clean_real_git_log_prints_nothing(self):
        self.assertIsNone(self.run_hook({"stdout": real_git_log(), "stderr": ""}))

    def test_airflow_connection_token_is_reported_without_the_value(self):
        for output in (
            f"AIRFLOW__CONN_DB={FAKE_TOKEN}",
            f'{{"AIRFLOW_CONN_DB": "{FAKE_TOKEN}"}}',
        ):
            with self.subTest(output=output):
                context = self.context({"stdout": output})
                self.assertIn("Secret-like value in the last tool output", context)
                self.assertIn(f"{len(FAKE_TOKEN)} chars", context)
                self.assertNotIn(FAKE_TOKEN, context)
                self.assertNotIn("\n", context)

    def test_airflow_value_under_forty_characters_is_clean(self):
        self.assertIsNone(self.run_hook({"stdout": "AIRFLOW__CONN_DB=short"}))
        self.assertIsNone(self.run_hook({"stdout": f"AIRFLOW__CONN_DB={FAKE_TOKEN[:39]}"}))
        self.assertIn("40 chars", self.context({"stdout": f"AIRFLOW__CONN_DB={FAKE_TOKEN[:40]}"}))

    def test_six_character_password_is_reported(self):
        context = self.context("postgres://svc_user:abcdef@db.example.internal/app")
        self.assertIn("6 chars", context)

    def test_connection_string_password_is_reported_without_the_value(self):
        context = self.context(f"connecting to {FAKE_CONNECTION}")
        self.assertIn("connection string", context)
        self.assertIn(f"{len('Zx9fake-pw')} chars", context)
        self.assertNotIn("Zx9fake-pw", context)

    def test_later_match_is_found_after_an_earlier_non_match(self):
        """A short Airflow value or a credential-free URL first must not hide a later secret."""
        self.assertIn(
            f"{len(FAKE_TOKEN)} chars",
            self.context(f"AIRFLOW_CONN_A=short AIRFLOW_CONN_B={FAKE_TOKEN}"),
        )
        self.assertIn(
            "6 chars",
            self.context("see https://gitlab.example.com/x and postgres://u:abcdef@db.example/app"),
        )

    def test_password_under_six_characters_is_clean(self):
        self.assertIsNone(self.run_hook("postgres://svc_user:abcde@db.example.internal/app"))

    def test_url_without_password_is_clean(self):
        self.assertIsNone(self.run_hook("git clone https://gitlab.example.com/group/repo.git"))

    def test_response_shapes_without_text_print_nothing(self):
        for response in (None, {}, 5, []):
            with self.subTest(response=response):
                self.assertIsNone(self.run_hook(response))

    def test_bad_input_prints_nothing_and_exits_zero(self):
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO("not json")), redirect_stdout(output):
            self.assertEqual(0, warn.main())
        self.assertEqual("", output.getvalue())


if __name__ == "__main__":
    unittest.main()
