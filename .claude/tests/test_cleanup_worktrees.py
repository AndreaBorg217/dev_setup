"""Tests for the SessionEnd hook that removes clean linked worktrees."""

import json
import os
import subprocess
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "cleanup-worktrees.py"

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, env=GIT_ENV
    )


def make_repo_with_worktree(tmp_path: Path) -> tuple[Path, Path]:
    """Create a main repo with 1 commit and a sibling worktree outside it."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "commit", "-q", "--allow-empty", "-m", "init")

    worktree = tmp_path / "repo-ticket-1"
    git(repo, "worktree", "add", "-q", str(worktree))
    return repo, worktree


def run_hook(cwd: Path) -> subprocess.CompletedProcess:
    payload = json.dumps({"hook_event_name": "SessionEnd", "cwd": str(cwd)})
    return subprocess.run(
        ["python3", str(HOOK)], input=payload, capture_output=True, text=True
    )


def test_removes_clean_sibling_worktree(tmp_path: Path) -> None:
    """A worktree with no changes and no unique commits is removed, wherever it lives."""
    repo, worktree = make_repo_with_worktree(tmp_path)

    result = run_hook(repo)

    assert result.returncode == 0
    assert not worktree.exists()


def test_keeps_worktree_with_untracked_file(tmp_path: Path) -> None:
    """Uncommitted work must never be lost."""
    repo, worktree = make_repo_with_worktree(tmp_path)
    (worktree / "notes.txt").write_text("work in progress")

    result = run_hook(repo)

    assert result.returncode == 0
    assert worktree.exists()
    assert "uncommitted changes" in result.stderr


def test_keeps_worktree_with_unique_commit(tmp_path: Path) -> None:
    """A commit that is not on the main HEAD or a remote must never be lost."""
    _, worktree = make_repo_with_worktree(tmp_path)
    git(worktree, "commit", "-q", "--allow-empty", "-m", "unpushed")

    result = run_hook(worktree)

    assert result.returncode == 0
    assert worktree.exists()
    assert "unique commits" in result.stderr


def test_removes_worktree_whose_upstream_is_gone(tmp_path: Path) -> None:
    """A squash-merged branch has unique commits but its remote branch was deleted."""
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    repo, worktree = make_repo_with_worktree(tmp_path)
    git(repo, "remote", "add", "origin", str(remote))
    git(worktree, "commit", "-q", "--allow-empty", "-m", "squashed on merge")
    git(worktree, "push", "-q", "-u", "origin", "HEAD")
    git(repo, "push", "-q", "origin", "--delete", "repo-ticket-1")
    git(repo, "fetch", "-q", "--prune", "origin")

    result = run_hook(repo)

    assert result.returncode == 0
    assert not worktree.exists()


def test_not_a_git_repo_is_silent(tmp_path: Path) -> None:
    """A session outside git must end without errors or output."""
    result = run_hook(tmp_path)

    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr == ""
