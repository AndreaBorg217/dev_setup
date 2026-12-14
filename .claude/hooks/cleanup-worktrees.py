#!/usr/bin/env python3
"""SessionEnd hook: remove clean linked worktrees of the session's repository.

A worktree is clean when it has no uncommitted or untracked files and its HEAD
is reachable from the main worktree HEAD or from a remote-tracking ref, or its
branch's upstream is gone (deleted after a squash merge). Other
worktrees stay, with 1 stderr line each. Branches are never deleted.
"""

import json
import os
import subprocess
import sys
from pathlib import Path


def load_input() -> dict:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def git(cwd: Path | str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True
    )


def main() -> int:
    start = load_input().get("cwd") or os.getcwd()
    common_dir = git(start, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common_dir.returncode != 0:
        return 0
    main_root = Path(common_dir.stdout.strip()).parent

    # The first porcelain block is the main worktree; the rest are linked worktrees.
    listing = git(main_root, "worktree", "list", "--porcelain").stdout
    blocks = [block.splitlines() for block in listing.strip().split("\n\n")]
    main_head = git(main_root, "rev-parse", "HEAD").stdout.strip()

    for lines in blocks[1:]:
        path = lines[0].removeprefix("worktree ")
        flags = {line.split(" ")[0] for line in lines}

        skip_flags = flags & {"bare", "locked", "prunable"}
        if skip_flags:
            print(f"kept {path}: {', '.join(sorted(skip_flags))}", file=sys.stderr)
            continue

        if git(path, "status", "--porcelain").stdout:
            print(f"kept {path}: uncommitted changes", file=sys.stderr)
            continue

        head = git(path, "rev-parse", "HEAD").stdout.strip()
        on_main = (
            git(main_root, "merge-base", "--is-ancestor", head, main_head).returncode
            == 0
        )
        on_remote = (
            git(main_root, "branch", "-r", "--contains", head).stdout.strip() != ""
        )
        # Squash merges leave HEAD unreachable; a deleted upstream marks the branch as merged.
        branch_ref = ""
        for line in lines:
            if line.startswith("branch "):
                branch_ref = line.removeprefix("branch ")
        upstream_gone = False
        if branch_ref:
            track = git(
                main_root, "for-each-ref", "--format=%(upstream:track)", branch_ref
            )
            upstream_gone = track.stdout.strip() == "[gone]"

        if not on_main and not on_remote and not upstream_gone:
            print(f"kept {path}: unique commits", file=sys.stderr)
            continue

        removed = git(main_root, "worktree", "remove", path)
        if removed.returncode != 0:
            print(f"kept {path}: {removed.stderr.strip()}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
