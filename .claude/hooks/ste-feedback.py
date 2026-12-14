#!/usr/bin/env python3
"""Give ASD-STE100 feedback on the last reply as context for the next turn.

Runs as an async Stop hook. It never blocks and prints nothing for a clean reply.
"""

from __future__ import annotations

import json
import re
import sys
from typing import Any


MAX_SENTENCE_WORDS = 25
MAX_REPLY_WORDS = 50
MAX_BREACHES = 3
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

FENCED_CODE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
URL = re.compile(r"https?://\S+")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def load_input() -> dict[str, Any]:
    try:
        value = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def prose_lines(reply: str) -> list[str]:
    text = FENCED_CODE.sub("", reply)
    text = INLINE_CODE.sub("", text)
    text = URL.sub("", text)
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("|", ">")):
            continue
        lines.append(stripped)
    return lines


def check(reply: str) -> list[str]:
    lines = prose_lines(reply)
    text = "\n".join(lines)
    breaches = []

    # Sentence length: report the first sentence over the limit.
    sentence_number = 0
    for line in lines:
        for sentence in SENTENCE_END.split(line):
            sentence_number += 1
            word_count = len(sentence.split())
            if word_count > MAX_SENTENCE_WORDS and not any(
                breach.startswith("sentence") for breach in breaches
            ):
                breaches.append(f"sentence {sentence_number} has {word_count} words")

    if "—" in text:
        breaches.append("em dash used")

    reply_words = len(text.split())
    if reply_words > MAX_REPLY_WORDS:
        breaches.append(f"reply is {reply_words} words (cap {MAX_REPLY_WORDS})")

    for phrase in BANNED_PHRASES:
        if re.search(rf"\b{re.escape(phrase)}", text, re.IGNORECASE):
            breaches.append(f"banned phrase '{phrase}'")

    return breaches[:MAX_BREACHES]


def main() -> int:
    reply = load_input().get("last_assistant_message")
    if not isinstance(reply, str):
        return 0

    breaches = check(reply)
    if not breaches:
        return 0

    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "Stop",
                    "additionalContext": "STE: " + "; ".join(breaches) + ".",
                }
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
