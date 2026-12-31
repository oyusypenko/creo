"""doctor: the action plan file, its ledger, whether its block is current, the phase."""

from __future__ import annotations

from .. import actionplan, ledgers
from ..doctor import Check


def checks(resolved, options: dict) -> list[Check]:
    contract = resolved.contract
    path = contract.role_path("action_plan")
    out: list[Check] = []
    if path is not None and not path.is_file():
        out.append(Check("plans.file", "warn", f"paths.action_plan is mapped but {path} does not "
                                               "exist; `actionplan render` creates it"))
    elif path is not None:
        out.append(Check("plans.file", "ok", "the action plan file exists"))
    try:
        ledger = None
        if contract.role_path("ledgers_dir") is not None:
            ledger = ledgers.path(contract, actionplan.LEDGER)
        if ledger is not None and ledger.is_file():
            broken = ledgers.check_lines(ledger, actionplan.LEDGER)
            if broken:
                return out + [Check("plans.ledger", "fail", "the action-items ledger does not "
                                                            "validate", broken[:10])]
            out.append(Check("plans.ledger", "ok", "the action-items ledger is valid"))
        if path is not None and path.is_file() and actionplan.items(contract):
            _, now, wanted = actionplan.rendered(contract)
            if now != wanted:
                out.append(Check("plans.render", "warn", "the action plan block is behind the "
                                                         "ledger; run `actionplan render`"))
        state = actionplan.progress(contract)
    except (ledgers.LedgerError, actionplan.ActionPlanError) as exc:
        return out + [Check("plans.ledger", "fail", str(exc))]
    out.append(Check("plans.phase", "ok", f"phase {state['phase']}: {state['verified']} of "
                                          f"{state['accepted']} accepted items verified"))
    return out
