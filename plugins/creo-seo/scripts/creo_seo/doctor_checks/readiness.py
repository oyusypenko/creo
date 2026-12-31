"""doctor: role files that are still the empty template, and ports with no adapter."""

from __future__ import annotations

from .. import ledgers, ports, readonly, rolestate
from ..doctor import Check, conformance

APPROVALS_LATER = "approvals are recorded after the action plan is confirmed"


def _read_only_start(resolved, today: str) -> Check:
    value = readonly.declared(resolved.contract)
    if value is None:
        text = "not set: this contract predates it"
    elif not value:
        text = f"off: policy.{readonly.KEY} is false"
    elif readonly.on(resolved, today):
        text = "on: nothing outside the repository may change until stage 4 is done"
    else:
        text = "off: stage 4 is done"
    return Check("start.read_only", "info", text)


def checks(resolved, options: dict) -> list[Check]:
    contract = resolved.contract
    start = _read_only_start(resolved, options.get("today") or ledgers.today_utc())
    out = [start]
    for role in rolestate.empty(contract):
        later = role == "approvals" and start.message.startswith("on")
        out.append(Check(f"roles.{role}", "info" if later else "warn",
                         f"paths.{role}: {APPROVALS_LATER if later else rolestate.EMPTY_MESSAGE}"))
    upcoming = conformance(resolved)["next_level"]
    for port in ports.missing(contract):
        level = f"C{port.level}"
        out.append(Check(f"ports.{port.name}", "warn" if level == upcoming else "info",
                         f"adapters.{port.name} is not declared ({level}): {port.consequence}"))
    return out
