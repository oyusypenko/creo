"""The daily run: watch and report.

Rules held here: the daily run never opens a change, never edits a project file
outside its run folder and the daily ledger, and performs no external action.
A watch that cannot run is ``not_read`` (nothing is set up for it, or there is
nothing to read yet) or ``unavailable`` (it is set up and failed), with the
reason, and never ``ok``. A paused project is not requested at all. One ledger
line per date; a second one needs ``replace``.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import credentials, ledgers, ops, ports, readonly, run_record, runstore, sources, verdict
from .contract import Contract

LEDGER = "daily.jsonl"
FIX_COMMAND = "/creo-seo:baseline-ship-fixes"
STATE_FILE = "daily.json"
CHECKS_FILE = "checks/daily.json"
WATCHES = ("conversions", "deploy", "search_updates", "changes_due", "fixes_unverified")
UPDATE_DAYS = 7          # a ranking update that ran in the last week is news
DEPLOY_SAMPLE = 3        # the default of `site verify`
DEPLOY_MAX_URLS = 500_000


class DailyRefused(Exception):
    """Nothing was written."""

    code = 1


def ledger_path(contract: Contract) -> Path:
    directory = contract.role_path("ledgers_dir")
    if directory is None:
        raise ledgers.LedgerError("paths.ledgers_dir is not mapped in the contract", code=3)
    return directory / LEDGER


def lines(contract: Contract) -> list[dict]:
    """The current line of every date, oldest first."""
    if contract.role_path("ledgers_dir") is None:
        return []
    found = ledgers.current(ledger_path(contract), key="date")
    return [found[key] for key in sorted(found)]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _paused_note(contract: Contract) -> str:
    return (f"{contract.schedule.get('paused_reason')} "
            f"(since {contract.schedule.get('paused_date')})")


def _is_unattended(contract: Contract, today: str) -> bool:
    """What the ledger line of this run date says."""
    saved = None
    if contract.role_path("runs_dir") or contract.role_path("run_record"):
        saved = runstore.load_json(contract, today, STATE_FILE)
    return (os.environ.get("CREO_SEO_UNATTENDED") == "1"
            or bool((saved or {}).get("unattended")))


# -- start -------------------------------------------------------------------

def _plan(contract: Contract) -> dict[str, dict]:
    """What will be checked and why something will not."""
    def entry(reason: str | None) -> dict:
        return {"will_check": reason is None, "reason": reason}

    ledgers_reason = (None if contract.role_path("ledgers_dir")
                      else "paths.ledgers_dir is not mapped")
    updates = contract.source("algorithm_updates") or {}
    return {
        "conversions": entry(None if run_record.declared(contract, "outcomes")
                             else "outcomes is not declared in the contract"),
        "deploy": entry(None),
        "search_updates": entry("algorithm_updates is declared absent"
                                if updates.get("access") == "none" else None),
        "changes_due": entry(ledgers_reason),
        "fixes_unverified": entry(ledgers_reason),
    }


def start(resolved, today: str, *, unattended: bool = False) -> dict:
    contract = resolved.contract
    mark = runstore.unattended_mark(contract, today, STATE_FILE, unattended)
    unattended = mark["unattended"]
    if contract.schedule.get("paused"):
        recorded = False
        if contract.role_path("ledgers_dir") and \
                not any(line["date"] == today for line in lines(contract)):
            _append(contract, today, "paused", {}, [], [], unattended, _paused_note(contract))
            recorded = True
        return {"run_date": today, "paused": _paused_note(contract), "recorded": recorded}
    runstore.run_dir(contract, today, create=True)
    state = {"run_date": today, "engine_version": resolved.engine_version,
             **mark, "checks": _plan(contract), "unread_ports": ports.unread(contract, "daily")}
    readonly.mark(resolved, today, state)
    runstore.save_json(contract, today, STATE_FILE, state)
    return {**state, "paused": None}


# -- watches -----------------------------------------------------------------

def _finding(ident: str, level: str, message: str, evidence: str,
             catalog_id: str | None = None) -> dict:
    return {"id": ident, "catalog_id": catalog_id, "level": level, "family": None,
            "state": "measured", "evidence": credentials.redact(evidence),
            "message": credentials.redact(message)}


def _watch(state: str, reason: str | None = None, findings: list[dict] | None = None) -> dict:
    return {"state": state, "reason": credentials.redact(reason) if reason else None,
            "findings": findings or []}


def _found(findings: list[dict], reason: str | None = None) -> dict:
    return _watch("attention" if findings else "ok", reason, findings)


def _conversions(resolved, today: str, **_) -> dict:
    """``stats watch``. Unreadable conversions are never ok."""
    from .stats import watch

    if not run_record.declared(resolved.contract, "outcomes"):
        return _watch("not_read", "outcomes is not declared in the contract")
    alerts = [a for a in watch.run(resolved, today)["alerts"] if a["state"] != "not_checked"]
    findings = [_finding(f"daily.conversions.{a['id']}", "fail", a["detail"], "stats watch")
                for a in alerts if a["state"] == "open"]
    unknown = [f"{a['id']}: {a['detail']}" for a in alerts if a["state"] == "unknown"]
    reason = "; ".join(dict.fromkeys(unknown)) or None
    if findings:
        return _watch("attention", reason, findings)
    if len(unknown) == len(alerts):
        return _watch("unavailable", reason or "stats watch judged no rule")
    if any(a["id"] in ("conversions_down", "tracking_broken") and a["state"] == "unknown"
           for a in alerts):
        return _watch("not_read", reason)
    return _watch("ok", reason)


def _deploy(resolved, today: str, *, base: str | None = None, **_) -> dict:
    """The deploy check of ``site verify``, run in this process."""
    from .commands import site

    contract = resolved.contract
    args = argparse.Namespace(contract=str(contract.path), cwd=None, base=base, json=True,
                              sample=DEPLOY_SAMPLE, max_urls=DEPLOY_MAX_URLS,
                              today=date.fromisoformat(today), save=False)
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        site.run_verify(args)
    document = json.loads(buffer.getvalue())
    findings, failed = [], False
    for item in document["findings"]:
        if item["level"] not in ("fail", "warn"):
            continue
        failed = failed or item["level"] == "fail"
        ident = f"daily.deploy:{item['id'] or '-'}:{item['url'] or item['message']}"
        findings.append(_finding(ident, item["level"], item["message"],
                                 item["url"] or f"site verify of {document['base']}", item["id"]))
    return _watch("attention" if failed else "ok", None, findings)


def _search_updates(resolved, today: str, *, updates_file: Path | None = None, **_) -> dict:
    from .collectors import BadInput, Unavailable, search_status

    since = date.fromisoformat(today) - timedelta(days=UPDATE_DAYS)
    try:
        sources.declared_access(resolved.contract, "algorithm_updates")
    except Unavailable as exc:
        return _watch("not_read", str(exc))
    try:
        reading = (search_status.from_file(updates_file, since) if updates_file
                   else search_status.pull(resolved, since))
    except (Unavailable, BadInput) as exc:
        return _watch("unavailable", str(exc))
    return _found([_finding(f"daily.search_updates:{row['start']}:{row['name']}", "info",
                            f"ranking update {row['name']}: {row['start']} to "
                            f"{row['end'] or 'open'}", reading["source"])
                   for row in reading["rows"] if row["start"] <= today])


def _is_fix(change: dict) -> bool:
    return change.get("class") == "fix"


def _changes_due(resolved, today: str, **_) -> dict:
    """Experiments past their grading date; fixes have their own watch."""
    if resolved.contract.role_path("ledgers_dir") is None:
        return _watch("not_read", "paths.ledgers_dir is not mapped")
    return _found([_finding(f"daily.changes_due:{c['id']}", "warn",
                            f"change {c['id']} on {c.get('family')} is due for a verdict since "
                            f"{c.get('grade_on')}", "changes ledger")
                   for c in verdict.due(resolved, today) if not _is_fix(c)])


def _fixes_unverified(resolved, today: str, **_) -> dict:
    if resolved.contract.role_path("ledgers_dir") is None:
        return _watch("not_read", "paths.ledgers_dir is not mapped")
    return _found([_finding(f"daily.fixes_unverified:{c['id']}", "warn",
                            f"fix {c['id']} on {c.get('family')} is live since {c.get('live')} "
                            f"and not verified: run {FIX_COMMAND}", "changes ledger")
                   for c in verdict.changes(resolved)
                   if _is_fix(c) and c.get("verdict") is None and not verdict.is_withdrawn(c)
                   and verdict.is_live(c, today)])


_RUN = {"conversions": _conversions, "deploy": _deploy, "search_updates": _search_updates,
        "changes_due": _changes_due, "fixes_unverified": _fixes_unverified}


def check(resolved, today: str, *, base: str | None = None,
          updates_file: Path | None = None) -> dict:
    """Run every watch and write ``checks/daily.json``."""
    contract = resolved.contract
    if contract.schedule.get("paused"):
        return {"run_date": today, "paused": _paused_note(contract), "watches": {},
                "findings": [], "attention": []}
    watches, findings, attention = {}, [], []
    for name in WATCHES:
        try:
            found = _RUN[name](resolved, today, base=base, updates_file=updates_file)
        except Exception as exc:  # one broken watch must not hide the others
            found = _watch("unavailable", f"{type(exc).__name__}: {exc}")
        watches[name] = {"state": found["state"], "reason": found["reason"]}
        findings += found["findings"]
        if found["state"] == "attention":
            attention += [f["id"] for f in found["findings"]
                          if name != "deploy" or f["level"] == "fail"]
        elif found["state"] == "unavailable":
            ident = f"daily.{name}.unavailable"
            findings.append(_finding(ident, "warn", f"the {name} watch could not run: "
                                     f"{found['reason']}", "daily check"))
            attention.append(ident)
    document = {"generated_at": _now(), "run_date": today, "paused": None, "watches": watches,
                "findings": findings, "attention": list(dict.fromkeys(attention))}
    runstore.save_json(contract, today, CHECKS_FILE, document)
    return document


# -- record and status -------------------------------------------------------

def _append(contract, today: str, state: str, watches: dict, attention: list, due: list,
            unattended: bool, note: str | None) -> dict:
    line = {"date": today, "at": _now(), "state": state, "watches": watches,
            "attention": attention, "due": due, "unattended": unattended,
            "note": credentials.redact(note) if note else None}
    ledgers.append(ledger_path(contract), line, "daily")
    return line


def record(resolved, today: str, *, note: str | None = None, replace: bool = False) -> dict:
    """Append this run's line, built from ``checks/daily.json``."""
    contract = resolved.contract
    path = ledger_path(contract)
    paused = bool(contract.schedule.get("paused"))
    checks = None if paused else runstore.load_json(contract, today, CHECKS_FILE)
    if not paused and checks is None:
        raise DailyRefused(f"no checks of {today} to record; run: daily check")
    with ledgers.locked(path.parent):
        if not replace and any(line["date"] == today for line in lines(contract)):
            raise DailyRefused(f"a daily line of {today} exists; --replace records it again")
        unattended = _is_unattended(contract, today)
        if paused:
            return _append(contract, today, "paused", {}, [], [], unattended,
                           note or _paused_note(contract))
        watches = {name: w["state"] for name, w in checks["watches"].items()}
        broken = any(s in ("attention", "unavailable") for s in watches.values())
        due = [r["routine"] for r in ops.due(resolved, today).get("due", [])
               if r["routine"] != "daily"]
        return _append(contract, today, "attention" if broken else "ok", watches,
                       checks["attention"], due, unattended, note)


def status(resolved, days: int = 7) -> list[dict]:
    return lines(resolved.contract)[-days:] if days > 0 else []
