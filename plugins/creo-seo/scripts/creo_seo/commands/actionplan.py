"""Command group ``actionplan``: the one-time action plan and its items."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .. import actionplan, ledgers, runstore
from ..resolver import resolve

_EDITABLE = ("title", "effect", "verify", "order", "batch", "note", "family")


def _date(text: str) -> str:
    return runstore.check_date(text)


def register(subparsers) -> None:
    group = subparsers.add_parser("actionplan", help="the action plan: items worked in batches")
    commands = group.add_subparsers(dest="actionplan_command", required=True)

    def command(name: str, help_text: str, func):
        parser = commands.add_parser(name, help=help_text)
        parser.add_argument("--today", type=_date, help="default: UTC today")
        parser.set_defaults(func=_guarded(func))
        return parser

    propose = command("propose", "propose items from a findings register", run_propose)
    propose.add_argument("--from-run", metavar="DATE", type=_date,
                         help="default: the latest run with a register")

    add = command("add", "add one proposed item", run_add)
    add.add_argument("--kind", required=True, choices=actionplan.KINDS)
    add.add_argument("--title", required=True)
    add.add_argument("--family")
    add.add_argument("--evidence")
    add.add_argument("--finding", action="append", metavar="ID")
    add.add_argument("--catalog", action="append", metavar="ID")
    add.add_argument("--effect")
    add.add_argument("--verify")
    add.add_argument("--order", type=int)
    add.add_argument("--batch", type=int)
    add.add_argument("--owner-action", action="store_true")

    change = command("set", "change an item's text or state", run_set)
    change.add_argument("id", metavar="ID")
    for name in _EDITABLE:
        change.add_argument(f"--{name}", type=int if name in ("order", "batch") else str)
    change.add_argument("--state", choices=actionplan.STATES)
    change.add_argument("--owner-action", action=argparse.BooleanOptionalAction, default=None,
                        help="who acts; edge and decision items are always the owner's")
    change.add_argument("--reason")
    change.add_argument("--recommend", choices=actionplan.ADVICE,
                        help="the advice shown to the owner on a proposed item")
    change.add_argument("--because", metavar="TEXT", help="why, with --recommend")

    accept = command("accept", "the owner accepts proposed items", run_accept)
    accept.add_argument("ids", nargs="*", metavar="ID")
    accept.add_argument("--all", action="store_true", help="every proposed item, except those advised later or drop")
    accept.add_argument("--owner-said", required=True, metavar="TEXT",
                        help="the owner's own words; never in an unattended run (a run "
                             "started with --unattended, or CREO_SEO_UNATTENDED=1)")

    listing = command("list", "list the items", run_list)
    listing.add_argument("--kind", choices=actionplan.KINDS)
    listing.add_argument("--state", choices=actionplan.STATES)
    listing.add_argument("--batch", type=int)
    listing.add_argument("--family")

    command("next", "the next batch that may ship", run_next)
    command("render", "rewrite the generated block of the action plan file", run_render)
    command("status", "progress and phase", run_status)


def _guarded(func):
    def run(args) -> int:
        args.today = args.today or ledgers.today_utc()
        resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
        try:
            return func(args, resolved)
        except (actionplan.ActionPlanError, ledgers.LedgerError, runstore.RunStoreError) as exc:
            code = getattr(exc, "code", 2)
            print(f"actionplan: {exc}", file=sys.stderr)
            if args.json:
                print(json.dumps({"ok": False, "reason": str(exc)}))
            return code
    return run


def _line(item: dict) -> str:
    owner = " [owner]" if item.get("owner_action") else ""
    family = item.get("family") or "site"
    batch = f" batch {item['batch']}" if item.get("batch") is not None else ""
    return f"{item['id']} {item['state']} {item['kind']} {family}{batch}{owner}: {item['title']}"


def _emit(args, data: dict, lines: list[str]) -> int:
    print(json.dumps(data, indent=2, ensure_ascii=False) if args.json else "\n".join(lines))
    return 0


def run_propose(args, resolved) -> int:
    result = actionplan.propose(resolved, today=args.today, run_date=args.from_run)
    lines = [f"added {_line(i)}" for i in result["added"]]
    lines.append(f"register of {result['run_date']}: {len(result['added'])} items added, "
                 f"{len(result['updated'])} existing items gained findings")
    if result["verified_again"]:
        lines.append("found again although verified: " + ", ".join(result["verified_again"]))
    return _emit(args, result, lines)


def run_add(args, resolved) -> int:
    item = actionplan.add(
        resolved, today=args.today, kind=args.kind, title=args.title, family=args.family,
        evidence=args.evidence, findings=args.finding, catalog_ids=args.catalog,
        effect=args.effect, verify=args.verify, order=args.order, batch=args.batch,
        owner_action=args.owner_action)
    return _emit(args, item, [f"added {_line(item)}"])


def run_set(args, resolved) -> int:
    fields = {name: getattr(args, name) for name in _EDITABLE if getattr(args, name) is not None}
    current = actionplan.items(resolved.contract).get(args.id)
    if current is None:
        raise actionplan.ActionPlanError(f"no action item: {args.id}", 2)
    if args.reason and not args.state:
        raise actionplan.ActionPlanError("--reason goes with --state", 2)
    if args.owner_action is not None and args.state:
        raise actionplan.ActionPlanError("--owner-action and --state are separate calls", 2)
    if args.because and not args.recommend:
        raise actionplan.ActionPlanError("--because goes with --recommend", 2)
    if args.recommend and args.state:
        raise actionplan.ActionPlanError("--recommend and --state are separate calls", 2)
    if args.recommend:
        item = actionplan.recommend(resolved, args.id, args.recommend, args.because or "",
                                    today=args.today)
    if not fields and not args.state and args.owner_action is None and not args.recommend:
        raise actionplan.ActionPlanError("nothing to change", 2)
    if args.state == "accepted" and current["state"] in ("proposed", "failed"):
        raise actionplan.ActionPlanError(
            "accepting an item needs the owner's words: actionplan accept ID --owner-said TEXT", 4)
    if args.state:
        note = fields.pop("note", "")
        # The state is checked and written first: a refused move changes nothing.
        item = actionplan.set_state(resolved, [args.id], args.state, today=args.today,
                                    note=note, reason=args.reason)[0]
    if args.owner_action is not None:
        item = actionplan.set_owner_action(resolved, args.id, args.owner_action, today=args.today)
    if fields:
        item = actionplan.edit(resolved, args.id, today=args.today, fields=fields)
    return _emit(args, item, [_line(item)])


def run_accept(args, resolved) -> int:
    if bool(args.ids) == args.all:
        raise actionplan.ActionPlanError("name the items or use --all, not both", 2)
    done = actionplan.accept(resolved, None if args.all else args.ids, today=args.today,
                             owner_said=args.owner_said)
    lines = [_line(i) for i in done] + [f"{len(done)} items accepted"]
    return _emit(args, {"accepted": done}, lines)


def run_list(args, resolved) -> int:
    found = sorted(actionplan.items(resolved.contract).values(), key=actionplan.sort_key)
    for name in ("kind", "state", "batch", "family"):
        wanted = getattr(args, name)
        if wanted is not None:
            found = [i for i in found if i.get(name) == wanted]
    return _emit(args, {"items": found}, [_line(i) for i in found] + [f"{len(found)} items"])


def run_next(args, resolved) -> int:
    result = actionplan.next_batch(resolved.contract)
    if result["items"]:
        batch = result["batch"] if result["batch"] is not None else "without a number"
        lines = [f"next batch {batch}, family {result['family'] or 'site'}:"]
        lines += [f"  {_line(i)}" for i in result["items"]]
    else:
        lines = ["no accepted item is ready to ship"]
    if result["waiting_for_owner"]:
        lines.append("waiting for the owner:")
        lines += [f"  {_line(i)}" for i in result["waiting_for_owner"]]
    return _emit(args, result, lines)


def run_render(args, resolved) -> int:
    path, changed = actionplan.render(resolved.contract)
    return _emit(args, {"file": str(path), "changed": changed},
                 [f"{'wrote' if changed else 'unchanged'}: {path}"])


def run_status(args, resolved) -> int:
    state = actionplan.progress(resolved.contract)
    counts = ", ".join(f"{n} {name}" for name, n in state["by_state"].items() if n)
    lines = [f"phase: {state['phase']}",
             f"verified {state['verified']} of {state['accepted']} accepted; "
             f"{state['waiting_for_owner']} waiting for the owner",
             f"items: {counts or 'none'}"]
    lines += [f"  {kind}: " + ", ".join(f"{k} {v}" for k, v in values.items())
              for kind, values in state["by_kind"].items()]
    return _emit(args, state, lines)
