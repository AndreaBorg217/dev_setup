#!/usr/bin/env python3
"""Deny a new `git commit` when every staged file was already changed on this branch."""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

# Shell punctuation becomes a space so a word is found as a token wherever the shell could run it.
SHELL_PUNCTUATION = str.maketrans({char: " " for char in ";&|()$`<>\"'\n"})
FIXUP_OPTIONS = ("--amend", "--fixup", "--squash")
SHORT_SHA_LENGTH = 10


def load_input() -> dict[str, Any]:
    try:
        value = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def git(cwd: str, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()


def without_quoted_text(command: str) -> str:
    """Blank out quoted spans so an option named in a commit message does not count as a flag."""
    characters = []
    quote = ""
    for character in command:
        if quote:
            if character == quote:
                quote = ""
            continue
        if character in "\"'":
            quote = character
            characters.append(" ")
            continue
        characters.append(character)
    return "".join(characters)


def is_fixup_exempt(command: str) -> bool:
    for token in without_quoted_text(command).translate(SHELL_PUNCTUATION).split():
        if token.startswith(FIXUP_OPTIONS):
            return True
    return False


def fixup_advice(cwd: str) -> str:
    """Return the deny reason, or an empty string when a new commit is fine."""
    default_ref = git(cwd, "symbolic-ref", "refs/remotes/origin/HEAD")
    default_branch = default_ref.removeprefix("refs/remotes/origin/")
    if git(cwd, "rev-parse", "--abbrev-ref", "HEAD") == default_branch:
        return ""

    base = git(cwd, "merge-base", default_ref, "HEAD")
    branch_commits = git(cwd, "rev-list", f"{base}..HEAD").split()
    staged_files = set(git(cwd, "diff", "--cached", "--name-only").splitlines())
    if not branch_commits or not staged_files:
        return ""

    changed_files: set[str] = set()
    newest_sha = ""
    for sha in branch_commits:
        commit_files = set(
            git(cwd, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).splitlines()
        )
        if not newest_sha and commit_files & staged_files:
            newest_sha = sha
        changed_files |= commit_files

    if not staged_files <= changed_files:
        return ""

    return (
        f"Fix the existing commit: git commit --fixup={newest_sha[:SHORT_SHA_LENGTH]}, "
        f"then GIT_SEQUENCE_EDITOR=: git rebase -i --autosquash {base[:SHORT_SHA_LENGTH]}."
    )


def main() -> int:
    data = load_input()
    tool_input = data.get("tool_input")
    command = tool_input.get("command", "") if isinstance(tool_input, dict) else ""
    tokens = command.translate(SHELL_PUNCTUATION).split()
    if "git" not in tokens or "commit" not in tokens or is_fixup_exempt(command):
        return 0

    try:
        reason = fixup_advice(data.get("cwd") or ".")
    except (subprocess.CalledProcessError, OSError):
        return 0

    if reason:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": reason,
                    }
                }
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
