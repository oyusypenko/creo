"""Setup states that look fine and are not: each function reports one kind.

Used by ``doctor``, by the baseline's contract step and by ``ops render``. A
file that cannot be read is said to be not read, never taken as fine.
"""

from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path

from . import cron, ledgers, migrate, rolestate, run_record, runstore
from .contract import CAPABILITIES, Contract

# -- the schedule against the cadence ----------------------------------------

_DAY_NAMES = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")


def _days_text(days: cron.Days) -> str:
    weekdays = [_DAY_NAMES[d] for d in sorted(days.weekdays, key=lambda d: (d - 1) % 7)]
    dates = "day(s) " + ", ".join(map(str, sorted(days.monthdays))) + " of the month"
    if len(days.weekdays) == 7 and len(days.monthdays) == 31:
        text = "every day"
    elif len(days.monthdays) == 31:
        text = ", ".join(weekdays)
    elif len(days.weekdays) == 7:
        text = dates
    else:
        text = f"{', '.join(weekdays)} {'and' if days.union else 'that fall on'} {dates}"
    if len(days.months) < 12:
        text += " in month(s) " + ", ".join(map(str, sorted(days.months)))
    return text


def _audit_schedule(contract: Contract, cadence: dict) -> list[tuple[str, str]]:
    """The re-audit's own job, when one is declared."""
    text = contract.schedule.get("audit_cron")
    if not text:
        return []
    days = cron.parse(text)
    if days is None:
        return [("schedule.audit_cron", f"schedule.audit_cron {text!r}: not read, it cannot be "
                                        "parsed, so it is not known when the re-audit runs")]
    if len(days.months) < 12 and cadence["audit_days"] <= 31:
        return [("schedule.audit_cron", f"the re-audit job skips months and cadence.audit_days "
                                        f"is {cadence['audit_days']}")]
    return []


def schedule(contract: Contract, cadence: dict) -> list[tuple[str, str]]:
    """(check name, message); nothing without a cron expression."""
    audit = _audit_schedule(contract, cadence)
    text = contract.schedule.get("cron")
    if not text:
        return audit
    days = cron.parse(text)
    if days is None:
        return [("schedule.cron", f"schedule.cron {text!r}: not read, it cannot be parsed, so "
                                  "it is not known which days the scheduled job runs")] + audit
    out = audit
    if cadence["daily"] and not days.every_day:
        out.append(("schedule.cron", f"the scheduled job runs only on {_days_text(days)}: the "
                    "daily watch, and any routine that falls due on another day, waits until "
                    "then; schedule the one daily job (`setup schedule-template --kind daily`) "
                    "or set cadence.daily = false"))
    wanted = cadence["weekly_day"]
    if cron.WEEKDAYS.index(wanted) not in days.weekdays:
        out.append(("schedule.weekly_day", f"the cron's weekdays do not include "
                    f"cadence.weekly_day ({wanted}): the job does not run on the day the weekly "
                    "run falls due"))
    return out


# -- modules without what they read ------------------------------------------

# module -> (capability it needs, what is not read without it)
MODULE_NEEDS = {
    "edge": (("edge_config", "the baseline's edge step is not read and the edge checks have no "
                             "configuration to judge"),),
    "offsite": (("ai_panel", "the panel columns of the run record stay empty and `geo listings` "
                             "has no cited sites from answers"),
                ("links", "catalog entry TRU-01 (few linking domains) is not applicable")),
    "assistant-surface": (("assistant_usage", "assistant calls and errors are not read"),),
    "programmatic": (("url_inspection", "indexed_sample.<family> stays empty and `families "
                                        "coverage` is unavailable"),),
    "gated-content": (("crawler_logs", "catalog entry CRW-04 is not applicable"),),
}
_PORT_OF = {"assistant_usage": "assistant_usage", "crawler_logs": "crawler_summary"}


def _readable(contract: Contract, capability: str) -> bool:
    port = _PORT_OF.get(capability)
    return run_record.declared(contract, capability) or bool(port and contract.adapter(port))


def modules(contract: Contract) -> list[tuple[str, str]]:
    out = []
    for module, needs in MODULE_NEEDS.items():
        if not contract.has_module(module):
            continue
        out += [(f"modules.{module}.{need}", f"module {module} is on and sources.{need} is not "
                 f"declared: {consequence}")
                for need, consequence in needs if not _readable(contract, need)]
    mapped = contract.role_path("prompt_panel") is not None
    source = contract.source("ai_panel")
    if mapped and source is None:
        out.append(("modules.prompt_panel.ai_panel", "paths.prompt_panel is mapped and "
                    "sources.ai_panel is not declared: `panel plan` is unavailable, so the "
                    "prompts are never asked"))
    if not mapped and source is not None and source.get("access", "none") != "none":
        out.append(("modules.ai_panel.prompt_panel", "sources.ai_panel is declared and "
                    "paths.prompt_panel is not mapped: there is no panel to ask, the panel "
                    "commands are unavailable"))
    return out


