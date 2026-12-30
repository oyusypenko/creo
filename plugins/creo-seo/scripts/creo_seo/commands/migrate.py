"""migrate status | propose."""

from __future__ import annotations

import json
import sys

from .. import migrate, setup_adopt
from ..contract import ContractError
from .setup import add_value_options, directory_from, print_proposal, values_from


def register(subparsers) -> None:
    group = subparsers.add_parser("migrate", help="preview migrations of a project")
    commands = group.add_subparsers(metavar="<migrate command>", required=True)
    command = commands.add_parser("status", help="list migrations and whether they apply")
    command.add_argument("directory", nargs="?", metavar="DIR")
    command.set_defaults(func=run_status)
    command = commands.add_parser("propose", help="print the proposed diff; changes nothing without --apply")
    command.add_argument("directory", nargs="?", metavar="DIR")
    command.add_argument("--apply", action="store_true", help="create the contract (and pointer) only")
    add_value_options(command)
    command.set_defaults(func=run_propose)


def run_status(args) -> int:
    directory = directory_from(args)
    if not directory.is_dir():
        print(f"not a directory: {directory}", file=sys.stderr)
        return 2
    found = migrate.status(directory)
    if args.json:
        print(json.dumps({"migrations": found}, indent=2))
    else:
        for item in found:
            print(f"{item['id']} {'applies' if item['applies'] else 'does not apply'}: {item['title']}")
            for path in item["evidence"]:
                print(f"  {path}")
    return 0


def run_propose(args) -> int:
    """Exit 1 when applying is refused, 2 when a contract cannot be formed."""
    directory = directory_from(args)
    if not directory.is_dir():
        print(f"not a directory: {directory}", file=sys.stderr)
        return 2
    results = []
    try:
        for module, proposal in migrate.propose(directory, pointer_to=args.pointer_to, values=values_from(args)):
            proposal["written"] = module.apply(proposal) if args.apply else []
            results.append(proposal)
    except setup_adopt.Refused as exc:
        print(exc, file=sys.stderr)
        return 1
    except (ValueError, ContractError) as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"migrations": results}, indent=2))
        return 0
    if not results:
        print("No migration applies.")
    for proposal in results:
        print(f"Migration {proposal['id']}: {proposal['title']}\n")
        print(proposal["diff"])
        print_proposal(proposal)
        for path in proposal["written"]:
            print(f"Created: {path}")
        if not args.apply:
            print("Nothing was written. Use --apply to create the contract.")
    return 0
