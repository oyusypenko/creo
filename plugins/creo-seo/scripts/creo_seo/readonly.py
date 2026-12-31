"""The read-only start: before the action plan is confirmed nothing outside changes.

Rules held here: the start is on while ``policy.read_only_until_plan`` is true
and the action plan was never confirmed (stage 4 of the path). Confirming it
once ends the start for good, so items a later baseline proposes do not bring
it back. What cannot be read counts as not confirmed.
"""

from __future__ import annotations

KEY = "read_only_until_plan"
# The actions that change something in a console, at a search engine or outside.
CHANGING = ("console.", "indexnow.", "market.")
LINE = "Read-only start: on until stage 4 is done"
_RULE = ("read-only start: until the action plan is confirmed (stage 4 of the path) the engine "
         "reads and prepares; nothing on the site, in a console or at the edge is changed.")
_LIFT = f"To lift it: confirm the action plan, or set policy.{KEY} = false in the contract"


def declared(contract) -> bool | None:
    """The contract's own value; None for a contract that does not have the key."""
    return contract.data.get("policy", {}).get(KEY)


def _confirmed_once(contract, today: str) -> bool:
    """Was there a moment, after the first finished baseline, with nothing left proposed?"""
    from . import actionplan, ledgers, ops

    done = [d for d in ops._run_dates(contract, today)
            if ops._load(contract, d, "baseline.json").get("finished_at")]
    if not done or actionplan.unanswered(contract, done[-1]):
        return False
    if contract.role_path("ledgers_dir") is None:
        return False
    history = ledgers.read_all(ledgers.path(contract, actionplan.LEDGER))
    awaited = {e["id"] for e in history if e.get("source_run") == done[-1]}
    state: dict[str, str] = {}
    for entry in history:
        state[entry["id"]] = entry["state"]
        awaited.discard(entry["id"])
        if not awaited and "proposed" not in state.values():
            return True
    return not history


def on(resolved, today: str) -> bool:
    if declared(resolved.contract) is not True:
        return False
    try:
        return not _confirmed_once(resolved.contract, today)
    except Exception:  # an unreadable file confirms nothing
        return True


def reason(resolved, today: str) -> str | None:
    """Why a change outside the repository is refused now; None when it is not."""
    if not on(resolved, today):
        return None
    from . import path

    number, title = path.current_before_fixes(resolved, today)
    return f"{_RULE} Now: stage {number}, {title}. {_LIFT}"


def action_reason(resolved, action: str, today: str) -> str | None:
    return reason(resolved, today) if action.startswith(CHANGING) else None


def mark(resolved, today: str, document: dict) -> list[str]:
    """Keep the state of a run in its state file; returns the line to print."""
    document.pop("read_only_start", None)
    if not on(resolved, today):
        return []
    document["read_only_start"] = LINE
    return [LINE]
