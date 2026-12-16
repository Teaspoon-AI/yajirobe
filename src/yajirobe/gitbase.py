"""The git side: find the base commit and read its Python sources."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

DEFAULT_REFS = ("origin/HEAD", "origin/main", "origin/master", "main", "master")


class GitError(Exception):
    """A git command failed, or git is missing."""


def run_git(root: Path, *args: str, stdin: bytes | None = None) -> bytes:
    try:
        proc = subprocess.run(["git", *args], cwd=root, input=stdin, capture_output=True)
    except FileNotFoundError as exc:
        raise GitError("git is not installed") from exc
    if proc.returncode:
        message = proc.stderr.decode(errors="replace").strip()
        raise GitError(message or f"git {args[0]} failed")
    return proc.stdout


def in_repo(root: Path) -> bool:
    try:
        return run_git(root, "rev-parse", "--is-inside-work-tree").strip() == b"true"
    except GitError:
        return False


def resolve_base(root: Path, ref: str | None) -> str | None:
    """The merge-base of *ref* (or the first default branch found) and HEAD.

    None when no ref was given and none of the default branches exists.
    """
    if _commit(root, "HEAD") is None:
        return None
    for candidate in (ref,) if ref else DEFAULT_REFS:
        commit = _commit(root, candidate)
        if commit is not None:
            return _merge_base(root, commit, candidate)
    if ref:
        raise GitError(f"base {ref!r} is not a commit in this repository")
    return None


def _commit(root: Path, ref: str) -> str | None:
    try:
        return run_git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").decode().strip()
    except GitError:
        return None


def _merge_base(root: Path, commit: str, ref: str) -> str:
    try:
        return run_git(root, "merge-base", commit, "HEAD").decode().strip()
    except GitError as exc:
        raise GitError(
            f"no common ancestor of {ref} and HEAD; a shallow clone needs more"
            " history (actions/checkout: fetch-depth: 0)"
        ) from exc


def working_tree_names(root: Path) -> list[str]:
    """Python files git would track under *root*: tracked, or untracked and not ignored."""
    out = run_git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.py")
    return sorted({os.fsdecode(name) for name in out.split(b"\0") if name})


def base_sources(root: Path, commit: str, selects: Callable[[str], bool]) -> list[tuple[str, bytes]]:
    """(path, content) for every selected file under *root* at *commit*."""
    names = [name for name in _tree_names(root, commit) if selects(name)]
    return list(zip(names, _blobs(root, commit, names), strict=True))


def _tree_names(root: Path, commit: str) -> list[str]:
    out = run_git(root, "ls-tree", "-r", "-z", "--name-only", commit, "--", ".")
    return [os.fsdecode(name) for name in out.split(b"\0") if name]


def _blobs(root: Path, commit: str, names: list[str]) -> list[bytes]:
    if not names:
        return []
    prefix = run_git(root, "rev-parse", "--show-prefix").decode().strip()
    request = "".join(f"{commit}:{prefix}{name}\n" for name in names).encode()
    return parse_batch(run_git(root, "cat-file", "--batch", stdin=request))


def parse_batch(data: bytes) -> list[bytes]:
    """Split ``git cat-file --batch`` output into contents; a missing object reads as b""."""
    blobs, pos = [], 0
    while pos < len(data):
        end = data.index(b"\n", pos)
        header = data[pos:end].split()
        if header[-1] == b"missing":
            blobs.append(b"")
            pos = end + 1
            continue
        size = int(header[2])
        blobs.append(data[end + 1:end + 1 + size])
        pos = end + 1 + size + 1
    return blobs
