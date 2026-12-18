#!/usr/bin/env python3
"""Give ASD-STE100 feedback on the last reply as context for the next turn.

Runs as an async Stop hook. It never blocks and prints nothing for a clean reply.
"""

from __future__ import annotations

import json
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


def load_input() -> dict[str, Any]:
    try:
        value = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def remove_between(text: str, delimiter: str) -> str:
    """Drop every span between a pair of delimiters; an unpaired trailing delimiter keeps its text."""
    parts = text.split(delimiter)
    kept = parts[0::2]
    if len(parts) % 2 == 0:
        kept.append(parts[-1])
    return "".join(kept)


def remove_urls(line: str) -> str:
    words = []
    for word in line.split():
        starts = [word.find(scheme) for scheme in ("http://", "https://") if scheme in word]
        if starts:
            word = word[: min(starts)]
        if word:
            words.append(word)
    return " ".join(words)


def split_sentences(line: str) -> list[str]:
    sentences = []
    current: list[str] = []
    for word in line.split():
        current.append(word)
        if word[-1] in ".!?":
            sentences.append(" ".join(current))
            current = []
    if current:
        sentences.append(" ".join(current))
    return sentences


def contains_phrase(text: str, phrase: str) -> bool:
    """Case-insensitive match that must not start inside a longer word."""
    lowered_text = text.lower()
    lowered_phrase = phrase.lower()
    start = lowered_text.find(lowered_phrase)
    while start != -1:
        before = lowered_text[start - 1] if start > 0 else ""
        if not (before.isalnum() or before == "_"):
            return True
        start = lowered_text.find(lowered_phrase, start + 1)
    return False


def prose_lines(reply: str) -> list[str]:
    text = remove_between(reply, "```")
    lines = []
    for line in text.splitlines():
        stripped = remove_urls(remove_between(line, "`")).strip()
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
        for sentence in split_sentences(line):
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
        if contains_phrase(text, phrase):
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
