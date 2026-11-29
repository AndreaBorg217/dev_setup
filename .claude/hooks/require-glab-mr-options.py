#!/usr/bin/env python3
"""Deny `glab mr create` unless it sets an assignee and squashes commits on merge."""

from __future__ import annotations

import json
import re
import sys

MR_CREATE = re.compile(r"\bglab\s+mr\s+(?:create|new)\b")
ASSIGNEE_FLAG = re.compile(r"(?:^|\s)(?:-a|--assignee)(?:[=\s]|$)")
SQUASH_FLAG = re.compile(r"(?:^|\s)--squash-before-merge(?!=false)(?:[=\s]|$)")
# Flag-like text inside a quoted title or description must not satisfy the check.
QUOTED_STRING = re.compile(r"\"[^\"]*\"|'[^']*'")


def main() -> int:
    payload = json.load(sys.stdin)
    command = str((payload.get("tool_input") or {}).get("command") or "")
    unquoted = QUOTED_STRING.sub('""', command)

    if not MR_CREATE.search(unquoted):
        return 0

    missing = []
    if not ASSIGNEE_FLAG.search(unquoted):
        missing.append("--assignee <username>")
    if not SQUASH_FLAG.search(unquoted):
        missing.append("--squash-before-merge")
    if not missing:
        return 0

    reason = (
        f"GLAB_MR_OPTIONS_REQUIRED: `glab mr create` must pass {' and '.join(missing)} "
        "(per the glab skill). Infer the assignee with `glab api user`."
    )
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
    raise SystemExit(main())
