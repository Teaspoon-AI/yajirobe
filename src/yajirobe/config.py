"""Settings, read from yajirobe.toml, .yajirobe.toml or [tool.yajirobe] in pyproject.toml."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib  # type: ignore[import-not-found, unused-ignore]

from .measure import COUNT_MODES
from .paths import matches_any
from .profile import WEIGHTINGS

CONFIG_NAMES = ("yajirobe.toml", ".yajirobe.toml", "pyproject.toml")
DEFAULT_BANDS = (15, 30, 60)
DEFAULT_EXCLUDE = ("tests", "test", "test_*.py", "*_test.py", "conftest.py")
DEFAULT_TOLERANCE = 0.001
KNOWN_KEYS = frozenset({
    "bands", "count", "weights", "targets", "tolerance", "base",
    "include", "exclude", "extend-exclude",
})


class ConfigError(Exception):
    """A setting is missing, unknown or has a wrong value."""


@dataclass(frozen=True)
class Config:
    root: Path
    source: Path | None = None
    bands: tuple[int, ...] = DEFAULT_BANDS
    count: str = "code"
    weights: tuple[str, ...] = WEIGHTINGS
    targets: dict[tuple[str, int], float] = field(default_factory=dict)
    tolerance: float = DEFAULT_TOLERANCE
    base: str | None = None
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = DEFAULT_EXCLUDE

    def selects(self, path: str) -> bool:
        """Whether the "/"-separated *path*, relative to the root, is measured."""
        if not path.endswith(".py"):
            return False
        if self.include and not matches_any(path, self.include):
            return False
        return not matches_any(path, self.exclude)


def load_config(start: Path, explicit: Path | None = None) -> Config:
    """Read the settings that apply in *start*, or those in *explicit*."""
    path = explicit.resolve() if explicit else find_config(start.resolve())
    if path is None:
        return Config(root=start.resolve())
    return from_table(read_table(path) or {}, path)


def find_config(start: Path) -> Path | None:
    """The nearest settings file at or above *start*."""
    for directory in (start, *start.parents):
        for name in CONFIG_NAMES:
            candidate = directory / name
            if candidate.is_file() and read_table(candidate, required=False) is not None:
                return candidate
    return None


def read_table(path: Path, required: bool = True) -> dict[str, Any] | None:
    try:
        data: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    if path.name != "pyproject.toml":
        return data
    table: dict[str, Any] | None = data.get("tool", {}).get("yajirobe")
    if table is None and required:
        raise ConfigError(f"{path}: no [tool.yajirobe] table")
    return table


def from_table(table: dict[str, Any], path: Path) -> Config:
    """Build a Config from a settings table read from *path*."""
    unknown = sorted(set(table) - KNOWN_KEYS)
    if unknown:
        raise ConfigError(f"{path}: unknown setting(s): {', '.join(unknown)}")
    bands = _bands(table.get("bands", list(DEFAULT_BANDS)))
    weights = _weights(table.get("weights", list(WEIGHTINGS)))
    return Config(
        root=path.parent,
        source=path,
        bands=bands,
        count=_choice(table.get("count", "code"), COUNT_MODES, "count"),
        weights=weights,
        targets=_targets(table.get("targets", {}), bands, weights),
        tolerance=_fraction(table.get("tolerance", DEFAULT_TOLERANCE), "tolerance"),
        base=_optional_str(table.get("base"), "base"),
        include=_strings(table.get("include", []), "include"),
        exclude=_exclude(table),
    )


def _bands(value: Any) -> tuple[int, ...]:
    ok = isinstance(value, list) and value and all(_is_int(v) and v > 0 for v in value)
    if not ok or sorted(set(value)) != value:
        raise ConfigError("bands must be a non-empty list of increasing positive integers")
    return tuple(value)


def _weights(value: Any) -> tuple[str, ...]:
    names = _strings(value, "weights")
    if not names or any(n not in WEIGHTINGS for n in names):
        raise ConfigError(f"weights must list one or both of: {', '.join(WEIGHTINGS)}")
    return tuple(dict.fromkeys(names))


def _targets(value: Any, bands: tuple[int, ...], weights: tuple[str, ...]) -> dict[tuple[str, int], float]:
    if not isinstance(value, dict):
        raise ConfigError("targets must be a table, e.g. [targets.lines]")
    targets = {}
    for weighting, limits in value.items():
        if weighting not in weights:
            raise ConfigError(f"targets.{weighting}: not one of the weights {list(weights)}")
        targets.update(_target_limits(weighting, limits, bands))
    return targets


def _target_limits(weighting: str, limits: Any, bands: tuple[int, ...]) -> dict[tuple[str, int], float]:
    if not isinstance(limits, dict):
        raise ConfigError(f"targets.{weighting} must be a table of band limit = share")
    out = {}
    for key, share in limits.items():
        if not key.isdigit() or int(key) not in bands:
            raise ConfigError(f"targets.{weighting}.{key}: not one of the bands {list(bands)}")
        out[(weighting, int(key))] = _fraction(share, f"targets.{weighting}.{key}")
    return out


def _exclude(table: dict[str, Any]) -> tuple[str, ...]:
    base = _strings(table.get("exclude", list(DEFAULT_EXCLUDE)), "exclude")
    return base + _strings(table.get("extend-exclude", []), "extend-exclude")


def _fraction(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ConfigError(f"{name} must be a share between 0 and 1, e.g. 0.25 for 25%")
    return float(value)


def _choice(value: Any, choices: tuple[str, ...], name: str) -> str:
    if not isinstance(value, str) or value not in choices:
        raise ConfigError(f"{name} must be one of: {', '.join(choices)}")
    return value


def _optional_str(value: Any, name: str) -> str | None:
    if value is not None and not isinstance(value, str):
        raise ConfigError(f"{name} must be a string")
    return value


def _strings(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{name} must be a list of strings")
    return tuple(value)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
