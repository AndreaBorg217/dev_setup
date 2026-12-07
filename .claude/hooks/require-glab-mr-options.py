#!/usr/bin/env python3
"""Deny `glab mr create` without an assignee and squash, and GitLab tag creation without a message."""

from __future__ import annotations

import json
import re
import sys

MR_CREATE = re.compile(r"\bglab\s+mr\s+(?:create|new)\b")
ASSIGNEE_FLAG = re.compile(r"(?:^|\s)(?:-a|--assignee)(?:[=\s]|$)")
SQUASH_FLAG = re.compile(r"(?:^|\s)--squash-before-merge(?!=false)(?:[=\s]|$)")
# Flag-like text inside a quoted title or description must not satisfy the check.
QUOTED_STRING = re.compile(r"\"[^\"]*\"|'[^']*'")

# `glab api` sends POST when it has fields, so a field or an explicit POST on the tags endpoint
# creates a tag. Without `message=` GitLab creates a lightweight tag (no annotation).
TAG_API = re.compile(r"\bglab\s+api\b.*repository/tags\b")
FIELD_FLAG = re.compile(r"(?:^|\s)(?:-f|-F|--field|--raw-field)(?:[=\s]|$)")
POST_METHOD = re.compile(r"(?:-X|--method)[=\s]+[\"']?POST\b", re.IGNORECASE)
OTHER_METHOD = re.compile(r"(?:-X|--method)[=\s]+[\"']?(?:GET|PUT|PATCH|DELETE)\b", re.IGNORECASE)
MESSAGE_FIELD = re.compile(r"(?:-f|-F|--field|--raw-field)[=\s]+[\"']?message=[^\s\"']")


def mr_create_missing(unquoted: str) -> list[str]:
    if not MR_CREATE.search(unquoted):
        return []

    missing = []
    if not ASSIGNEE_FLAG.search(unquoted):
        missing.append("--assignee <username>")
    if not SQUASH_FLAG.search(unquoted):
        missing.append("--squash-before-merge")
    return missing


def creates_tag_without_message(command: str, unquoted: str) -> bool:
    if not TAG_API.search(command):
        return False
    if OTHER_METHOD.search(unquoted):
        return False

    creates = POST_METHOD.search(unquoted) or FIELD_FLAG.search(unquoted)
    if not creates:
        return False
    return not MESSAGE_FIELD.search(command)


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
    unquoted = QUOTED_STRING.sub('""', command)

    missing = mr_create_missing(unquoted)
    if missing:
        deny(
            f"GLAB_MR_OPTIONS_REQUIRED: `glab mr create` must pass {' and '.join(missing)} "
            "(per the glab skill). Infer the assignee with `glab api user`."
        )
        return 0

    if creates_tag_without_message(command, unquoted):
        deny(
            "GLAB_TAG_MESSAGE_REQUIRED: a GitLab tag must be annotated. Pass "
            "`-f \"message=<TICKET>: <what the release ships>\"` on the `repository/tags` "
            "POST (per the glab skill)."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
