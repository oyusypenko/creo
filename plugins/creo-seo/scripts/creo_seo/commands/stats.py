"""stats check | read | classify | watch. All of them only read the site; ``read --save``
writes the report into the run folder."""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from .. import runstore
from ..resolver import Resolved, resolve
from ..stats import channels, conformance, reader, watch


def register(subparsers) -> None:
    group = subparsers.add_parser("stats", help="the statistics panel: check, read, classify, watch")
    group.set_defaults(func=lambda args: group.print_help(sys.stderr) or 2)
    commands = group.add_subparsers(metavar="<command>")

    command = commands.add_parser("check", help="conformance level L0 to L3")
    source = command.add_mutually_exclusive_group()
    source.add_argument("--endpoint", metavar="URL", help="check this endpoint instead of [stats]")
    source.add_argument("--samples", metavar="DIR", help="check <name>.json files in DIR")
    _window_options(command)
    command.set_defaults(func=run_check)

    command = commands.add_parser("read", help="read one report")
    command.add_argument("report", choices=(*conformance.REPORTS, "annotations"))
    _window_options(command)
    command.add_argument("--by", help="comma-separated dimensions, or none")
    command.add_argument("--grain", choices=("day", "week", "month"), default="month")
    command.add_argument("--attribution", default="first_touch",
                         choices=("first_touch", "last_non_direct", "self_reported"))
    command.add_argument("--save", action="store_true",
                         help="store in the run folder as panel/<report>.json (default window: "
                              "28 days)")
    command.add_argument("--run-date", metavar="YYYY-MM-DD", help="run folder of --save "
                         "(default: --today)")
    command.set_defaults(func=run_read)

    command = commands.add_parser("classify", help="channel of one session")
    command.add_argument("--referrer", default="", help="referrer URL or host")
    command.add_argument("--utm-source", default="")
    command.add_argument("--utm-medium", default="")
    command.add_argument("--click-id", default="", help="NAME of a click-id parameter, e.g. gclid")
    command.set_defaults(func=run_classify)

    command = commands.add_parser("watch", help="daily alert check; exit 1 when an alert fires")
    command.add_argument("--today", metavar="YYYY-MM-DD")
    command.set_defaults(func=run_watch)


def _window_options(command) -> None:
    command.add_argument("--from", dest="start", metavar="YYYY-MM-DD")
    command.add_argument("--to", dest="end", metavar="YYYY-MM-DD")
    command.add_argument("--today", metavar="YYYY-MM-DD")


def _resolve(args) -> Resolved:
    return resolve(args.contract, Path(args.cwd) if args.cwd else None)


def _window(args, days: int = 7) -> dict:
    """Explicit dates, else the last ``days`` complete days; raises ValueError."""
    window = reader.default_window(args.today, days)
    window.update({k: v for k, v in (("from", args.start), ("to", args.end)) if v})
    for value in window.values():
        date.fromisoformat(value)
    if window["from"] > window["to"]:
        raise ValueError("--from is after --to")
    return window


def _usage(message: object) -> int:
    print(f"creo_seo stats: {message}", file=sys.stderr)
    return 2


def _emit(args, data: dict, text: list[str]) -> None:
    print(json.dumps(data, indent=2) if args.json else "\n".join(text))


def run_classify(args) -> int:
    channel, source = channels.classify(args.referrer, args.utm_source, args.utm_medium,
                                        args.click_id)
    _emit(args, {"channel": channel, "ai_source": source,
                 "ruleset": channels.load_ruleset()["version"]},
          [f"channel: {channel}", f"ai_source: {source or '-'}"])
    return 0


def run_read(args) -> int:
    try:
        window = _window(args, days=28 if args.save else 7)
        run_date = runstore.check_date(args.run_date or args.today
                                       or datetime.now(timezone.utc).date().isoformat())
    except ValueError as exc:
        return _usage(exc)
    if args.report == "annotations":
        return _read_annotations(args, window, run_date)
    by = None if args.by is None else [d for d in args.by.split(",") if d and d != "none"]
    resolved = _resolve(args)
    reply = reader.read_report(resolved, args.report, window, by=by, grain=args.grain,
                               attribution=args.attribution)
    text = [f"{args.report} {window['from']} to {window['to']}: {reply['status']}"]
    if reply.get("reason"):
        text.append(f"reason: {reply['reason']}")
    text += [json.dumps(row) for row in reply["rows"]]
    text += [f"caveat: {c}" for c in reply["caveats"]]
    if args.save and reply["status"] != "unavailable":
        text.append(f"saved {_save(resolved, run_date, args.report, reply)}")
    _emit(args, reply, text)
    return 3 if reply["status"] == "unavailable" else 0


def _save(resolved: Resolved, run_date: str, name: str, document: dict) -> Path:
    """A failed read is never stored: it would hide an earlier good report."""
    return runstore.save_json(resolved.contract, run_date, f"panel/{name}.json", document)


def _read_annotations(args, window: dict, run_date: str) -> int:
    resolved = _resolve(args)
    try:
        document = reader.read_annotations(resolved, window)
    except reader.ReaderUnavailable as exc:
        print(f"creo_seo stats: unavailable: {exc}", file=sys.stderr)
        return 3
    text = [f"{n['at']}  {n['type']}: {n['label']}" for n in document["annotations"]]
    if args.save:
        text.append(f"saved {_save(resolved, run_date, 'annotations', document)}")
    _emit(args, document, text or ["no annotation"])
    return 0


def _check_source(args, window: dict) -> tuple[object, bool]:
    """(what to check, whether the site has an assistant surface)."""
    if args.samples:
        folder = Path(args.cwd or ".") / args.samples
        if not folder.is_dir():
            raise ValueError(f"not a directory: {folder}")
        return folder, False
    resolved = _resolve(args)
    assistant = resolved.contract.has_module("assistant-surface")
    if args.endpoint or resolved.contract.stats:
        return reader.endpoint_for(resolved, args.endpoint), assistant
    reply = reader.read_report(resolved, "funnel", window, by=["channel"], grain="week")
    if reply["status"] == "unavailable":
        raise reader.ReaderUnavailable(reply["reason"])
    reply.pop("summary", None)
    return {"funnel": reply}, assistant


def run_check(args) -> int:
    try:
        window = _window(args, days=28)
        source, assistant = _check_source(args, window)
    except ValueError as exc:
        return _usage(exc)
    except reader.ReaderUnavailable as exc:
        print(f"creo_seo stats: unavailable: {exc}", file=sys.stderr)
        return 3
    report = conformance.check(source, window=window, has_assistant=assistant)
    text = [f"level reached: {report['level'] or 'none'} (meta states {report['stated_level'] or '-'})"]
    if report["next_level"]:
        text.append(f"not yet {report['next_level']}:")
        text += [f"  {gap}" for gap in report["why_not_next"]]
    text += [f"{f['level']}: {f['document']} {f['path']}: {f['message']}" for f in report["findings"]]
    text += [f"not checked: {item}" for item in report["not_checked"]]
    _emit(args, report, text)
    failed = report["level"] is None or any(f["level"] == "error" for f in report["findings"])
    return 1 if failed else 0


def run_watch(args) -> int:
    try:
        result = watch.run(_resolve(args), args.today)
    except ValueError as exc:
        return _usage(exc)
    text = [f"watch {result['today']}"]
    text += [f"{a['state']:<11} {a['id']}: {a['detail']}" for a in result["alerts"]]
    _emit(args, result, text)
    states = {a["state"] for a in result["alerts"]} - {"not_checked"}
    if "open" in states:
        return 1
    return 3 if states == {"unknown"} else 0
