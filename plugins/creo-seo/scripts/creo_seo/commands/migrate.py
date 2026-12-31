"""migrate status | propose."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import migrate, runstore, setup_adopt
from ..contract import ContractError
from ..resolver import ResolveError, resolve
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
    command = commands.add_parser("harness", help="the project's own SEO tooling, with a verdict "
                                  "each; deletes and moves nothing")
    command.add_argument("directory", nargs="?", metavar="DIR")
    command.add_argument("--save", action="store_true",
                         help="write lists/harness.json into the run folder")
    command.add_argument("--today", metavar="YYYY-MM-DD", help="run folder of --save")
    command.set_defaults(func=run_harness)


def run_harness(args) -> int:
    """Exit 2 on a bad directory, or on --save without a usable contract."""
    contract = None
    try:
        start = directory_from(args) if args.directory else \
            Path(args.cwd) if args.cwd else None
        contract = resolve(args.contract, start).contract
    except ResolveError as exc:
        if args.save or args.contract:
            print(exc.diagnosis, file=sys.stderr)
            return 2
    directory = directory_from(args) if args.directory or contract is None else contract.root
    if not directory.is_dir():
        print(f"not a directory: {directory}", file=sys.stderr)
        return 2
    document = migrate.harness(directory, contract)
    written = None
    if args.save:
        try:
            today = runstore.check_date(args.today or datetime.now(timezone.utc).date().isoformat())
            document["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            written = str(runstore.save_json(contract, today, "lists/harness.json", document))
        except (runstore.RunStoreError, OSError) as exc:
            print(f"migrate harness: {exc}", file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps({**document, "written": written}, indent=2))
        return 0
    for item in document["items"]:
        print(f"{item['verdict']:<8} {item['type']} {item['path']}: {item['reason']}")
    if not document["items"]:
        print("No SEO tooling of the project's own was found.")
    print(f"saved {written}" if written else "Nothing was written, moved or deleted.")
    return 0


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
