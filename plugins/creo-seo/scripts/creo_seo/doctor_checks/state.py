"""Doctor checks for the approvals file, the ledgers and the verdicts due."""

from __future__ import annotations

from datetime import date, timedelta

from .. import approvals, ledgers, verdict
from ..doctor import Check


def checks(resolved, options: dict) -> list[Check]:
    today = options.get("today") or ledgers.today_utc()
    found = [_approvals(resolved.contract)]
    if resolved.contract.role_path("ledgers_dir") is None:
        found.append(Check("ledgers.parse", "skip", "paths.ledgers_dir is not mapped"))
        return found
    parsed = _ledgers(resolved.contract)
    found.append(parsed)
    if parsed.status == "ok":
        found += [_due(resolved, today), _verdicts(resolved),
                  _session_permissions(resolved.contract, today)]
    return found


def _approvals(contract) -> Check:
    path = contract.role_path("approvals")
    if path is None or not path.exists():
        return Check("approvals.parse", "skip", "no approvals file")
    try:
        records = approvals.load(contract)
    except approvals.ApprovalsError as exc:
        return Check("approvals.parse", "fail", str(exc))
    bad = [f"{r.get('id', '(no id)')}: {p}" for r in records for p in r["problems"]]
    if bad:
        return Check("approvals.parse", "warn", "approval records that never match", bad)
    return Check("approvals.parse", "ok", f"{len(records)} approval records parse")


def _ledgers(contract) -> Check:
    problems: list[str] = []
    for name in ledgers.NAMES:
        try:
            problems += ledgers.check_lines(ledgers.path(contract, name), name)
        except ledgers.LedgerError as exc:
            problems.append(str(exc))
    if problems:
        return Check("ledgers.parse", "fail", "a ledger has lines that cannot be used", problems)
    return Check("ledgers.parse", "ok", "ledgers parse")


def _due(resolved, today: str) -> Check:
    ids = [c["id"] for c in verdict.due(resolved, today)]
    if ids:
        return Check("changes.due", "warn",
                     f"changes past their grading date without a verdict: {', '.join(ids)}", ids)
    return Check("changes.due", "ok", "no change is waiting for a verdict")


def _verdicts(resolved) -> Check:
    data = verdict.summary(resolved)
    detail = [f"{level}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
              for level, counts in sorted(data["by_evidence"].items())]
    if "fixes" in data:
        detail.append("fixes: " + ", ".join(f"{k} {v}" for k, v in data["fixes"].items()))
    return Check("changes.verdicts", "ok", f"{data['judged']} judged changes", detail)


SESSION_DAYS = 90


def _session_permissions(contract, today: str) -> Check:
    """How often the owner's in-session yes replaced a standing approval."""
    since = (date.fromisoformat(today) - timedelta(days=SESSION_DAYS)).isoformat()
    ran = [e for e in ledgers.read_all(ledgers.path(contract, "console-actions"))
           if e.get("approval") == "session" and e.get("result") != "refused"
           and since < str(e.get("at", ""))[:10] <= today]
    return Check("approvals.session", "ok",
                 f"{len(ran)} ledger actions of the last {SESSION_DAYS} days ran on a session "
                 "permission")
