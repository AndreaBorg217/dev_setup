#!/usr/bin/env python3
"""Lint a file after Edit/Write/MultiEdit and send failures back to the model."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

MAX_OUTPUT_LINES = 40
YAMLLINT_CONFIG_NAMES = (".yamllint", ".yamllint.yaml", ".yamllint.yml")


def load_input() -> dict[str, Any]:
    try:
        value = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def yamllint_command(file_path: Path) -> list[str]:
    """Use the repo config when it exists, otherwise the relaxed default."""
    toplevel = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=file_path.parent,
        capture_output=True,
        text=True,
    ).stdout.strip()
    repo_root = Path(toplevel) if toplevel else file_path.parent
    for config_name in YAMLLINT_CONFIG_NAMES:
        if (repo_root / config_name).exists():
            return ["yamllint", str(file_path)]
    return ["yamllint", "-d", "relaxed", str(file_path)]


def check_commands(file_path: Path) -> list[list[str]]:
    target = str(file_path)
    match file_path.suffix:
        case ".py":
            return [["ruff", "check", target], ["ruff", "format", "--check", target]]
        case ".sh" | ".bash":
            return [["shellcheck", target]]
        case ".yaml" | ".yml":
            return [yamllint_command(file_path)]
        case ".go":
            return [["gofmt", "-l", target]]
        case _:
            return []


def main() -> int:
    data = load_input()
    tool_input = data.get("tool_input")
    file_name = tool_input.get("file_path", "") if isinstance(tool_input, dict) else ""
    if not file_name:
        return 0

    file_path = Path(file_name)
    failures: list[str] = []
    for command in check_commands(file_path):
        result = subprocess.run(
            command, cwd=file_path.parent, capture_output=True, text=True
        )
        output = (result.stdout + result.stderr).strip()
        # gofmt -l exits 0 and lists unformatted files, so any output is a failure.
        if result.returncode == 0 and not (command[0] == "gofmt" and output):
            continue
        lines = output.splitlines()[:MAX_OUTPUT_LINES]
        failures.append(f"{' '.join(command)}: " + "\n".join(lines))

    if failures:
        print(json.dumps({"decision": "block", "reason": "\n".join(failures)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
