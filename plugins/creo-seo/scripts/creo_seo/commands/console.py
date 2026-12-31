"""Command groups ``console`` and ``indexnow``: external writes under approvals.

Exit codes: 0 done or allowed, 1 refused or failed, 2 usage or contract error,
3 unavailable, 4 needs the owner's approval (nothing was done).
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from .. import approvals, credentials, ledgers
from ..collectors import BadInput, Unavailable
from ..console import actions, indexnow, preconditions
from ..resolver import resolve


OWNER_SAID_HELP = ("the owner's own words saying yes to this one action, in an interactive "
                   "session; only when there is no standing approval. Never in an unattended "
                   "run (a run started with --unattended, or CREO_SEO_UNATTENDED=1)")


def register(subparsers) -> None:
    _register_console(subparsers)
    _register_indexnow(subparsers)


def _add(commands, name: str, func, text: str, today_help: str = "default: the UTC date"):
    parser = commands.add_parser(name, help=text)
    parser.set_defaults(func=lambda args: _run(func, args))
    parser.add_argument("--today", metavar="YYYY-MM-DD", help=today_help)
    return parser


def _register_console(subparsers) -> None:
    group = subparsers.add_parser("console", help="console actions under dated approvals")
    commands = group.add_subparsers(dest="console_command", required=True)
    _add(commands, "actions", run_actions, "the vocabulary and the current decision per action")
    preview = _add(commands, "preview", run_preview, "show what an action would do; does nothing")
    do = _add(commands, "do", run_do, "check, then perform it or print the procedure",
              approvals.ACTION_DATE_HELP)
    record = _add(commands, "record", run_record, "log what happened in the browser",
                  approvals.ACTION_DATE_HELP)
    for item in (preview, do, record):
        item.add_argument("action")
        item.add_argument("--target", help="a URL, a path, or a recommendation name")
        item.add_argument("--group", help="console.validate_fix: the reason group")
        item.add_argument("--run-date", metavar="YYYY-MM-DD")
    for item in (preview, do):
        item.add_argument("--verified", action="append", default=[], metavar="URL",
                          help="console.validate_fix: a fixed example (five times)")
        item.add_argument("--since", metavar="YYYY-MM-DD", help="indexnow.ping: changed since")
        item.add_argument("--changed-file", metavar="FILE", help="indexnow.ping: changed URLs")
    for item in (do, record):
        item.add_argument("--log-refusal", action="store_true",
                          help="write a \"refused\" line when the action is refused")
        item.add_argument("--owner-said", metavar="TEXT", help=OWNER_SAID_HELP)
    record.add_argument("--result", required=True, choices=actions.RESULTS)
    record.add_argument("--note", default="")


def _register_indexnow(subparsers) -> None:
    group = subparsers.add_parser("indexnow", help="IndexNow pings for changed URLs")
    commands = group.add_subparsers(dest="indexnow_command", required=True)
    ping = _add(commands, "ping", run_ping, "send changed URLs under an approval",
                approvals.ACTION_DATE_HELP)
    ping.add_argument("--owner-said", metavar="TEXT", help=OWNER_SAID_HELP)
    ping.add_argument("--url", action="append", default=[], metavar="URL")
    ping.add_argument("--urls", metavar="FILE", help="one URL per line")
    ping.add_argument("--since", metavar="YYYY-MM-DD", help="changed since (default: 7 days)")
    ping.add_argument("--changed-file", metavar="FILE", help="changed URLs, one per line")
    ping.add_argument("--run-date", metavar="YYYY-MM-DD")
    check = _add(commands, "check-key", run_check_key, "is the key file served")
    check.add_argument("--host", help="default: the host of site.url")


# -- shared -----------------------------------------------------------------

def _say(text: str, stream=None) -> None:
    print(credentials.redact(text), file=stream or sys.stdout)


def _fail(args, code: int, message: str) -> int:
    if args.json:
        _say(json.dumps({"ok": False, "code": code, "reason": message}))
    _say(message, sys.stderr)
    return code


def _run(func, args) -> int:
    resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
    args.today = args.today or ledgers.today_utc()
    try:
        for name in ("today", "since", "run_date"):
            if getattr(args, name, None):
                date.fromisoformat(getattr(args, name))
        return func(resolved, args)
    except Unavailable as exc:
        return _fail(args, 3, str(exc))
    except approvals.ApprovalRefused as exc:
        return _fail(args, exc.code, exc.decision.reason)
    except (approvals.ApprovalsError, ledgers.LedgerError, credentials.CredentialError) as exc:
        return _fail(args, getattr(exc, "code", getattr(exc, "exit_code", 2)), str(exc))
    except (BadInput, ValueError, OSError) as exc:
        return _fail(args, 2, str(exc))


def _input_path(args, name: str | None) -> Path | None:
    if not name:
        return None
    path = Path(name)
    return path if path.is_absolute() or not args.cwd else Path(args.cwd) / path


def _evaluate(resolved, args) -> dict:
    return actions.evaluate(
        resolved, args.action, args.target, today=args.today, run_date=args.run_date,
        group=args.group, verified=args.verified, since=args.since,
        changed_file=_input_path(args, args.changed_file),
        owner_said=getattr(args, "owner_said", None))


def _print_outcome(out: dict) -> None:
    _say(f"{out['action']} {out['target'] or ''}".rstrip())
    for item in out["preconditions"]:
        mark = "ok" if item["level"] != "fail" else "FAIL"
        _say(f"  [{mark}] {item['id']}: {item['message']} ({item['evidence']}; {item['state']})")
    decision = out["decision"]
    if decision:
        _say(f"approval: {'allowed' if decision['allowed'] else 'NOT allowed'}: "
             f"{decision['reason']}")
        for condition in decision["conditions"]:
            _say(f"  condition: {condition}")
        _say(f"caps: {json.dumps(decision['cap']) if decision['cap'] else 'none'}")
        for line in approvals.window_lines(out["action"], decision["cap"], decision["last_done"],
                                           decision["allowed_again"], out["today"]):
            _say(f"  {line}")
    _say(f"result: {'allowed' if out['allowed'] else 'refused'}: {out['reason']}")


def _print_procedure(out: dict) -> None:
    if out.get("exact_call"):
        _say(f"call: {out['exact_call']}")
    if out.get("mode") == "other":
        _say(actions.ELSEWHERE[out["action"]])
    for condition in out.get("agent_conditions") or []:
        _say(f"you must verify: {condition}")
    if out.get("recipe"):
        _say(out["recipe"])


def _refused(resolved, args, out: dict) -> None:
    if getattr(args, "log_refusal", False):
        out["logged"] = actions.log_refusal(
            resolved, args.action, out["target"], out["reason"], today=args.today,
            run_date=args.run_date)


# -- console ----------------------------------------------------------------

def run_actions(resolved, args) -> int:
    rows = []
    for name, info in approvals.ACTIONS.items():
        decision = approvals.decide(resolved, name, "(any)", today=args.today)
        rows.append({"action": name, "what": info["what"], "default": info["default"],
                     "mode": actions.mode_of(resolved.contract, name),
                     "allowed": decision.allowed, "code": decision.code,
                     "reason": decision.reason, "approval": decision.approval_id})
    if args.json:
        _say(json.dumps({"today": args.today, "actions": rows, "floor": approvals.FLOOR}))
        return 0
    for row in rows:
        _say(f"{row['action']} [{row['mode']}, default {row['default']}]: "
             f"{'allowed' if row['allowed'] else 'not allowed'}: {row['reason']}")
    _say("never, whatever the approvals say:")
    for name, sentence in approvals.FLOOR.items():
        _say(f"  {name}: {sentence}")
    return 0


def run_preview(resolved, args) -> int:
    out = _evaluate(resolved, args)
    if args.json:
        _say(json.dumps(out))
    else:
        _print_outcome(out)
        _print_procedure(out)
        _say("preview only: nothing was done")
    return out["code"]


def run_do(resolved, args) -> int:
    approvals.real_date_or_refuse(args.today)
    out = _evaluate(resolved, args)
    if not out["allowed"]:
        _refused(resolved, args, out)
        if args.json:
            _say(json.dumps(out))
        else:
            _print_outcome(out)
        _say(out["reason"], sys.stderr)
        return out["code"]
    code = 0
    if out["mode"] == "script":
        code = _perform(resolved, args, out)
    else:
        out["performed"] = False
        out["next"] = (f"console record {out['action']} --target {out['target']} "
                       "--result ok|failed --note N")
        if out["decision"]["owner_said"]:
            out["next"] += " --owner-said \"<the owner's words>\""
    if args.json:
        _say(json.dumps(out))
    else:
        _print_outcome(out)
        if out["performed"]:
            _say(f"done: {out['entry']['result']}: {out['entry']['note']}")
        elif out["mode"] == "script":
            _say(out["reason"], sys.stderr)
        else:
            _print_procedure(out)
            _say(f"then: {out['next']}")
    return code


def _perform(resolved, args, out: dict) -> int:
    """A script action that has already passed every check."""
    if out["action"] == indexnow.ACTION:
        sent = indexnow.ping(resolved, [out["target"]], today=args.today, run_date=args.run_date,
                             since=args.since,
                             changed_file=_input_path(args, args.changed_file),
                             owner_said=args.owner_said)
        out["performed"] = bool(sent["sent"])
        if not sent["sent"]:
            out.update(allowed=False, code=sent["code"], reason=sent["reason"])
            out["preconditions"] = sent["preconditions"]
            return sent["code"]
        out["entry"] = sent["sent"][0]
        return sent["code"]
    out["entry"] = actions.submit_sitemap(resolved, out, today=args.today,
                                          run_date=args.run_date)
    out["performed"] = True
    return 0 if out["entry"]["result"] == "ok" else 1


def run_record(resolved, args) -> int:
    """approvals.record decides again before it writes."""
    approvals.real_date_or_refuse(args.today)
    refusal = actions.floor_refusal(args.action)
    if refusal:
        out = {"action": args.action, "target": args.target, "code": 1, "reason": refusal}
    else:
        target = actions.target_of(resolved.contract, args.action, args.target or args.group,
                                   args.group)
        try:
            entry = approvals.record(
                resolved, args.action, target, args.result, approval_id=None,
                run_date=args.run_date, note=credentials.redact(args.note),
                at=actions.timestamp(args.today), owner_said=args.owner_said)
        except approvals.ApprovalRefused as exc:
            out = {"action": args.action, "target": target, "code": exc.code,
                   "reason": exc.decision.reason}
        else:
            if args.json:
                _say(json.dumps({"ok": True, "entry": entry}))
            else:
                _say(f"recorded: {entry['action']} {entry['target']} ({entry['result']})")
            return 0
    _refused(resolved, args, out)
    if args.json:
        _say(json.dumps({"ok": False, **out}))
    _say(f"not recorded: {out['reason']}", sys.stderr)
    return out["code"]


# -- indexnow ---------------------------------------------------------------

def run_ping(resolved, args) -> int:
    approvals.real_date_or_refuse(args.today)
    urls = list(args.url)
    if args.urls:
        urls += preconditions.read_url_file(_input_path(args, args.urls))
    out = indexnow.ping(resolved, urls, today=args.today, run_date=args.run_date,
                        since=args.since, changed_file=_input_path(args, args.changed_file),
                        owner_said=args.owner_said)
    if args.json:
        _say(json.dumps(out))
    else:
        for item in out["sent"]:
            _say(f"{item['result']}: {item['url']} ({item['note']})")
        for item in out["refused"]:
            _say(f"refused: {item['url']}: {item['reason']}")
        for item in out["preconditions"]:
            if item["level"] == "fail":
                _say(f"[FAIL] {item['id']}: {item['message']} ({item['evidence']})")
        _say(out["reason"])
    if out["code"]:
        _say(out["reason"], sys.stderr)
    return out["code"]


def run_check_key(resolved, args) -> int:
    host = (args.host or urlsplit(resolved.contract.url).hostname or "").lower()
    result = indexnow.check_key(resolved.contract, host)
    if args.json:
        _say(json.dumps({"ok": result["level"] != "fail", "findings": [result]}))
    else:
        _say(f"{result['message']}: {result['evidence']}")
    return 1 if result["level"] == "fail" else 0
