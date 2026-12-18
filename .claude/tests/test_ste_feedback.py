import importlib.util
import io
import json
import subprocess
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / "hooks" / "ste-feedback.py"
SPEC = importlib.util.spec_from_file_location("ste_feedback", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
ste = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ste)

BANNED_PHRASES = (
    "Certainly",
    "Great question",
    "I hope this helps",
    "It's worth noting",
    "Let me explain",
    "Here's the thing",
    "leverage",
    "robust",
    "pursuant to",
)

REPO_ROOT = Path(__file__).parents[2]


def commit_subjects() -> list[str]:
    """Real prose: one subject line per commit of this repository."""
    log = subprocess.run(
        ["git", "log", "--format=%s", "-n", "200"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    subjects = []
    for line in log.splitlines():
        has_sentence_end = any(mark in line for mark in (". ", "? ", "! "))
        if line.strip() and not has_sentence_end and "—" not in line:
            subjects.append(line.strip())
    return subjects


SUBJECTS = commit_subjects()
SHORT_SUBJECTS = [subject for subject in SUBJECTS if len(subject.split()) <= 12]


class SteFeedbackTests(unittest.TestCase):
    def run_hook(self, payload):
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(payload))), redirect_stdout(
            output
        ):
            self.assertEqual(0, ste.main())
        rendered = output.getvalue().strip()
        return json.loads(rendered) if rendered else None

    def test_real_history_is_available(self):
        self.assertGreaterEqual(len(SHORT_SUBJECTS), 10)

    def test_clean_real_commit_subjects_print_nothing(self):
        """A clean reply must produce no output, so the user never notices the hook."""
        for subject in SHORT_SUBJECTS[:20]:
            with self.subTest(subject=subject):
                self.assertIsNone(
                    self.run_hook({"last_assistant_message": subject + "."})
                )

    def test_sentence_over_25_words_is_reported_with_its_number(self):
        short = SHORT_SUBJECTS[0]
        long_sentence = " ".join(SHORT_SUBJECTS[1:5])
        self.assertGreater(len(long_sentence.split()), 25)
        reply = f"{short}. {long_sentence}."
        self.assertIn(
            f"sentence 2 has {len(long_sentence.split())} words",
            ste.check(reply)[0],
        )

    def test_sentence_of_exactly_25_words_is_clean(self):
        words = " ".join(["word"] * 25)
        self.assertEqual([], ste.check(words + "."))

    def test_em_dash_is_reported(self):
        reply = f"{SHORT_SUBJECTS[0]} — {SHORT_SUBJECTS[1]}."
        self.assertIn("em dash used", ste.check(reply))

    def test_reply_over_50_words_is_reported_and_50_is_clean(self):
        sentences = [
            " ".join(["word"] * 10) + "." for _ in range(5)
        ]
        self.assertEqual([], ste.check(" ".join(sentences)))
        sentences.append("One more.")
        self.assertIn("reply is 52 words (cap 50)", ste.check(" ".join(sentences)))

    def test_each_banned_phrase_is_reported(self):
        for phrase in BANNED_PHRASES:
            with self.subTest(phrase=phrase):
                reply = f"{phrase.upper()} {SHORT_SUBJECTS[0]}."
                self.assertIn(f"banned phrase '{phrase}'", ste.check(reply))

    def test_banned_phrase_inside_a_longer_word_is_not_reported(self):
        reply = f"Unrobust {SHORT_SUBJECTS[0]}."
        self.assertNotIn("banned phrase 'robust'", ste.check(reply))

    def test_code_table_url_and_quote_are_not_checked(self):
        """Synthetic reply: every non-prose part carries a breach that must be ignored."""
        long_run = " ".join(["word"] * 60)
        reply = "\n".join(
            [
                SHORT_SUBJECTS[0] + ".",
                "```",
                long_run + " — leverage",
                "```",
                f"Run `{long_run} — robust` now.",
                f"| {long_run} — robust | b |",
                f"> {long_run} — Certainly",
                f"See https://example.com/{'a' * 40}—robust/path.",
            ]
        )
        self.assertEqual([], ste.check(reply))

    def test_at_most_three_breaches_in_one_line(self):
        reply = (
            "Certainly leverage robust — "
            + " ".join(["word"] * 60)
            + "."
        )
        result = self.run_hook({"last_assistant_message": reply})
        assert result is not None
        context = result["hookSpecificOutput"]["additionalContext"]
        self.assertTrue(context.startswith("STE: "))
        self.assertNotIn("\n", context)
        self.assertEqual(3, context.count(";") + 1)

    def test_output_only_carries_additional_context_and_never_blocks(self):
        reply = f"Certainly {SHORT_SUBJECTS[0]}."
        result = self.run_hook({"last_assistant_message": reply})
        assert result is not None
        self.assertEqual({"hookSpecificOutput"}, set(result))
        self.assertEqual("Stop", result["hookSpecificOutput"]["hookEventName"])
        self.assertNotIn("decision", result)

    def test_bad_input_prints_nothing_and_exits_zero(self):
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO("not json")), redirect_stdout(output):
            self.assertEqual(0, ste.main())
        self.assertEqual("", output.getvalue())
        self.assertIsNone(self.run_hook({}))
        self.assertIsNone(self.run_hook({"last_assistant_message": None}))


if __name__ == "__main__":
    unittest.main()
