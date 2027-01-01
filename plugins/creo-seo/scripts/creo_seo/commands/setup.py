"""setup detect | adopt | write | schedule-template."""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

from .. import setup_adopt, setup_detect, setup_write
from ..contract import ContractError
from ..resolver import ResolveError, discover

SCHEDULE_TEMPLATES = {
    "desktop": {"daily": "desktop-task.md", "weekly": "desktop-task-weekly.md",
                "recheck": "desktop-task-recheck.md"},
    "actions": {"daily": "actions-daily.yml", "weekly": "actions-weekly.yml",
                "recheck": "actions-recheck.yml"},
}


def add_value_options(command) -> None:
    """Values adopt cannot be sure of; a given value wins over detection."""
    command.add_argument("--pointer-to", metavar="PATH",
                         help="put the contract at PATH (relative to DIR) and a pointer in DIR/.creo/")
    command.add_argument("--name", help="site.name")
    command.add_argument("--url", help="site.url")
    command.add_argument("--stage", choices=("prelaunch", "launch", "growth", "recovery"))
    command.add_argument("--base-branch", help="repo.base_branch")


def values_from(args) -> dict:
    return {key: getattr(args, key) for key in ("name", "url", "stage", "base_branch")}


def directory_from(args) -> Path:
    base = Path(args.cwd) if args.cwd else Path.cwd()
    return (base / args.directory).resolve() if args.directory else base.resolve()


def register(subparsers) -> None:
    group = subparsers.add_parser("setup", help="detect a project and create its contract")
    commands = group.add_subparsers(metavar="<setup command>", required=True)
    command = commands.add_parser("detect", help="read the project files and print JSON")
    command.add_argument("directory", nargs="?", metavar="DIR")
    command.set_defaults(func=run_detect)
    command = commands.add_parser("adopt", help="map existing SEO files; preview unless --write")
    command.add_argument("directory", nargs="?", metavar="DIR")
    command.add_argument("--write", action="store_true", help="create the contract")
    command.add_argument("--create-missing", action="store_true",
                         help="also create each role file not found, from the templates")
    add_value_options(command)
    command.set_defaults(func=run_adopt)
    command = commands.add_parser("write", help="create contract and default folder for a fresh project")
    command.add_argument("directory", nargs="?", metavar="DIR")
    command.add_argument("--answers", required=True, metavar="FILE", help="JSON answers file")
    command.add_argument("--today", type=date.fromisoformat, metavar="YYYY-MM-DD")
    command.set_defaults(func=run_write)
    command = commands.add_parser("schedule-template", help="print a schedule template; installs nothing")
    command.add_argument("--runner", required=True, choices=sorted(SCHEDULE_TEMPLATES))
    command.add_argument("--kind", default="daily", choices=("daily", "weekly", "recheck"),
                         help="default: daily, the one job that runs whatever is due")
    command.set_defaults(func=run_schedule_template)


def _missing(directory: Path) -> bool:
    if directory.is_dir():
        return False
    print(f"not a directory: {directory}", file=sys.stderr)
    return True


def run_detect(args) -> int:
    directory = directory_from(args)
    if _missing(directory):
        return 2
    print(json.dumps(setup_detect.detect(directory), indent=2))
    return 0


def print_proposal(proposal: dict) -> None:
    print(f"Proposed contract for {proposal['contract_path']}:\n")
    print(proposal["contract"])
    print("Mapped roles:")
    for role, item in proposal["mapping"].items():
        print(f"  {role}: {item['path']}")
        if item["alternatives"]:
            print(f"    other candidates: {', '.join(item['alternatives'])}")
    sections = (
        ("Roles with no file found", proposal["missing_roles"]),
        ("Files --create-missing adds", proposal["would_create"]),
        ("Duplicates of the engine (the project may delete these later; the engine never does)",
         [f"{d['path']}: {d['why']}" for d in proposal["duplicates"]]),
        ("Free-text go-aheads to convert into approval records by hand",
         [f"{g['file']}:{g['line']}: \"{g['text']}\"" for g in proposal["go_aheads"]]),
        ("To confirm", proposal["to_confirm"]),
        ("Missing values (give these options before --write)", proposal["needs"]),
        ("Errors in the proposed contract", proposal["errors"]),
        ("Notes", proposal["notes"]),
    )
    for title, lines in sections:
        if lines:
            print(f"{title}:")
            for line in lines:
                print(f"  {line}")


def run_adopt(args) -> int:
    """Exit 1 when writing is refused, 2 when the contract cannot be formed."""
    directory = directory_from(args)
    if _missing(directory):
        return 2
    try:
        proposal = setup_adopt.propose(directory, pointer_to=args.pointer_to, values=values_from(args),
                                        create_missing=args.create_missing)
        written = setup_adopt.write(proposal) if args.write else []
    except setup_adopt.Refused as exc:
        print(exc, file=sys.stderr)
        return 1
    except (ValueError, ContractError) as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.json:
        shown = {k: v for k, v in proposal.items() if k != "new_files"}
        empty = setup_adopt.empty_notes(proposal["would_create"])
        print(json.dumps({**shown, "written": written, "empty_files": empty}, indent=2))
    else:
        print_proposal(proposal)
        for path in written:
            print(f"Created: {path}")
        for line in setup_adopt.empty_notes(proposal["would_create"]):
            print(f"Made from a template, {line}")
        if not args.write:
            print("Nothing was written. Use --write to create the contract.")
    return 0


def run_write(args) -> int:
    """Exit 1 when a file would be overwritten, 2 when the answers are unusable."""
    directory = directory_from(args)
    base = Path(args.cwd) if args.cwd else Path.cwd()
    try:
        answers = setup_write.read_answers(base / args.answers)
        written = setup_write.write(directory, answers, args.today)
    except setup_adopt.Refused as exc:
        print(exc, file=sys.stderr)
        return 1
    except (setup_write.AnswersError, ContractError) as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"created": written,
                          "empty_files": setup_adopt.empty_notes(written)}, indent=2))
    else:
        for path in written:
            print(f"Created: {path}")
        for line in setup_adopt.empty_notes(written):
            print(f"Made from a template, {line}")
    return 0


def _contract_relative(args) -> str:
    """The contract as seen from the working directory; the default when there is none yet."""
    cwd = Path(os.path.abspath(args.cwd)) if args.cwd else Path.cwd()
    try:
        found = discover(args.contract, cwd)
    except ResolveError:
        if args.contract:
            raise
        return ".creo/seo.toml"
    return Path(os.path.relpath(found, cwd)).as_posix()


def run_schedule_template(args) -> int:
    """Print the template with the contract path filled in. Nothing is installed or enabled."""
    path = _contract_relative(args)
    if not all(c.isalnum() or c in "._-/" for c in path):
        print(f"contract path holds characters a schedule template cannot carry safely: {path}",
              file=sys.stderr)
        return 2
    template = setup_adopt.TEMPLATES / "schedule" / SCHEDULE_TEMPLATES[args.runner][args.kind]
    text = template.read_text(encoding="utf-8").replace("{{CONTRACT_PATH}}", path)
    print(json.dumps({"runner": args.runner, "kind": args.kind, "contract": path,
                      "text": text}) if args.json else text,
          end="\n" if args.json else "")
    return 0
