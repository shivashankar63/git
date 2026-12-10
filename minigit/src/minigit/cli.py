"""Command-line entry point. Handlers stay thin; rules live in the core modules."""

import argparse
import sys

from . import __version__
from .commands import (add, branch, checkout, commit, diff, fsck, init, log,
                       merge, restore, status)
from .errors import MiniGitError

COMMAND_MODULES = (init, status, add, commit, log, diff, branch, checkout, restore, merge, fsck)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="minigit", description="A small Git-like version control system.")
    parser.add_argument("--version", action="version", version=f"minigit {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="<command>")
    for module in COMMAND_MODULES:
        module.register(sub)
    return parser


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    try:
        return args.func(args) or 0
    except MiniGitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        print(f"error: {exc.strerror or exc}" + (f": {exc.filename}" if exc.filename else ""), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


def entry_point() -> None:
    sys.exit(main())
