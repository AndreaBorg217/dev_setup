#!/usr/bin/env python3
"""Warn the model, next turn, when a tool output holds a secret-like value.

Runs as an async PostToolUse hook. It prints nothing for clean output and never
prints the value itself.
"""

from __future__ import annotations

import json
import sys
from typing import Any


MIN_AIRFLOW_VALUE_LENGTH = 40
MIN_PASSWORD_LENGTH = 6
BASE64_CHARACTERS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=")


def load_input() -> dict[str, Any]:
    try:
        value = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def airflow_value_length(output_text: str) -> int:
    """Length of the base64-like value after an AIRFLOW_CONN name, or 0 when it is too short."""
    for marker in ("AIRFLOW_CONN", "AIRFLOW__CONN"):
        start = output_text.find(marker)
        while start != -1:
            position = start + len(marker)
            while position < len(output_text) and (output_text[position].isalnum() or output_text[position] == "_"):
                position += 1

            separator_start = position
            while position < len(output_text) and not (output_text[position].isalnum() or output_text[position] == "_"):
                position += 1
            separator_length = position - separator_start

            value_start = position
            while position < len(output_text) and output_text[position] in BASE64_CHARACTERS:
                position += 1
            if 1 <= separator_length <= 6 and position - value_start >= MIN_AIRFLOW_VALUE_LENGTH:
                return position - value_start
            start = output_text.find(marker, start + 1)
    return 0


def connection_password_length(output_text: str) -> int:
    """Length of the password in `scheme://user:password@host`, or 0 when it is too short."""
    start = output_text.find("://")
    while start != -1:
        authority = output_text[start + 3 :]
        for stop in (" ", "\t", "\n", "\r", "/"):
            authority = authority.split(stop, 1)[0]
        userinfo, at_sign, _host = authority.partition("@")
        user, colon, password = userinfo.partition(":")
        if at_sign and colon and user and len(password) >= MIN_PASSWORD_LENGTH:
            return len(password)
        start = output_text.find("://", start + 1)
    return 0


def find_secret(output_text: str) -> tuple[str, int] | None:
    length = airflow_value_length(output_text)
    if length:
        return "Airflow connection value", length

    length = connection_password_length(output_text)
    if length:
        return "connection string", length

    return None


def main() -> int:
    tool_response = load_input().get("tool_response")
    if not tool_response:
        return 0

    output_text = tool_response if isinstance(tool_response, str) else json.dumps(tool_response)
    secret = find_secret(output_text)
    if secret is None:
        return 0

    secret_type, length = secret
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": (
                        f"Secret-like value in the last tool output ({secret_type}, "
                        f"{length} chars). Do not repeat or reuse it."
                    ),
                }
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