def undecided_modules(contract: Contract) -> list[tuple[str, str]]:
    """(check name, key to add) for the gaps nobody has answered yet.

    A source declared with access ``none`` is an answer: the owner does without.
    """
    out = []
    for name, _ in modules(contract):
        need = name.rsplit(".", 1)[1]
        if need == "prompt_panel":
            out.append((name, "paths.prompt_panel"))
        elif contract.source(need) is None:
            out.append((name, f"sources.{need}"))
    return out


# -- sources read in a browser -------------------------------------------------

def unattended(contract: Contract) -> str | None:
    """For a scheduled project: what only a signed-in browser can read."""
    if not contract.schedule:
        return None
    names = [c for c in CAPABILITIES
             if (contract.source(c) or {}).get("access") in ("browser", "mcp")]
    if not names:
        return None
    return (f"Read in a browser or through a connected server: {', '.join(names)}. A scheduled "
            "run with nobody present reads these only if a signed-in browser is available to it; "
            "otherwise each is recorded as not read")


# -- history the engine's files do not hold ------------------------------------

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DATE_HEADER = re.compile(r"date|day|week", re.IGNORECASE)
_PROMPT_NAME = re.compile(r"prompt|panel|visibility", re.IGNORECASE)


def _relative(contract: Contract, path: Path) -> str:
    return path.relative_to(contract.root).as_posix() \
        if path.is_relative_to(contract.root) else path.name


def _dated_rows(path: Path) -> int:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows:
        return 0
    columns = [i for i, name in enumerate(rows[0]) if _DATE_HEADER.search(name)]
    return sum(any(i < len(row) and _DATE.match(row[i].strip()) for i in columns)
               for row in rows[1:])


def _runs_folder(contract: Contract) -> Path | None:
    try:
        folder = runstore.runs_dir(contract)
    except runstore.RunStoreError:
        return None
    return folder if folder.is_dir() else None


def run_history(contract: Contract) -> list[tuple[str, str, str]]:
    """(check name, message, file) when another table holds the earlier rows."""
    record, folder = contract.role_path("run_record"), _runs_folder(contract)
    if record is None or folder is None:
        return []
    try:
        rows = run_record.read(record) if record.is_file() else []
    except run_record.RecordError:
        return []       # doctor's run.record check says it is broken
    if any(r.get("run_state") != "paused" for r in rows):
        return []
    out = []
    for path in sorted(folder.glob("*.csv")):
        if path.resolve() == record.resolve():
            continue
        name = _relative(contract, path)
        try:
            count = _dated_rows(path)
        except (OSError, UnicodeDecodeError, csv.Error):
            out.append(("run.history", f"{name}: not read, so it is not known whether it holds "
                        "rows the run record lacks", name))
            continue
        if not count:
            continue
        covering = [m["id"] for m in migrate.status(contract.root) if m["applies"]]
        how = f"`migrate propose` covers it (migration {covering[0]})" if covering else \
            "map the columns by hand (the contract document has the column list)"
        out.append(("run.history", f"{name} holds {count} dated row(s) that the run record does "
                    "not: week-over-week alarms and verdict baselines have no earlier row until "
                    f"they are carried over; {how}", name))
    return out


def changes_history(contract: Contract) -> list[tuple[str, str, str]]:
    """A written history beside an empty changes ledger."""
    if rolestate.state(contract, "history") != "written":
        return []
    try:
        if ledgers.read_all(ledgers.path(contract, "changes")):
            return []
    except ledgers.LedgerError:
        return []       # unmapped or broken: ledgers.parse says so
    return [("changes.history", "the history file has content and the changes ledger is empty: "
             "register every change that is still being measured (`changes open` with `--live`) "
             "before the first weekly gate, or the gate will not hold its family",
             _relative(contract, contract.role_path("history")))]


def unmapped_prompts(contract: Contract) -> list[str]:
    """Files that look like a prompt list while paths.prompt_panel is not mapped."""
    if contract.role_path("prompt_panel") is not None:
        return []
    plan = contract.role_path("plan")
    folders = [_runs_folder(contract), plan.parent if plan else None]
    found = {p for folder in folders if folder is not None and folder.is_dir()
             for p in folder.iterdir()
             if p.is_file() and p.suffix.lower() in (".md", ".toml", ".txt")
             and _PROMPT_NAME.search(p.stem)}
    return sorted(_relative(contract, p) for p in found)


# -- the pause reason ----------------------------------------------------------

_STEP_TOKEN = re.compile(r"\b[A-Z]\d+\b|\b(?i:step|phase|stage)\s+\d+")


def pause_message(contract: Contract, today: date) -> str:
    paused = contract.schedule
    since, reason = str(paused.get("paused_date")), str(paused.get("paused_reason"))
    try:
        age = f" ({max((today - date.fromisoformat(since)).days, 0)} days)"
    except ValueError:
        age = ""
    note = "; the reason names a step or document that the engine cannot check" \
        if _STEP_TOKEN.search(reason) else ""
    return f"paused since {since}{age}: {reason}{note}"
