"""doctor: setup states that look fine and are not (creo_seo.setup_gaps)."""

from __future__ import annotations

from .. import baseline, fixes, ops, runstore, setup_gaps
from ..doctor import Check


def _commands(contract) -> list[Check]:
    """The merge and release commands of a fix run."""
    commands = contract.repo.get("commands", {})
    out = [Check(f"repo.commands.{key}", "fail", f"refused: {problem}")
           for key in ("merge", "release") if commands.get(key)
           and (problem := fixes.command_problem(commands[key], key))]
    if not commands.get("merge"):
        out.append(Check("repo.commands.merge", "info",
                         "not declared: in a fix run the owner merges by hand; a command that "
                         "pins the head commit, such as scripts/merge.sh {pr} {commit}, lets "
                         "the run merge after the owner's approval"))
    return out


def checks(resolved, options: dict) -> list[Check]:
    contract = resolved.contract
    out = [Check(name, "warn", message) for name, message in
           setup_gaps.schedule(contract, resolved.effective["cadence"])]
    out += [Check(name, "warn", message) for name, message in setup_gaps.modules(contract)]
    out += _commands(contract)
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
