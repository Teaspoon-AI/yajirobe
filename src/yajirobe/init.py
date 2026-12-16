"""``yajirobe init``: write settings whose targets sit just below today's shares."""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path

from .config import Config, ConfigError, read_table
from .measure import Function
from .profile import share_over
from .report import pct

HEADER = """\
# yajirobe settings, written by `yajirobe init` from the code as it was then.
# Each target sits just below that day's share. A target above the code's
# share is only reported; once the code gets under it, no change may take
# the code back over. https://github.com/Teaspoon-AI/yajirobe#settings
"""


def target_below(share: float) -> float:
    """*share* rounded down to a whole percent."""
    return math.floor(share * 100 + 1e-9) / 100


def settings_text(functions: Sequence[Function], config: Config, prefix: str = "") -> str:
    """The settings as TOML; *prefix* is "tool.yajirobe" for pyproject.toml."""
    lines = [HEADER]
    if prefix:
        lines.append(f"[{prefix}]")
    lines += [f"bands = {list(config.bands)}", ""]
    for weighting in config.weights:
        lines += _targets(functions, config.bands, weighting, prefix)
    return "\n".join(lines)


def _targets(functions: Sequence[Function], bands: Sequence[int], weighting: str, prefix: str) -> list[str]:
    table = f"{prefix}.targets.{weighting}" if prefix else f"targets.{weighting}"
    rows = [f"[{table}]"]
    for limit in bands:
        share = share_over(functions, limit, weighting)
        rows.append(f"{limit} = {target_below(share):.2f}  # now {pct(share)}")
    return rows + [""]


def write_settings(root: Path, functions: Sequence[Function], config: Config, pyproject: bool, force: bool) -> Path:
    """Write yajirobe.toml, or append [tool.yajirobe] to pyproject.toml; returns the path."""
    if pyproject:
        return _append_to_pyproject(root / "pyproject.toml", settings_text(functions, config, "tool.yajirobe"))
    path = root / "yajirobe.toml"
    if path.exists() and not force:
        raise ConfigError(f"{path} exists; pass --force to replace it")
    path.write_text(settings_text(functions, config), encoding="utf-8")
    return path


def _append_to_pyproject(path: Path, text: str) -> Path:
    if not path.is_file():
        raise ConfigError(f"{path} does not exist; run without --pyproject to write yajirobe.toml")
    if read_table(path, required=False) is not None:
        raise ConfigError(f"{path} already has a [tool.yajirobe] table")
    current = path.read_text(encoding="utf-8")
    separator = "\n" if current.endswith("\n") else "\n\n"
    path.write_text(current + separator + text, encoding="utf-8")
    return path
