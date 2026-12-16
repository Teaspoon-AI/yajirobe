"""Command line: ``yajirobe check`` and ``yajirobe profile``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .check import run_check, take_snapshot, working_tree
from .config import DEFAULT_BANDS, Config, ConfigError, load_config
from .gitbase import GitError
from .init import write_settings
from .report import FORMATS, render_check, render_profile, write_step_summary


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line; returns 0 passed, 1 failed, 2 error."""
    args = parser().parse_args(argv)
    try:
        config = load_config(Path.cwd(), args.config)
        code: int = args.handler(config, args)
        return code
    except (ConfigError, GitError) as exc:
        print(f"yajirobe: error: {exc}", file=sys.stderr)
        return 2


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="yajirobe", description="Keep function lengths in balance.")
    top.add_argument("--version", action="version", version=f"yajirobe {__version__}")
    top.add_argument("--config", type=Path, help="settings file (default: nearest yajirobe.toml or pyproject.toml)")
    commands = top.add_subparsers(dest="command", required=True)
    _check_parser(commands.add_parser("check", help="fail if the length profile got worse"))
    _profile_parser(commands.add_parser("profile", help="show how function lengths are spread"))
    _init_parser(commands.add_parser("init", help="write settings with targets just below today's shares"))
    return top


def _check_parser(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("--base", help="git ref to compare with (default: setting, then origin/HEAD, main...)")
    sub.add_argument("--no-ratchet", action="store_true", help="skip the base comparison; targets act as limits")
    sub.add_argument("--output-format", choices=FORMATS, default="text")
    sub.add_argument("--show-functions", action="store_true", help="list functions that moved up a band even on a pass")
    sub.set_defaults(handler=_check)


def _profile_parser(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("--top", type=int, default=10, metavar="N", help="list the N longest functions (0: none)")
    sub.add_argument("--output-format", choices=("text", "json"), default="text")
    sub.set_defaults(handler=_profile)


def _init_parser(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("--bands", type=_band_list, default=DEFAULT_BANDS, help="band limits, e.g. 15,30,60")
    sub.add_argument("--pyproject", action="store_true", help="append [tool.yajirobe] to pyproject.toml")
    sub.add_argument("--force", action="store_true", help="replace an existing yajirobe.toml")
    sub.set_defaults(handler=_init)


def _band_list(text: str) -> tuple[int, ...]:
    try:
        bands = tuple(int(part) for part in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError("expected increasing integers such as 15,30,60") from None
    if not bands or list(bands) != sorted(set(bands)) or bands[0] <= 0:
        raise argparse.ArgumentTypeError("expected increasing positive integers such as 15,30,60")
    return bands


def _check(config: Config, args: argparse.Namespace) -> int:
    result = run_check(config, base_ref=args.base, ratchet=not args.no_ratchet)
    print(render_check(result, args.output_format, args.show_functions))
    if args.output_format == "github":
        write_step_summary(result)
    return 0 if result.passed else 1


def _init(config: Config, args: argparse.Namespace) -> int:
    fresh = Config(root=Path.cwd().resolve(), bands=args.bands)
    snapshot = take_snapshot(working_tree(fresh), fresh.count)
    path = write_settings(fresh.root, snapshot.functions, fresh, args.pyproject, args.force)
    print(f"yajirobe: wrote settings for {len(snapshot.functions)} functions to {path}")
    print(render_profile(snapshot, fresh, 0, "text"))
    return 0


def _profile(config: Config, args: argparse.Namespace) -> int:
    snapshot = take_snapshot(working_tree(config), config.count)
    print(render_profile(snapshot, config, args.top, args.output_format))
    return 0
