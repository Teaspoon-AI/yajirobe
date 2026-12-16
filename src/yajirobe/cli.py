"""Command line: ``yajirobe check`` and ``yajirobe profile``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .check import run_check, take_snapshot, working_tree
from .config import Config, ConfigError, load_config
from .gitbase import GitError
from .report import FORMATS, render_check, render_profile, write_step_summary


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line; returns 0 passed, 1 failed, 2 error."""
    args = parser().parse_args(argv)
    try:
        config = load_config(Path.cwd(), args.config)
        return args.handler(config, args)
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


def _check(config: Config, args: argparse.Namespace) -> int:
    result = run_check(config, base_ref=args.base, ratchet=not args.no_ratchet)
    print(render_check(result, args.output_format, args.show_functions))
    if args.output_format == "github":
        write_step_summary(result)
    return 0 if result.passed else 1


def _profile(config: Config, args: argparse.Namespace) -> int:
    snapshot = take_snapshot(working_tree(config), config.count)
    print(render_profile(snapshot, config, args.top, args.output_format))
    return 0
