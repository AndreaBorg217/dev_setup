#!/usr/bin/env python3
"""Deny git-mutating Bash commands, and edits made on an unverified feature
branch, until the `git` skill has been invoked. Also deny the first Bash call
to a CLI that has a matching skill (CLI_SKILLS) until that skill is invoked."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

MARKER_ROOT = Path.home() / ".claude" / "skill-markers"

# See require-coding-skill.py: a subagent's own Skill(git) call can lag
# slightly behind the PreToolUse hook firing for its very next tool call.
# Retry briefly before concluding the skill was never invoked.
_RETRY_ATTEMPTS = 5
_RETRY_DELAY_SECONDS = 0.2


def _safe_id(raw: str) -> str:
    return "".join(char if char.isascii() and (char.isalnum() or char in "_-") else "_" for char in raw)


def _marker_present(session_id: str, agent_id: str, skill: str = "git") -> bool:
    if not session_id:
        return False
    return (MARKER_ROOT / _safe_id(session_id) / _safe_id(agent_id) / skill).exists()

# CLI run in Bash -> skill that must be invoked before its first use.
CLI_SKILLS = {
    "kubectl": "kubernetes",
    "aws": "aws",
    "docker": "docker",
    "argocd": "argocd",
    "glab": "glab",
    "op": "1password-cli",
}
# Shell punctuation becomes a space so a CLI name is found as a token wherever the shell could
# run it. No quote stripping: mispaired quotes in a heredoc can swallow a whole command.
SHELL_PUNCTUATION = str.maketrans({char: " " for char in ";&|()$`<>\"'\n"})

# `git` plus any of these tokens counts as a git mutation. False positives are accepted.
GIT_MUTATING_SUBCOMMANDS = {
    "commit", "push", "merge", "rebase", "reset", "tag", "cherry-pick", "pull", "restore", "clean",
}
# Subcommand token -> flag or subcommand tokens that make it mutating.
GIT_MUTATING_WITH = {
    "branch": {"-d", "-D"},
    "checkout": {"-b"},
    "switch": {"-c", "-C"},
    "stash": {"pop", "drop"},
}


def is_git_mutating(tokens: list[str]) -> bool:
    if "git" not in tokens:
        return False
    if GIT_MUTATING_SUBCOMMANDS & set(tokens):
        return True
    for subcommand, markers in GIT_MUTATING_WITH.items():
        if subcommand in tokens and markers & set(tokens):
            return True
    return False


BASE_BRANCHES = {"main", "master", "prod", "production"}


def load_input() -> dict[str, Any]:
    try:
        value = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def _skill_invoked_now(transcript_path: str, expected: str) -> bool:
    try:
        with open(transcript_path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if '"name":"Skill"' not in line and '"name": "Skill"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                blocks = entry.get("message", {}).get("content") or []
                for block in blocks:
                    if not isinstance(block, dict) or block.get("name") != "Skill":
                        continue
                    skill = str((block.get("input") or {}).get("skill") or "")
                    if skill == expected or skill.endswith(f":{expected}"):
                        return True
    except OSError:
        return False
    return False


def skill_invoked(transcript_path: str, skill: str = "git") -> bool:
    for attempt in range(_RETRY_ATTEMPTS):
        if _skill_invoked_now(transcript_path, skill):
            return True
        if attempt < _RETRY_ATTEMPTS - 1:
            time.sleep(_RETRY_DELAY_SECONDS)
    return False


def current_branch(directory: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", directory, "branch", "--show-current"],
            check=False,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    branch = result.stdout.strip()
    return branch or None


def remote_default_branches(directory: str) -> set[str]:
    try:
        result = subprocess.run(
            [
                "git",
                "-C",
                directory,
                "for-each-ref",
                "--format=%(symref:short)",
                "refs/remotes",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return set()
    branches = set()
    for ref in result.stdout.splitlines():
        if "/" in ref:
            branches.add(ref.split("/", 1)[1].lower())
    return branches


def on_unverified_feature_branch(file_path: str) -> str | None:
    """Return the branch name if file_path sits on a non-baseline branch."""
    directory = file_path if os.path.isdir(file_path) else os.path.dirname(file_path)
    if not directory:
        return None
    branch = current_branch(directory)
    if not branch:
        return None
    known_bases = BASE_BRANCHES | remote_default_branches(directory)
    if branch.lower() in known_bases:
        return None
    return branch


def emit_deny(reason: str) -> None:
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
    payload = load_input()
    tool_name = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    transcript_path = payload.get("transcript_path")
    session_id = str(payload.get("session_id") or "")
    agent_id_raw = payload.get("agent_id")
    agent_id = str(agent_id_raw) if agent_id_raw else "main"

    if tool_name == "Bash":
        command = str(tool_input.get("command") or "")

        tokens = command.translate(SHELL_PUNCTUATION).split()
        missing_cli_skills = []
        for token in tokens:
            if token not in CLI_SKILLS:
                continue
            skill = CLI_SKILLS[token]
            if skill in missing_cli_skills:
                continue
            if _marker_present(session_id, agent_id, skill):
                continue
            if agent_id_raw is None and transcript_path and skill_invoked(str(transcript_path), skill):
                continue
            missing_cli_skills.append(skill)
        if missing_cli_skills:
            names = ", ".join(f"`{skill}`" for skill in missing_cli_skills)
            emit_deny(
                f"CLI_SKILL_REQUIRED: invoke the {names} skill via the Skill tool "
                "before the first Bash command that runs its CLI."
            )
            return 0

        if not is_git_mutating(tokens):
            return 0
        if _marker_present(session_id, agent_id):
            return 0
        if agent_id_raw is None and transcript_path and skill_invoked(str(transcript_path)):
            return 0
        emit_deny(
            "GIT_SKILL_REQUIRED: invoke the `git` skill via the Skill tool "
            "before running a git-mutating command (per rules/interaction.md)."
        )
        return 0

    if tool_name in {"Edit", "Write", "MultiEdit"}:
        file_path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if not file_path:
            return 0
        if _marker_present(session_id, agent_id):
            return 0
        if agent_id_raw is None and transcript_path and skill_invoked(str(transcript_path)):
            return 0
        branch = on_unverified_feature_branch(str(file_path))
        if not branch:
            return 0
        emit_deny(
            f"GIT_SKILL_REQUIRED: current branch '{branch}' is not a recognized "
            "default/production branch. Invoke the `git` skill via the Skill tool "
            "to confirm the baseline and get explicit user approval to edit on "
            "this feature branch before writing to a tracked file (per "
            "rules/interaction.md and the branch-baseline advisory)."
        )
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
