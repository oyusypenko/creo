"""doctor: role files that are still the empty template, and ports with no adapter."""

from __future__ import annotations

from .. import ports, rolestate
from ..doctor import Check, conformance


def checks(resolved, options: dict) -> list[Check]:
    contract = resolved.contract
    out = [Check(f"roles.{role}", "warn", f"paths.{role}: {rolestate.EMPTY_MESSAGE}")
           for role in rolestate.empty(contract)]
    upcoming = conformance(resolved)["next_level"]
    for port in ports.missing(contract):
        level = f"C{port.level}"
        out.append(Check(f"ports.{port.name}", "warn" if level == upcoming else "info",
                         f"adapters.{port.name} is not declared ({level}): {port.consequence}"))
    return out
