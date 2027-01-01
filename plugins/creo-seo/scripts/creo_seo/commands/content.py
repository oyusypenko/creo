"""Command group ``content``: the gate, briefs and the facts file."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .. import market
from ..resolver import resolve


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from None


def _today(args) -> date:
    return args.today or datetime.now(timezone.utc).date()


def register(subparsers) -> None:
    group = subparsers.add_parser("content", help="content gate, briefs and the facts file")
    commands = group.add_subparsers(dest="content_command", required=True)

    def add(name: str, func, text: str):
        command = commands.add_parser(name, help=text)
        command.set_defaults(func=func)
        return command

    command = add("gate", run_gate, "check content files before a pull request")
    command.add_argument("files", nargs="+", metavar="FILE")
    command.add_argument("--family", metavar="F", help="page family the files belong to")
    command.add_argument("--url-for", action="append", default=[], metavar="FILE=URL",
                         help="the rendered page of a file (local run or contract host)")
    command.add_argument("--competitor", action="append", default=[], metavar="NAME")
    command.add_argument("--target", metavar="SEARCH",
                         help="the draft is a new page for this search: refuse when a page of the "
                              "site already ranks for it")
    command.add_argument("--new-page-anyway", metavar="REASON", help="override, recorded")
    command.add_argument("--today", type=_date)
    command = add("brief", run_brief, "write a content brief into the drafts folder")
    command.add_argument("--family", required=True, metavar="F")
    command.add_argument("--topic", required=True, metavar="T")
    command.add_argument("--fact", action="append", default=[], metavar="ID",
                         help="a confirmed fact id (see: content facts)")
    command.add_argument("--page", metavar="URL",
                         help="an existing page is refreshed: no new page check")
    command.add_argument("--new-page-anyway", metavar="REASON", help="override, recorded")
    command.add_argument("--today", type=_date)
    command = add("facts", run_facts, "confirmed facts, or the items to confirm")
    command.add_argument("--to-confirm", action="store_true")
    command = add("add-to-confirm", run_add, 'append an item under "To confirm"')
    command.add_argument("--text", required=True, metavar="T")
    command.add_argument("--where", required=True, metavar="W")
    command.add_argument("--today", type=_date)


def _contract(args):
    return resolve(args.contract, Path(args.cwd) if args.cwd else None).contract


def _failed(message, code: int) -> int:
    print(f"content: {message}", file=sys.stderr)
    return code


def _file(args, name: str) -> Path:
    return (Path(args.cwd) if args.cwd else Path.cwd()) / name


def _urls(args, contract) -> dict:
    from ..content.gate import GateError

    given = {_file(args, f).resolve() for f in args.files}
    out = {}
    for pair in args.url_for:
        for marker in ("=http://", "=https://", "=/"):
            name, found, rest = pair.rpartition(marker)
            if found:
                break
        if not found or not name:
            raise GateError(f"--url-for needs FILE=URL, got {pair!r}")
        path = _file(args, name).resolve()
        if path not in given:
            raise GateError(f"--url-for names a file that is not being checked: {name}")
        out[path] = urljoin(contract.url, marker[1:] + rest)
    return out


def run_gate(args) -> int:
    from .. import content, market_uses
    from ..content import gate
    from ..contract import ContractError
    from ..fetch import FetchRefused
    from ..live import View
    from ..minischema import Problem

    contract = _contract(args)
    try:
        view = View(contract)
    except FetchRefused as exc:  # the declared no-fetch list cannot be read
        raise ContractError([Problem("policy.no_fetch_file", str(exc))], contract.path) from None
    if args.family and args.family not in [f.id for f in contract.families]:
        return _failed(f"unknown family: {args.family}", 2)
    try:
        facts, note = content.load(contract), None
    except content.FactsError as exc:
        facts, note = None, str(exc)
    try:
        urls = _urls(args, contract)
        docs = [gate.read(_file(args, name), name) for name in args.files]
    except gate.GateError as exc:
        return _failed(exc, 2)
    routes = gate.Routes(contract.root, contract, [urlsplit(u).path for u in urls.values()])
    context = gate.Context(contract, facts, _today(args), view, routes, args.competitor,
                           args.family, urls)
    files = [gate.check_file(context, doc) for doc in docs]
    counts = {name: {"pass": 0, "fail": 0, "not-checked": 0} for name in gate.CHECKS}
    for item in files:
        for check in item["checks"]:
            counts[check["check"]][check["status"]] += 1
    failed = any(c["fail"] for c in counts.values())
    new_page = None
    if args.target:
        allowed, new_page = market_uses.guard_new_page(
            contract, _today(args).isoformat(), args.target, args.new_page_anyway)
        failed = failed or not allowed
    summary = {"state": "measured", "claim_check": "built-in, to_confirm also geo.facts_fit"
               if gate.shared_check() else "built-in",
               "confirmed": len(facts.confirmed),
               "to_confirm": len(facts.to_confirm), "problems": facts.problems} if facts else \
        {"state": "not_read", "reason": note}
    if args.json:
        print(json.dumps({"command": "content gate", "ok": not failed, "family": args.family,
                          "facts": summary, "files": files, "counts": counts,
                          "new_page": new_page}, indent=2))
        return 1 if failed else 0
    if note:
        print(f"facts not read: {note}")
    if new_page:
        print(new_page)
    for item in files:
        print(item["file"])
        for check in item["checks"]:
            lines = f" lines {', '.join(map(str, check['lines']))}" if check["lines"] else ""
            why = f" ({check['reason']})" if check["status"] == "not-checked" else ""
            print(f"  {check['status']:<11} {check['check']} [{check['count']}]{lines}{why}")
        for f in item["findings"]:
            print(f"    [{f['level']}] {f['id']} {f['catalog_id'] or '-'} {f['state']} "
                  f"{f['evidence']}: {f['message']}")
        found = item["patterns"]
        if found["items"]:
            print("  listed phrases (never pass or fail): "
                  + ", ".join(f"{c} {n}" for c, n in sorted(found["counts"].items())))
            for entry in found["items"]:
                print(f"    line {entry['line']} [{entry['category']}] {entry['phrase']}")
    for name, count in counts.items():
        print(f"{name}: pass {count['pass']}, fail {count['fail']}, "
              f"not-checked {count['not-checked']}")
    return 1 if failed else 0


def run_brief(args) -> int:
    from .. import content, market_uses
    from ..content import brief

    contract = _contract(args)
    day, checked = _today(args).isoformat(), None
    if not args.page:
        allowed, checked = market_uses.guard_new_page(contract, day, args.topic,
                                                      args.new_page_anyway)
        if not allowed:
            return _failed(checked, 1)
    try:
        path = brief.write(contract, content.load(contract), family_id=args.family,
                           topic=args.topic, fact_ids=args.fact, today=_today(args))
        research = market_uses.brief_research(contract, day, args.topic, args.family)
        if research:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(research)
    except content.FactsError as exc:
        return _failed(exc, 3)
    except brief.BriefError as exc:
        return _failed(exc, exc.code)
    if args.json:
        print(json.dumps({"command": "content brief", "file": str(path), "family": args.family,
                          "facts": list(dict.fromkeys(args.fact)), "new_page": checked},
                         indent=2))
    else:
        if checked and market.declared(contract):
            print(checked)
        print(f"wrote {path}")
    return 0


def run_facts(args) -> int:
    from .. import content

    try:
        facts = content.load(_contract(args))
    except content.FactsError as exc:
        return _failed(exc, 3)
    items = facts.to_confirm if args.to_confirm else facts.confirmed
    part = "to confirm" if args.to_confirm else "confirmed"
    origin = "where" if args.to_confirm else "source"
    if args.json:
        print(json.dumps({"command": "content facts", "part": part, "file": str(facts.path),
                          "items": [{"id": f.id, "claim": f.claim, origin: f.source,
                                     "date": f.date, "line": f.line} for f in items],
                          "problems": facts.problems}, indent=2))
    else:
        print(f"{part}: {len(items)} ({facts.path})")
        for f in items:
            print(f"  {f.id}  {f.claim}  [{origin}: {f.source}; {f.date or 'no date'}]")
        for problem in facts.problems:
            print(f"  note: {problem}")
    return 0


def run_add(args) -> int:
    from .. import content

    contract = _contract(args)
    try:
        item, added = content.add_to_confirm(contract, args.text, args.where,
                                             _today(args).isoformat())
    except content.FactsError as exc:
        return _failed(exc, 1)
    except OSError as exc:
        return _failed(f"the facts file was not written: {exc.strerror}", 1)
    if args.json:
        print(json.dumps({"command": "content add-to-confirm", "id": item.id, "added": added,
                          "claim": item.claim}, indent=2))
    else:
        print(f'{"added" if added else "already listed"}: {item.id} under "To confirm"')
    return 0
