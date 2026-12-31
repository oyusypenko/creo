"""doctor: declared market capabilities with no reading yet, and the units of the month."""

from __future__ import annotations

from .. import market, runstore
from ..doctor import Check


def checks(resolved, options: dict) -> list[Check]:
    contract = resolved.contract
    declared = market.declared(contract)
    if not declared:
        return []
    today = options.get("today")
    try:
        missing = [c for c in declared
                   if market.latest(contract, c, today or "9999-12-31", max_age=None) is None]
        line = market.units_line(contract, today) if today else None
    except runstore.RunStoreError as exc:
        return [Check("market", "info", f"market data: not read: {exc}")]
    out = [Check(f"market.{c}", "info", f"sources.{c} is declared and has no reading yet: its "
                 "checks are not read (run /creo-seo:market)") for c in missing]
    if line:
        out.append(Check("market.units", "info", line))
    return out
