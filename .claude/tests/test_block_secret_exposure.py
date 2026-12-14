import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "block-secret-exposure.py"
SPEC = importlib.util.spec_from_file_location("block_secret_exposure", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)

TEMPFILE_PREAMBLE = (
    "TMPFILE=$(mktemp /tmp/sops_XXXXXX); "
    "trap 'rm -f \"$TMPFILE\"' EXIT INT TERM; "
    'sops -d secrets/app.enc.yaml > "$TMPFILE"; '
)


class SopsTempfileTests(unittest.TestCase):
    def reason(self, command: str) -> str:
        return guard.check_bash(command, "/tmp")

    def test_decrypt_to_tempfile_and_print_with_python_is_denied(self):
        """Recorded shape: the temp file is decrypted safely, then a print leaks the line."""
        command = (
            TEMPFILE_PREAMBLE
            + "python3 -c \"print(repr(open('$TMPFILE').readline()))\""
        )
        self.assertNotEqual("", self.reason(command))

    def test_decrypt_to_tempfile_and_cat_is_denied(self):
        command = TEMPFILE_PREAMBLE + 'cat "$TMPFILE"'
        self.assertNotEqual("", self.reason(command))

    def test_decrypt_to_tempfile_and_list_key_names_stays_allowed(self):
        """The documented key-name inspection must keep working."""
        command = (
            TEMPFILE_PREAMBLE
            + "grep -E '^\\s+[A-Za-z0-9_.-]+:' \"$TMPFILE\" | sed 's/:.*/:/'; "
            + 'rm -f "$TMPFILE"; trap - EXIT INT TERM'
        )
        self.assertEqual("", self.reason(command))

    def test_decrypt_piped_straight_into_kubectl_stays_allowed(self):
        command = "sops -d secrets/app.enc.yaml | kubectl apply -f -"
        self.assertEqual("", self.reason(command))


if __name__ == "__main__":
    unittest.main()
