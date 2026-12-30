"""doctor: the run record validates, the pause state, and the age of the last run."""

from __future__ import annotations

from datetime import date, datetime, timezone

from .. import run_record
from ..doctor import Check

STALE_AFTER_DAYS = 10


def _record_checks(contract) -> tuple[Check, list[dict]]:
    path = contract.role_path("run_record")
    if path is None:
        return Check("run.record", "skip", "no paths.run_record in the contract"), []
    if not path.is_file():
        return Check("run.record", "warn", f"no run record yet: {path}"), []
    # An unexplained empty cell is refused when a row is written; here it may
    # only mean that a source was declared after that row.
    problems = run_record.validate(path, contract, strict_latest=False)
    errors = [f"{p.path}: {p.message}" for p in problems if p.level == "error"]
    if errors:
        return Check("run.record", "fail", "the run record is not valid", errors[:20]), []
    warnings = [f"{p.path}: {p.message}" for p in problems]
    rows = run_record.read(path)
    if warnings:
        return Check("run.record", "warn", f"{len(rows)} rows, with unexplained empty cells",
                     warnings[:20]), rows
    return Check("run.record", "ok", f"{len(rows)} rows, valid"), rows


def _pause_check(contract) -> Check:
    schedule = contract.schedule
    if not schedule.get("paused"):
        return Check("run.pause", "ok", "the schedule is not paused")
    return Check("run.pause", "warn",
                 f"paused since {schedule.get('paused_date')}: {schedule.get('paused_reason')}",
                 ["To lift it, set paused = false under [schedule] in the contract."])


def _last_run_check(rows: list[dict], today: date) -> Check:
    if not rows:
        return Check("run.last", "warn", "no run has been recorded")
    last = rows[-1]
    age = (today - date.fromisoformat(last["run_date"])).days
    message = f"last run {last['run_date']} ({last['run_state']}), {age} days ago"
    return Check("run.last", "warn" if age > STALE_AFTER_DAYS else "ok", message)


def checks(resolved, options: dict) -> list[Check]:
    contract = resolved.contract
    record, rows = _record_checks(contract)
    wanted = options.get("today")
    today = date.fromisoformat(wanted) if wanted else datetime.now(timezone.utc).date()
    return [record, _pause_check(contract), _last_run_check(rows, today)]
