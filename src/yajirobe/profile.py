"""How a codebase's functions spread over length bands."""

from __future__ import annotations

from collections.abc import Sequence

from .measure import Function

WEIGHTINGS = ("lines", "functions")


def band_of(length: int, bands: Sequence[int]) -> int:
    """The band *length* falls in: 0 is at most the first limit."""
    return sum(1 for limit in bands if length > limit)


def band_labels(bands: Sequence[int]) -> list[str]:
    """Labels such as "<= 15", "16-30", "31-60", "> 60"."""
    labels = [f"<= {bands[0]}"]
    labels += [f"{lo + 1}-{hi}" for lo, hi in zip(bands, bands[1:], strict=False)]
    return labels + [f"> {bands[-1]}"]


def weight(function: Function, weighting: str) -> int:
    """A function's weight: its own code lines, or 1 per function."""
    return function.own if weighting == "lines" else 1


def share_over(functions: Sequence[Function], limit: int, weighting: str) -> float:
    """Share (0-1) of the total weight held by functions longer than *limit*."""
    total = sum(weight(f, weighting) for f in functions)
    over = sum(weight(f, weighting) for f in functions if f.length > limit)
    return over / total if total else 0.0


def band_shares(functions: Sequence[Function], bands: Sequence[int], weighting: str) -> list[float]:
    """Share (0-1) of the total weight in each band, shortest band first."""
    sums = [0] * (len(bands) + 1)
    for f in functions:
        sums[band_of(f.length, bands)] += weight(f, weighting)
    total = sum(sums)
    return [s / total if total else 0.0 for s in sums]
