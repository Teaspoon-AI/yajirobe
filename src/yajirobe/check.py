"""The gate: compare the working tree's profile with the base commit's."""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from . import gitbase
from .config import Config
from .measure import Function, ParseError, measure_source
from .profile import band_of, share_over

EPSILON = 1e-12
SKIP_DIRS = frozenset({"__pycache__", "node_modules", "venv", "build", "dist"})


@dataclass(frozen=True)
class Snapshot:
    """Every function measured in one version of the code."""

    functions: tuple[Function, ...]
    errors: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Gate:
    """One weighting at one band limit: the share above it, then and now."""

    weighting: str
    limit: int
    share: float
    base: float | None
    target: float | None
    ratchet_failed: bool
    target_failed: bool
    over_target: bool = False

    @property
    def failed(self) -> bool:
        return self.ratchet_failed or self.target_failed


@dataclass(frozen=True)
class Culprit:
    """A function that moved into a longer band, or arrived above the first."""

    function: Function
    was: int | None
    band: int


@dataclass(frozen=True)
class Result:
    config: Config
    head: Snapshot
    base_commit: str | None
    gates: tuple[Gate, ...]
    culprits: tuple[Culprit, ...]
    notices: tuple[str, ...] = field(default=())

    @property
    def passed(self) -> bool:
        return not any(gate.failed for gate in self.gates)


def take_snapshot(sources: Iterable[tuple[str, bytes]], count: str) -> Snapshot:
    """Measure every (path, content) pair; files that do not parse are skipped."""
    functions: list[Function] = []
    errors: list[tuple[str, str]] = []
    for path, data in sources:
        try:
            functions.extend(measure_source(data, path, count))
        except ParseError as exc:
            errors.append((path, str(exc)))
    return Snapshot(tuple(functions), tuple(errors))


def working_tree(config: Config) -> list[tuple[str, bytes]]:
    """(path, content) for every selected Python file under the root."""
    root = config.root
    names = gitbase.working_tree_names(root) if gitbase.in_repo(root) else _walk(root)
    return [
        (name, (root / name).read_bytes())
        for name in names
        if config.selects(name) and (root / name).is_file()
    ]


def _walk(root: Path) -> list[str]:
    found = []
    for directory, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        rel = Path(directory).relative_to(root)
        found += [(rel / f).as_posix() for f in files if f.endswith(".py")]
    return sorted(found)


def run_check(config: Config, base_ref: str | None = None, ratchet: bool = True) -> Result:
    """Measure the working tree and judge it against the base and the targets."""
    head = take_snapshot(working_tree(config), config.count)
    commit, notices = _base_commit(config, base_ref, ratchet)
    base = None
    if commit is not None:
        sources = gitbase.base_sources(config.root, commit, config.selects)
        base = take_snapshot(sources, config.count)
    gates = evaluate_gates(config, head, base, limits=not ratchet)
    culprits = find_culprits(config.bands, head, base)
    return Result(config, head, commit, gates, culprits, notices)


def _base_commit(config: Config, base_ref: str | None, ratchet: bool) -> tuple[str | None, tuple[str, ...]]:
    if not ratchet:
        return None, ("ratchet off: targets act as limits",)
    skipped = "ratchet skipped, targets reported only"
    if not gitbase.in_repo(config.root):
        return None, (f"not a git repository: {skipped}",)
    ref = base_ref or config.base
    if ref and set(ref) == {"0"}:
        # CI's "previous commit" on the first push of a branch (github.event.before).
        return None, (f"base is the all-zero commit (a new branch): {skipped}",)
    commit = gitbase.resolve_base(config.root, ref)
    if commit is None:
        tried = ", ".join(gitbase.DEFAULT_REFS)
        return None, (f"no base branch found (tried {tried}): {skipped}",)
    return commit, ()


def evaluate_gates(config: Config, head: Snapshot, base: Snapshot | None, limits: bool = False) -> tuple[Gate, ...]:
    """One gate per weighting and band limit. *limits*: unmet targets fail even with no base."""
    return tuple(
        _gate(config, weighting, limit, (head, base), limits)
        for weighting in config.weights
        for limit in config.bands
    )


def _gate(
    config: Config, weighting: str, limit: int, snapshots: tuple[Snapshot, Snapshot | None], limits: bool
) -> Gate:
    head, base = snapshots
    share = share_over(head.functions, limit, weighting)
    was = None if base is None else share_over(base.functions, limit, weighting)
    target = config.targets.get((weighting, limit))
    over = target is not None and share > target + EPSILON
    ratchet_failed = was is not None and share > was + config.tolerance + EPSILON
    target_failed = over and _target_binds(was, target, limits)
    return Gate(weighting, limit, share, was, target, ratchet_failed, target_failed, over)


def _target_binds(was: float | None, target: float | None, limits: bool) -> bool:
    """Whether exceeding *target* fails: once it was met at the base, or always as a limit."""
    if was is None or target is None:
        return limits
    return was <= target + EPSILON


def find_culprits(bands: tuple[int, ...], head: Snapshot, base: Snapshot | None) -> tuple[Culprit, ...]:
    """Functions that are now in a longer band than at the base, longest first."""
    if base is None:
        return ()
    before = {(f.path, f.qualname): f.length for f in base.functions}
    found = [c for f in head.functions if (c := _culprit(f, before, bands)) is not None]
    return tuple(sorted(found, key=lambda c: (-c.function.length, c.function.path, c.function.line)))


def _culprit(function: Function, before: dict[tuple[str, str], int], bands: tuple[int, ...]) -> Culprit | None:
    now = band_of(function.length, bands)
    was = before.get((function.path, function.qualname))
    if now > (0 if was is None else band_of(was, bands)):
        return Culprit(function, was, now)
    return None
