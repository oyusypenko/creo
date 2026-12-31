"""doctor: setup states that look fine and are not (creo_seo.setup_gaps)."""

from __future__ import annotations

from .. import baseline, ops, runstore, setup_gaps
from ..doctor import Check


def checks(resolved, options: dict) -> list[Check]:
    contract = resolved.contract
    out = [Check(name, "warn", message) for name, message in
           setup_gaps.schedule(contract, resolved.effective["cadence"])]
    out += [Check(name, "warn", message) for name, message in setup_gaps.modules(contract)]
    try:    # any finished baseline, whatever its date
        finished = ops.last_baseline(contract, "9999-12-31")
    except runstore.RunStoreError:
        finished = None
    unread = [] if finished else baseline.unread_at_start(contract)
    if unread:
        out.append(Check("baseline.steps", "info", f"{len(unread)} baseline step(s) will start "
                         "as not_read", [f"{step}: {reason}" for step, reason in unread]))
    sentence = setup_gaps.unattended(contract)
    if sentence:
        out.append(Check("schedule.unattended", "info", sentence))
    for name, message, _ in (setup_gaps.run_history(contract)
                             + setup_gaps.changes_history(contract)):
        out.append(Check(name, "info", message))
    out += [Check("prompts.unmapped", "info", f"{path} looks like a prompt list and "
                  "paths.prompt_panel is not mapped") for path in
            setup_gaps.unmapped_prompts(contract)]
    return out
