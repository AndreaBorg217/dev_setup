#!/usr/bin/env python3
"""Check the ASD-STE100 descriptive sentence limit in a Claude Stop hook."""

import json
import re
import sys

WORD = re.compile(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*")
SENTENCE = re.compile(r"(?<=[.!?])\s+")
LINK = re.compile(r"\[([^]]+)\]\([^)]+\)")
INLINE_CODE = re.compile(r"`[^`]+`")
URL = re.compile(r"https?://\S+")


def prose_blocks(message):
    in_code_block = False
    lines = []
    for line in message.splitlines():
        if line.lstrip().startswith("```"):
            if lines:
                yield " ".join(lines)
                lines = []
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if line.startswith("    ") or line.lstrip().startswith((">", "|")):
            if lines:
                yield " ".join(lines)
                lines = []
            continue
        if not line.strip() or line.lstrip().startswith("#"):
            if lines:
                yield " ".join(lines)
                lines = []
            continue
        if re.match(r"\s*(?:[-*+] |\d+[.)] )", line) and lines:
            yield " ".join(lines)
            lines = []
        prose = LINK.sub(r"\1", line)
        prose = INLINE_CODE.sub("TERM", prose)
        prose = URL.sub("URL", prose)
        lines.append(prose)
    if lines:
        yield " ".join(lines)


def long_sentence(message):
    for block in prose_blocks(message):
        for sentence in SENTENCE.split(block):
            word_count = len(WORD.findall(sentence))
            if word_count > 25:
                return word_count
    return None


def main():
    payload = json.load(sys.stdin)
    if payload.get("stop_hook_active"):
        return 0
    result = long_sentence(payload.get("last_assistant_message", ""))
    if result is None:
        return 0
    reason = (
        f"ASD-STE100: A sentence has {result} words; descriptive text allows 25. "
        "Split the sentence without changing facts."
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
