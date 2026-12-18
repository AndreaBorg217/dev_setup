#!/usr/bin/env python3
"""Deny `glab mr create` without an assignee and squash, and GitLab tag creation without a message."""

from __future__ import annotations

import json
import sys

# Shell punctuation becomes a space so a flag is found as a token wherever the shell could run it.
# No quote parsing: mispaired quotes in a heredoc can swallow a whole command.
SHELL_PUNCTUATION = str.maketrans({char: " " for char in ";&|()$`<>\"'\n"})

# `glab api` sends POST when it has fields, so a field or an explicit POST on the tags endpoint
# creates a tag. Without `message=` GitLab creates a lightweight tag (no annotation).
FIELD_FLAGS = {"-f", "-F", "--field", "--raw-field"}
METHOD_FLAGS = {"-X", "--method"}


def mr_create_missing(command: str) -> list[str]:
    if "glab mr create" not in command and "glab mr new" not in command:
        return []

    missing = []
    if "--assignee" not in command and " -a " not in command:
        missing.append("--assignee <username>")
    if "--squash-before-merge" not in command or "--squash-before-merge=false" in command:
        missing.append("--squash-before-merge")
    return missing


def creates_tag_without_message(command: str) -> bool:
    if "glab api" not in command or "repository/tags" not in command:
        return False

    tokens = command.translate(SHELL_PUNCTUATION).split()
    methods = set()
    has_field = False
    has_message = False
    for index, token in enumerate(tokens):
        following = tokens[index + 1] if index + 1 < len(tokens) else ""
        if token in METHOD_FLAGS:
            methods.add(following.upper())
        if token.startswith("--method="):
            methods.add(token.removeprefix("--method=").upper())
        if token in FIELD_FLAGS:
            has_field = True
            if following.startswith("message=") and following != "message=":
                has_message = True
        if token.startswith(("--field=", "--raw-field=")):
            has_field = True
            if token.partition("=")[2].startswith("message=") and not token.endswith("message="):
                has_message = True

    if methods - {"POST"}:
        return False
    if "POST" not in methods and not has_field:
        return False
    return not has_message


def deny(reason: str) -> None:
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


def main() -> int:
    payload = json.load(sys.stdin)
    command = str((payload.get("tool_input") or {}).get("command") or "")

    missing = mr_create_missing(command)
    if missing:
        deny(
            f"GLAB_MR_OPTIONS_REQUIRED: `glab mr create` must pass {' and '.join(missing)} "
            "(per the glab skill). Infer the assignee with `glab api user`."
        )
        return 0

    if creates_tag_without_message(command):
        deny(
            "GLAB_TAG_MESSAGE_REQUIRED: a GitLab tag must be annotated. Pass "
            "`-f \"message=<TICKET>: <what the release ships>\"` on the `repository/tags` "
            "POST (per the glab skill)."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
