"""doctor: declared market capabilities with no reading yet, and the units of the month."""

from __future__ import annotations

from datetime import date

from .. import market, runstore
from ..doctor import Check


def checks(resolved, options: dict) -> list[Check]:
    contract = resolved.contract
    declared = market.declared(contract)
    if market.undecided(contract):
        return [Check("market.undecided", "warn", "market data is undecided: declare "
                      '[sources.market_*], or write [market] service = "none"')]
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
    if today:
        out += _warnings(contract, declared, today)
    return out


def _warnings(contract, declared: list[str], today: str) -> list[Check]:
    out = []
    units = market.units(contract, today)
    ceilings = [c for c in (units["units_per_month"], units["units_limit"]) if c]
    if ceilings and units["units_used"] > 0.8 * min(ceilings):
        out.append(Check("market.units_high", "warn", f"{units['units_used']} of "
                         f"{min(ceilings)} market data units used this month: over 80%"))
    expiry = (market.usage(contract, today) or {}).get("key_expiry_date")
    if expiry and (date.fromisoformat(expiry) - date.fromisoformat(today)).days <= 14:
        out.append(Check("market.key_expiry", "warn", f"the data service key expires on {expiry}"))
    ranks = market.latest(contract, "market_ranks", today) if "market_ranks" in declared else None
    frozen = sum(bool(r.get("frozen")) for r in (ranks or {}).get("rows", []))
    if frozen:
        out.append(Check("market.tracked_frozen", "warn", f"{frozen} tracked search(es) are "
                         "frozen: their positions are not updated"))
    crawl = market.latest(contract, "market_crawl", today) if "market_crawl" in declared else None
    if market.capped(crawl):
        out.append(Check("market.crawl_capped", "warn", "the last crawl stopped at its page cap: "
                         "whole-site counts are not reliable"))
    for capability in declared:
        if capability in market.ON_DEMAND:
            continue
        env = market.latest(contract, capability, today, max_age=None)
        if env:
            age = (date.fromisoformat(today) - date.fromisoformat(env["run_date"])).days
            if age > market.REFRESH_DAYS:
                out.append(Check(f"market.{capability}.old", "info", f"the {capability} reading is "
                                 f"{age} days old"))
    return out
