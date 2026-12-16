"""Render results as text, GitHub workflow commands or JSON."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

from .check import Culprit, Gate, Result, Snapshot
from .config import Config
from .measure import Function
from .profile import band_labels, band_shares

FORMATS = ("text", "github", "json")
_SUBJECT = {
    "lines": "share of function code in functions over {limit} lines",
    "functions": "share of functions over {limit} lines",
}


def pct(share: float) -> str:
    return f"{share * 100:.1f}%"


def points(delta: float) -> str:
    """A change in percentage points; rounding never shows "-0.00"."""
    value = round(delta * 100, 2)
    return f"{value + 0.0:+.2f}pp"


# -- check -----------------------------------------------------------------


def render_check(result: Result, output_format: str, show_all: bool = False) -> str:
    if output_format == "json":
        return json.dumps(check_json(result), indent=2)
    if output_format == "github":
        return "\n".join(_github_lines(result, show_all) + _summary_lines(result))
    return "\n".join(_text_lines(result, show_all) + _summary_lines(result))


def culprit_message(culprit: Culprit, bands: Sequence[int]) -> str:
    fn = culprit.function
    limit = bands[culprit.band - 1]
    if culprit.was is None:
        return f"`{fn.qualname}` is {fn.length} lines (new), over {limit}"
    return f"`{fn.qualname}` is {fn.length} lines (was {culprit.was}), now over {limit}"


def gate_messages(gate: Gate, tolerance: float) -> list[tuple[str, str]]:
    """(code, message) for each way *gate* failed."""
    subject = _SUBJECT[gate.weighting].format(limit=gate.limit)
    out = []
    if gate.ratchet_failed and gate.base is not None:
        change = f"rose from {pct(gate.base)} to {pct(gate.share)}"
        out.append(("YJR001", f"{subject} {change} (tolerance {points(tolerance)})"))
    if gate.target_failed and gate.target is not None:
        out.append(("YJR002", f"{subject} is {pct(gate.share)}, over the target {pct(gate.target)}"))
    return out


def _shown(result: Result, show_all: bool) -> tuple[Culprit, ...]:
    return result.culprits if show_all or not result.passed else ()


def _failures(result: Result) -> list[tuple[str, str]]:
    tolerance = result.config.tolerance
    return [m for gate in result.gates for m in gate_messages(gate, tolerance)]


def _text_lines(result: Result, show_all: bool) -> list[str]:
    bands = result.config.bands
    out = [f"{_where(c)}: YJR100 {culprit_message(c, bands)}" for c in _shown(result, show_all)]
    out += [f"{path}:1:1: YJR900 skipped, could not parse: {msg}" for path, msg in result.head.errors]
    out += [f"{code} {msg}" for code, msg in _failures(result)]
    return out + [f"note: {notice}" for notice in result.notices]


def _github_lines(result: Result, show_all: bool) -> list[str]:
    bands = result.config.bands
    out = [_culprit_annotation(c, bands) for c in _shown(result, show_all)]
    out += [
        annotation("warning", f"skipped, could not parse: {msg}", title="YJR900", file=path)
        for path, msg in result.head.errors
    ]
    out += [annotation("error", msg, title=code) for code, msg in _failures(result)]
    return out + [annotation("notice", notice) for notice in result.notices]


def _culprit_annotation(culprit: Culprit, bands: Sequence[int]) -> str:
    fn = culprit.function
    message = culprit_message(culprit, bands)
    return annotation("warning", message, title="YJR100", file=fn.path, line=fn.line, col=fn.col)


def _where(culprit: Culprit) -> str:
    fn = culprit.function
    return f"{fn.path}:{fn.line}:{fn.col}"


def _summary_lines(result: Result) -> list[str]:
    n = len(result.head.functions)
    against = f"base {result.base_commit[:12]}" if result.base_commit else "no base"
    heading = f"yajirobe: {n} functions ({result.config.count} lines), {against}"
    failed = sum(gate.failed for gate in result.gates)
    verdict = f"yajirobe: failed {failed} of {len(result.gates)} checks" if failed else "yajirobe: passed"
    return ["", heading, *table(_gate_rows(result.gates)), verdict]


def _gate_rows(gates: Sequence[Gate]) -> list[list[str]]:
    rows = [["weight", "over", "share", "base", "change", "target", "status"]]
    return rows + [_gate_row(gate) for gate in gates]


def _gate_row(gate: Gate) -> list[str]:
    base = "-" if gate.base is None else pct(gate.base)
    change = "-" if gate.base is None else points(gate.share - gate.base)
    target = "-" if gate.target is None else pct(gate.target)
    return [gate.weighting, str(gate.limit), pct(gate.share), base, change, target, _status(gate)]


def _status(gate: Gate) -> str:
    failed = [name for name, bad in (("ratchet", gate.ratchet_failed), ("target", gate.target_failed)) if bad]
    if failed:
        return "FAIL " + "+".join(failed)
    return "above target" if gate.over_target else "ok"


def table(rows: list[list[str]]) -> list[str]:
    """Left-align the first column, right-align the others."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return ["  " + "  ".join(_cells(row, widths)).rstrip() for row in rows]


