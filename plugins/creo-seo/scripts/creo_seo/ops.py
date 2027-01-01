"""The operating plan: which routines are due, and the routine block of the plan file.

Rules held here: a paused project has nothing due; a routine is due from the
record it leaves (daily ledger line, run record row, stored panel report,
finished baseline), never from a schedule that may not have run. ``render``
writes only between its two markers, and the same input gives the same bytes.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from . import actionplan, approvals, market, readonly, run_record, runstore, setup_gaps
from .contract import CAPABILITIES, Contract

ROUTINES = ("daily", "weekly", "panel", "baseline", "recheck")
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
LATE_AFTER_DAYS = 8      # a newest row this old makes the weekly run due on any day
START = "<!-- creo:routine:start -->"
END = "<!-- creo:routine:end -->"
CONSOLE_PREFIXES = ("console.", "indexnow.")


class OpsError(Exception):
    """``code`` is the exit code: 1 refused, 3 unavailable."""

    def __init__(self, message: str, code: int = 1):
        self.code = code
        super().__init__(message)


def cadence(resolved) -> dict:
    return resolved.effective["cadence"]


# -- what has run ------------------------------------------------------------

def _run_dates(contract: Contract, today: str) -> list[str]:
    """Dates of the run folders up to today, newest first."""
    try:
        base = runstore.runs_dir(contract)
    except runstore.RunStoreError:
        return []
    if not base.is_dir():
        return []
    found = []
    for path in base.iterdir():
        try:
            if path.is_dir() and runstore.check_date(path.name) <= today:
                found.append(path.name)
        except runstore.RunStoreError:
            continue
    return sorted(found, reverse=True)


def _load(contract: Contract, run_date: str, relative: str) -> dict:
    """A stored document; an unreadable one counts as not there."""
    try:
        found = runstore.load_json(contract, run_date, relative)
    except (OSError, runstore.RunStoreError):
        return {}
    return found if isinstance(found, dict) else {}


def last_panel(contract: Contract, today: str) -> str | None:
    """The latest run whose panel report holds at least one sampled answer."""
    for run_date in _run_dates(contract, today):
        rows = _load(contract, run_date, "readings/ai_panel.json").get("rows") or []
        if any(row.get("n") for row in rows):
            return run_date
    return None


def last_baseline(contract: Contract, today: str) -> str | None:
    """The newest finished audit: the first baseline or a re-audit."""
    for run_date in _run_dates(contract, today):
        if _load(contract, run_date, "baseline.json").get("finished_at"):
            return run_date
    return None


def _rows(contract: Contract, today: str) -> list[dict]:
    path = contract.role_path("run_record")
    if path is None or not path.is_file():
        return []
    return [r for r in run_record.read(path) if r.get("run_date", "") <= today]


def panel_configured(contract: Contract) -> bool:
    """A source declared absent wins over a mapped prompt file."""
    if contract.source("ai_panel") is not None:
        return run_record.declared(contract, "ai_panel")
    return contract.role_path("prompt_panel") is not None


def _age(today: str, earlier: str) -> int:
    return (date.fromisoformat(today) - date.fromisoformat(earlier)).days


# -- due ---------------------------------------------------------------------

def _daily_due(resolved, today: str) -> str | None:
    from . import daily

    if not cadence(resolved)["daily"]:
        return None
    if any(line["date"] == today for line in daily.lines(resolved.contract)):
        return None
    return "no daily line for today"


def _weekly_due(resolved, today: str) -> str | None:
    rows = _rows(resolved.contract, today)
    newest = max((r["run_date"] for r in rows), default=None)
    if newest == today:
        return None
    if newest and _age(today, newest) >= LATE_AFTER_DAYS:
        return f"late: the newest run row is {_age(today, newest)} days old ({newest})"
    day = cadence(resolved)["weekly_day"]
    if WEEKDAYS[date.fromisoformat(today).weekday()] == day:
        return f"today is the weekly day ({day}) and there is no row for today"
    return None


def _panel_due(resolved, today: str) -> str | None:
    if not panel_configured(resolved.contract):
        return None
    last = last_panel(resolved.contract, today)
    if last is None:
        return "no panel report yet"
    if _age(today, last) >= cadence(resolved)["panel_days"]:
        return f"the last panel report is {_age(today, last)} days old ({last})"
    return None


def _baseline_due(resolved, today: str) -> str | None:
    """The first baseline is done once; the repeat is the re-audit."""
    if last_baseline(resolved.contract, today) is None:
        return "first: no finished baseline exists"
    return None


def _recheck_due(resolved, today: str) -> str | None:
    last = last_baseline(resolved.contract, today)
    if last and _age(today, last) >= cadence(resolved)["audit_days"]:
        return f"the last finished audit is {_age(today, last)} days old ({last})"
    return None


def own_audit_job(contract: Contract) -> bool:
    return bool(contract.schedule.get("audit_cron"))


def audit_late(resolved, today: str) -> bool:
    last = last_baseline(resolved.contract, today)
    return bool(last) and _age(today, last) >= cadence(resolved)["audit_days"] + LATE_AFTER_DAYS


_DUE = {"daily": _daily_due, "weekly": _weekly_due, "panel": _panel_due,
        "baseline": _baseline_due, "recheck": _recheck_due}


def due(resolved, today: str) -> dict:
    """``{"paused": reason}`` alone when paused; else what is due and why."""
    contract = resolved.contract
    if contract.schedule.get("paused"):
        return {"paused": str(contract.schedule.get("paused_reason"))}
    found = [{"routine": name, "reason": reason} for name in ROUTINES
             if (reason := _DUE[name](resolved, today))]
    reason = market.due_reason(contract, today)
    if reason:
        found.append({"routine": "market", "reason": reason})
    again = [r for r in found if r["routine"] == "recheck"]
    found = [r for r in found if r["routine"] != "recheck"]
    if again and not own_audit_job(contract):
        found += again  # the last routine of the daily job
    elif again and audit_late(resolved, today):
        found.append({"routine": "recheck", "report_only": True,
                      "reason": f"late, its own job (schedule.audit_cron) did not run: "
                                f"{again[0]['reason']}"})
    return {"today": today, "due": found, "phase": actionplan.phase(contract),
            "fix_batch": fix_batch_size(resolved)}


def fix_batch_size(resolved) -> int:
    """How many items the next fix batch holds (the rule of ``actionplan next``)."""
    return len(actionplan.next_batch(resolved.contract)["items"])


def next_dates(resolved, today: str) -> dict[str, str]:
    """When each routine that is on falls due next; today when it is due now."""
    contract = resolved.contract
    values, day = cadence(resolved), date.fromisoformat(today)
    out = {}
    if values["daily"]:
        out["daily"] = today if _daily_due(resolved, today) else str(day + timedelta(days=1))
    ahead = (WEEKDAYS.index(values["weekly_day"]) - day.weekday()) % 7 or 7
    out["weekly"] = today if _weekly_due(resolved, today) else str(day + timedelta(days=ahead))
    audited = last_baseline(contract, today) is not None
    for name, last, days, applies in (
            ("panel", last_panel, "panel_days", panel_configured(contract)),
            ("baseline", last_baseline, "audit_days", not audited),
            ("recheck", last_baseline, "audit_days", audited)):
        if applies:
            found = last(contract, today)
            out[name] = today if _DUE[name](resolved, today) or not found \
                else str(date.fromisoformat(found) + timedelta(days=values[days]))
    return out


# -- render ------------------------------------------------------------------

def _approved(resolved, today: str) -> list[str]:
    """Actions with an approval record that counts today."""
    records = approvals.load(resolved.contract)
    return [a for a in approvals.ACTIONS if approvals.valid_for(records, a, today)]


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def routine_rows(resolved, today: str) -> list[tuple[str, str, str, str]]:
    """(routine, when, what it does, what it may do without the owner)."""
    contract = resolved.contract
    values = cadence(resolved)
    approved = _approved(resolved, today)
    declared = [c for c in CAPABILITIES if run_record.declared(contract, c)]
    search = contract.source("algorithm_updates") or {}

    watches = ["the deploy check", "changes past their grading date", "fixes not yet verified"]
    if "outcomes" in declared:
        watches.insert(0, "conversions")
    if search.get("access") != "none":
        watches.append("search updates")
    may_daily = "watch and report"
    if "indexnow.ping" in approved:
        may_daily += "; ping IndexNow with changed URLs (approved)"

    readings = ", ".join(c for c in declared if c != "ai_panel"
                         and c != "market_keywords") or "no declared source"
    console = [a for a in approved if a.startswith(CONSOLE_PREFIXES)]
    may_weekly = "open a pull request or landing request; the owner merges"
    may_weekly += f"; approved actions: {', '.join(console)}" if console else \
        "; no console action is approved"

    if not panel_configured(contract):
        panel_when, may_panel = "not configured", "nothing"
    else:
        panel_when = f"every {values['panel_days']} days"
        allowed = approvals.decide(resolved, "panel.run", "panel", today=today).allowed
        may_panel = "ask the panel" if allowed else "nothing: needs the owner's yes"

    rows = [
        ("daily", "every day" if values["daily"] else "off (cadence.daily = false)",
         "watch: " + ", ".join(watches), may_daily if values["daily"] else "nothing"),
        ("weekly", f"every {WEEKDAY_NAMES[WEEKDAYS.index(values['weekly_day'])]}",
         f"read {readings}; grade due changes; at most "
         f"{resolved.effective['policy']['changes_per_run']} experiment(s); report open fixes",
         may_weekly),
        ("panel", panel_when, "ask the AI prompt panel and report mention and citation rates",
         may_panel),
        ("re-audit", f"every {values['audit_days']} days"
         + (", its own job" if own_audit_job(contract) else ", by the daily job"),
         "run every audit step again and compare with the last register",
         "read and record; accept nothing"),
    ]
    if readonly.on(resolved, today):
        rows = [(*row[:3], "read and report; nothing outside the repository may change yet")
                for row in rows]
    return rows


def block(resolved, today: str) -> str:
    """The generated block, markers included."""
    out = [START]
    if resolved.contract.schedule.get("paused"):
        out.append(f"Paused: {_cell(resolved.contract.schedule.get('paused_reason'))}. "
                   "No routine runs.")
        out.append("")
    out += ["| Routine | When | What it does | Without the owner it may |", "|---|---|---|---|"]
    out += ["| " + " | ".join(_cell(c) for c in row) + " |"
            for row in routine_rows(resolved, today)]
    sentence = setup_gaps.unattended(resolved.contract)
    if sentence:
        out += ["", f"{sentence}."]
    return "\n".join([*out, END])


def render(resolved, today: str) -> dict:
    path = resolved.contract.role_path("plan")
    if path is None:
        raise OpsError("paths.plan is not mapped in the contract", code=3)
    try:
        old = path.read_bytes().decode("utf-8") if path.exists() else ""
    except (OSError, UnicodeDecodeError) as exc:
        raise OpsError(f"cannot read {path}: {type(exc).__name__}") from None
    new = actionplan.place_block(old, block(resolved, today), START, END)
    if new != old:
        runstore.write_atomic(path, new.encode("utf-8"))
    return {"path": str(path), "changed": new != old}


# -- status ------------------------------------------------------------------

def status(resolved, today: str) -> dict:
    from . import daily

    contract = resolved.contract
    rows = _rows(contract, today)
    days = [line["date"] for line in daily.lines(contract) if line["date"] <= today]
    alarms = (rows[-1].get("alarms") or "") if rows else ""
    return {
        "today": today,
        "paused": contract.schedule.get("paused_reason") if contract.schedule.get("paused")
        else None,
        "last": {"daily": max(days, default=None),
                 "weekly": rows[-1]["run_date"] if rows else None,
                 "panel": last_panel(contract, today),
                 "baseline": last_baseline(contract, today)},
        "phase": actionplan.phase(contract),
        "action_plan": actionplan.progress(contract),
        "open_alarms": [a for a in alarms.split(";") if a and a != "none"],
    }
