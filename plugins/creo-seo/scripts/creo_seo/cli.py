"""Command line: global options plus one module per command group."""

from __future__ import annotations

import argparse
import importlib
import pkgutil
import sys

from . import commands
from .contract import ContractError
from .resolver import ResolveError


def _split_globals(argv: list[str]) -> tuple[list[str], dict]:
    """Take --contract, --cwd and --json from any position before "--"."""
    rest: list[str] = []
    found: dict = {"contract": None, "cwd": None, "json": False}
    items = iter(enumerate(argv))
    for index, word in items:
        if word == "--":
            rest += argv[index:]
            break
        name, equals, value = word.partition("=")
        if word == "--json":
            found["json"] = True
        elif name in ("--contract", "--cwd"):
            if not equals:
                _, value = next(items, (None, None))
            if not value:
                raise SystemExit(_usage_error(f"{name} needs a value"))
            found[name[2:]] = value
        else:
            rest.append(word)
    return rest, found


def _usage_error(message: str) -> int:
    print(f"creo_seo: {message}", file=sys.stderr)
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="creo_seo.py", description="Creo SEO engine.",
                                     allow_abbrev=False)
    parser.add_argument("--contract", metavar="PATH", help="seo.toml to use instead of discovery")
    parser.add_argument("--cwd", metavar="DIR", help="directory to discover the contract from")
    parser.add_argument("--json", action="store_true", help="print one JSON document")
    subparsers = parser.add_subparsers(metavar="<command>")
    for info in sorted(pkgutil.iter_modules(commands.__path__), key=lambda i: i.name):
        try:
            importlib.import_module(f"{commands.__name__}.{info.name}").register(subparsers)
        except Exception as exc:  # one broken group must not disable the rest
            print(f"creo_seo: command group '{info.name}' failed to load: "
                  f"{type(exc).__name__}: {exc}", file=sys.stderr)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command and return its exit code."""
    try:
        rest, found = _split_globals(list(sys.argv[1:] if argv is None else argv))
        parser = build_parser()
        args = parser.parse_args(rest)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    for name, value in found.items():
        setattr(args, name, value)
    if not hasattr(args, "func"):
        parser.print_help(sys.stderr)
        return 2
    try:
        return args.func(args)
    except ResolveError as exc:
        print(exc.diagnosis, file=sys.stderr)
    except ContractError as exc:
        print(exc, file=sys.stderr)
    return 2
