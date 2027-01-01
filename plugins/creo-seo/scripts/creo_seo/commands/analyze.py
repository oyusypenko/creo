"""analyze: ai-reads, exposure, converting-pages, opportunity, loss, queue.

Each command writes ``<run folder>/lists/<name>.json`` and prints a short
table. Exit codes: 0 the list was written (it may say not_read), 2 usage or
contract error, 3 the list is unavailable (a needed source is not declared).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import runstore
from ..analyze import UNAVAILABLE, ai_reads, cell, exposure, loss, opportunity, queue, table
from ..collectors import BadInput
from ..ledgers import LedgerError
from ..resolver import resolve


def register(subparsers) -> None:
    group = subparsers.add_parser("analyze", help="lists for the diagnose step and the strategy")
    commands = group.add_subparsers(metavar="<list>", required=True)

    def add(name: str, function, help_text: str):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--today", metavar="YYYY-MM-DD", help="default: UTC today")
        command.add_argument("--run-date", metavar="YYYY-MM-DD", help="run folder (default: today)")
        command.set_defaults(func=_guard(name, function))
        return command

    add("ai-reads", run_ai_reads, "AI gaining and losing; shown and not clicked")
    command = add("exposure", run_exposure, "first-party AI exposure in three columns")
    command.add_argument("--top", type=int, default=10, help="pages per source (default 10)")
    command = add("converting-pages", run_converting, "converting pages with little AI exposure")
    command.add_argument("--little-citations", type=float, default=0, metavar="N")
    command.add_argument("--little-referrals", type=float, default=0, metavar="N")
    command = add("opportunity", run_opportunity, "opportunity ranking from the site's own numbers")
    command.add_argument("--inputs", metavar="FILE", help="JSON with the caller's numbers")
    command.add_argument("--min-conversions", type=int, default=1, metavar="N",
                         help="below this a rate falls back to family, then site (default 1)")
    command = add("loss", run_loss, "the loss check with its timeline")
    command.add_argument("--since", metavar="YYYY-MM-DD", help="first day of the suspected drop")
    command = add("queue", run_queue, "eligibility and order of candidate work items")
    command.add_argument("--file", required=True, help="JSON list of candidates")


def _read_json(path: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as exc:
        raise BadInput(f"cannot read {path}: {type(exc).__name__}") from None
    except ValueError:
        raise BadInput(f"{path} is not a JSON document") from None


def _guard(name: str, function):
    def run(args) -> int:
        try:
            today = runstore.check_date(args.today or datetime.now(timezone.utc).date().isoformat())
            run_date = runstore.check_date(args.run_date or today)
            resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
            document, lines = function(args, resolved, run_date, today)
            path = runstore.save_json(resolved.contract, run_date, f"lists/{name}.json", document)
        except (runstore.RunStoreError, BadInput, queue.QueueError, LedgerError) as exc:
            print(f"analyze {name}: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(document, indent=2))
        else:
            head = f"{name}: {document['state']}"
            if document.get("reason"):
                head += f" ({document['reason']})"
            print("\n".join([head, *lines, f"saved {path}"]))
        return 3 if document["state"] == UNAVAILABLE else 0
    return run


def run_ai_reads(args, resolved, run_date, today):
    found = ai_reads.build(resolved, run_date)
    lines = table(["family", "impressions", "change", "clicks", "change"], [
        [f["family"] or "-", cell(f["current"]["impressions"]), cell(f["change"]["impressions"]),
         cell(f["current"]["clicks"]), cell(f["change"]["clicks"])]
        for f in found["gaining_losing"]])
    lines.append(f"shown and not clicked (>= {found['threshold']:g} impressions, 0 clicks):")
    lines += [f"  {e['impressions']['value']:g}  {e['page']}" for e in found["shown_not_clicked"]] \
        or [f"  none listed ({found.get('shown_not_clicked_state', found['state'])})"]
    return found, lines


def run_exposure(args, resolved, run_date, today):
    found = exposure.build(resolved, run_date, top=max(args.top, 0))
    lines = table(["family / page", "google AI impr", "google AI clicks", "bing AI citations",
                   "assistant sessions"], [
        [e.get("page") or e["family"], cell(e["google_ai"]["impressions"]),
         cell(e["google_ai"]["clicks"]), cell(e["bing_ai"]["citations"]),
         cell(e["assistant_referrals"]["sessions"])]
        for e in found["families"] + found["pages"]])
    lines += [f"{n}: {d['state']}, window "
              + (f"{d['window']['from']} to {d['window']['to']}" if d.get("window") else "none")
              for n, d in found["columns"].items()]
    return found, lines


MARKET_COLUMNS = (("gap_volume", "gap volume (estimate)"),
                  ("linking_domains", "linking domains (estimate)"))


def run_converting(args, resolved, run_date, today):
    found = opportunity.converting_pages(resolved, run_date,
                                         little_citations=args.little_citations,
                                         little_referrals=args.little_referrals)
    lines = table(["candidate (inferred)", "conversions", "google AI impr", "bing citations",
                   "assistant sessions"], [
        [e["page"] or e["family"], cell(e["conversions"]),
         cell(e["google_ai"]["impressions"]), cell(e["bing_ai"]["citations"]),
         cell(e["assistant_referrals"]["sessions"])] for e in found["candidates"]])
    lines += [f"undetermined {e['page'] or e['family']}: {e['why']}" for e in found["undetermined"]]
    return found, lines


def run_opportunity(args, resolved, run_date, today):
    inputs = _read_json(args.inputs) if args.inputs else {}
    if not isinstance(inputs, dict):
        raise BadInput("--inputs must hold a JSON object")
    found = opportunity.opportunity(resolved, run_date, inputs=inputs,
                                    min_conversions=args.min_conversions)
    extra = [(key, title) for key, title in MARKET_COLUMNS
             if any(key in e for e in found["items"])]
    lines = table(["rank", "page", "opportunity", "priority", *(t for _, t in extra),
                   "cannot rank"], [
        [e["rank"] or "-", e["page"], cell(e["opportunity"]), cell(e["priority"]),
         *(cell(e[k]) if k in e else "-" for k, _ in extra),
         ", ".join(e["cannot_rank"]) or "-"] for e in found["items"][:20]])
    if found.get("near_first_page"):
        lines.append("near the first page (positions 4 to 15, market data estimates):")
        lines += [f"  {e['family'] or '-'}  {e['url'] or 'page not read'}  {e['keyword']}: position "
                  f"{e['position']}, volume {'not read' if e['volume'] is None else e['volume']}"
                  for e in found["near_first_page"][:30]]
    return found, lines


def run_loss(args, resolved, run_date, today):
    since = runstore.check_date(args.since) if args.since else None
    found = loss.build(resolved, run_date, today, since=since)
    lines = [f"too early: {e['reason']}" for e in found["too_early"]]
    lines += table(["drop", "days", "change"], [
        [f"{d['source']} {d['metric']}", d["days"], f"{d['relative_change']:+.1%}"]
        for d in found["drops"]])
    lines += table(["step", "status"], [[s["step"], s["status"]] for s in found["steps"]])
    lines += [f"{e['date']}  {e['type']}: {e['label']}" for e in found["timeline"]]
    lines += [f"gap: {g}" for g in found["gaps"]]
    return found, lines


def run_queue(args, resolved, run_date, today):
    found = queue.build(resolved, run_date, today, _read_json(args.file))
    extra = [(key, title) for key, title in MARKET_COLUMNS
             if any(key in e for e in found["items"])]
    lines = table(["id", "family", "kind", "eligible", "priority", *(t for _, t in extra)], [
        [e["id"], e["family"], e["kind"], "yes" if e["eligible"] else "no", cell(e["priority"]),
         *(cell(e[k]) if k in e else "-" for k, _ in extra)]
        for e in found["items"]])
    lines += [f"{e['id']}: {r}" for e in found["items"] for r in e["reasons"]]
    if found["stop_condition"]["state"] not in ("not_applicable", "not_met"):
        lines.append(f"stop condition: {found['stop_condition']['state']}")
    lines += [f"run gate: {r}" for r in found["run_gate"]["reasons"]]
    return found, lines
