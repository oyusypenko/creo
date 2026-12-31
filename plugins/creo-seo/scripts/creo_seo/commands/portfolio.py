"""Command group ``portfolio``: the list of projects and the board."""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from .. import portfolio


def register(subparsers) -> None:
    group = subparsers.add_parser("portfolio", help="one private view of several projects")
    commands = group.add_subparsers(dest="portfolio_command", required=True)
    add = commands.add_parser("add", help="list a project")
    add.add_argument("path", metavar="PATH", help="seo.toml, or the directory that holds .creo/")
    add.add_argument("--label", required=True)
    add.set_defaults(func=run_add)
    remove = commands.add_parser("remove", help="take a project off the list")
    remove.add_argument("label", nargs="?")
    remove.add_argument("--label", dest="label_option", metavar="L")
    remove.set_defaults(func=run_remove)
    commands.add_parser("list", help="show the listed projects").set_defaults(func=run_list)
    board = commands.add_parser("board", help="write the board")
    board.add_argument("--out", metavar="FILE", help="default: <engine home>/board.md")
    board.add_argument("--today", metavar="YYYY-MM-DD", type=date.fromisoformat)
    board.set_defaults(func=run_board)


def _cwd(args) -> Path:
    return Path(args.cwd) if args.cwd else Path.cwd()


def _failed(exc: Exception) -> int:
    print(f"portfolio: {getattr(exc, 'diagnosis', exc)}", file=sys.stderr)
    return getattr(exc, "exit_code", 2)


def run_add(args) -> int:
    try:
        item = portfolio.add(args.path, args.label, _cwd(args))
    except (portfolio.PortfolioError, OSError) as exc:
        return _failed(exc)
    print(json.dumps(item) if args.json else f"added {item['label']}: {item['path']}")
    return 0


def run_remove(args) -> int:
    label = args.label_option or args.label
    try:
        if not label:
            raise portfolio.PortfolioError("name the project: portfolio remove --label L")
        portfolio.remove(label)
    except (portfolio.PortfolioError, OSError) as exc:
        return _failed(exc)
    print(json.dumps({"removed": label}) if args.json else f"removed {label}")
    return 0


def run_list(args) -> int:
    try:
        items = portfolio.projects()
    except portfolio.PortfolioError as exc:
        return _failed(exc)
    if args.json:
        print(json.dumps({"projects": items}, indent=2))
    else:
        for item in items:
            print(f"{item['label']}: {item['path']}")
        print(f"{len(items)} projects")
    return 0


def run_board(args) -> int:
    """Exit 1 when the destination is refused."""
    today = args.today or datetime.now(timezone.utc).date()
    try:
        out = _cwd(args) / Path(args.out).expanduser() if args.out else None
        path, board = portfolio.write_board(today, out)
    except (portfolio.PortfolioError, OSError) as exc:
        return _failed(exc)
    if args.json:
        print(json.dumps({"file": str(path), **{k: v for k, v in board.items() if k != "titles"}},
                         indent=2))
    else:
        print(f"wrote {path}: {len(board['products'])} products, "
              f"{len(board['unreadable'])} not readable")
    return 0
