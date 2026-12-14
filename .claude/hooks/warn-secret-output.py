#!/usr/bin/env python3
"""Warn the model, next turn, when a tool output holds a secret-like value.

Runs as an async PostToolUse hook. It prints nothing for clean output and never
prints the value itself.
"""

from __future__ import annotations

import json
import re
import sys
from typing import Any


AIRFLOW_CONNECTION = re.compile(r"\bAIRFLOW_?_?CONN\w*\W{1,6}([A-Za-z0-9+/=]{40,})")
CONNECTION_STRING = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s:/@]+:([^\s@/]{6,})@")


def load_input() -> dict[str, Any]:
    try:
        value = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def find_secret(output_text: str) -> tuple[str, int] | None:
    match = AIRFLOW_CONNECTION.search(output_text)
    if match:
        return "Airflow connection value", len(match.group(1))

    match = CONNECTION_STRING.search(output_text)
    if match:
        return "connection string", len(match.group(1))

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