def _cells(row: list[str], widths: list[int]) -> list[str]:
    return [_cell(text, width, i) for i, (text, width) in enumerate(zip(row, widths, strict=True))]


def _cell(text: str, width: int, column: int) -> str:
    return text.ljust(width) if column == 0 else text.rjust(width)


def check_json(result: Result) -> dict[str, Any]:
    return {
        "passed": result.passed,
        "base_commit": result.base_commit,
        "count": result.config.count,
        "gates": [asdict(gate) | {"failed": gate.failed} for gate in result.gates],
        "culprits": [asdict(c) for c in result.culprits],
        "errors": [{"path": p, "message": m} for p, m in result.head.errors],
        "notices": list(result.notices),
    }


# -- GitHub ----------------------------------------------------------------


def annotation(level: str, message: str, **props: object) -> str:
    """A GitHub Actions workflow command such as ``::error file=a.py,line=3::...``."""
    fields = ",".join(f"{key}={_escape(str(value), True)}" for key, value in props.items())
    return f"::{level}{' ' + fields if fields else ''}::{_escape(message)}"


def _escape(text: str, prop: bool = False) -> str:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if prop else text


def write_step_summary(result: Result) -> None:
    """Append the gate table to the job summary, when running in GitHub Actions."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    rows = _gate_rows(result.gates)
    lines = ["### yajirobe", "", "| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n\n")


# -- profile ---------------------------------------------------------------


def render_profile(snapshot: Snapshot, config: Config, top: int, output_format: str) -> str:
    if output_format == "json":
        return json.dumps(profile_json(snapshot, config, top), indent=2)
    return "\n".join(_profile_lines(snapshot, config, top))


def _profile_lines(snapshot: Snapshot, config: Config, top: int) -> list[str]:
    functions = snapshot.functions
    lines = sum(f.own for f in functions)
    out = [f"yajirobe: {len(functions)} functions, {lines} lines in functions ({config.count} lines)"]
    out += table(_band_rows(snapshot, config))
    out += [f"{path}:1:1: YJR900 skipped, could not parse: {msg}" for path, msg in snapshot.errors]
    if top:
        out += ["", f"longest {min(top, len(functions))}:"]
        out += [f"  {f.length:>5}  {f.path}:{f.line} {f.qualname}" for f in _longest(snapshot, top)]
    return out


def _band_rows(snapshot: Snapshot, config: Config) -> list[list[str]]:
    shares = {w: band_shares(snapshot.functions, config.bands, w) for w in config.weights}
    rows = [["band", *config.weights]]
    for i, label in enumerate(band_labels(config.bands)):
        rows.append([label, *(pct(shares[w][i]) for w in config.weights)])
    return rows


def _longest(snapshot: Snapshot, top: int) -> list[Function]:
    return sorted(snapshot.functions, key=lambda f: (-f.length, f.path, f.line))[:top]


def profile_json(snapshot: Snapshot, config: Config, top: int) -> dict[str, Any]:
    labels = band_labels(config.bands)
    shares = {w: band_shares(snapshot.functions, config.bands, w) for w in config.weights}
    return {
        "count": config.count,
        "functions": len(snapshot.functions),
        "lines": sum(f.own for f in snapshot.functions),
        "bands": {w: dict(zip(labels, shares[w], strict=True)) for w in config.weights},
        "longest": [asdict(f) for f in _longest(snapshot, top)],
        "errors": [{"path": p, "message": m} for p, m in snapshot.errors],
    }
