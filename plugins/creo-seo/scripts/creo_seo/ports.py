"""The adapter ports, and what the engine cannot read or judge without each.

A port is not missing when another declared source answers the same question.
Each sentence describes what the code does without the port; change it with
the code.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .contract import Contract


def _declared(contract: Contract, capability: str) -> bool:
    source = contract.source(capability)
    return bool(source) and source.get("access", "none") != "none"


@dataclass(frozen=True)
class Port:
    name: str
    level: int                      # the conformance level that asks for it
    consequence: str
    weekly: bool = False            # the weekly run would use its reading
    daily: bool = False
    needs_families: bool = False    # a run has nothing to read for it without families
    module: str | None = None       # asked for only when this module is on
    other: Callable[[Contract], bool] = lambda contract: False  # answered another way


PORTS = (
    Port("live_check", 1, "the alarm live_check_failed is unknown in every weekly run, and "
         "`analyze loss` has no live check to read", weekly=True),
    Port("family_counts", 2, "listed.<family> counts come only from the sitemaps, as estimates "
         "(`families counts`), with no intended index or noindex counts; `weekly adapters` reads "
         "none, so the alarm sitemap_move is unknown unless `families counts` ran in the run",
         weekly=True, needs_families=True),
    Port("index_policy", 2, "`families policy` is unavailable: pages meant to be noindex, "
         "redirected or gone are not compared with what is served"),
    Port("outcomes", 3, "conversions are not read: the alarm conversions_drop is unknown and the "
         "daily conversions watch is not read", weekly=True, daily=True,
         other=lambda c: bool(c.stats) or _declared(c, "outcomes")),
    Port("crawler_summary", 4, "crawler hits by status are not read: the alarm crawler_5xx_share "
         "is unknown and `analyze loss` sees no crawler 5xx", weekly=True,
         other=lambda c: _declared(c, "crawler_logs")),
    Port("assistant_usage", 4, "assistant calls are not read: assistant_calls_7d and "
         "assistant_error_share stay empty and `geo surface` reports no usage", weekly=True,
         module="assistant-surface", other=lambda c: _declared(c, "assistant_usage")),
)
BY_NAME = {p.name: p for p in PORTS}


def satisfied(contract: Contract, name: str) -> bool:
    return bool(contract.adapter(name)) or BY_NAME[name].other(contract)


def missing(contract: Contract) -> list[Port]:
    """The ports this contract has a use for and nothing answers."""
    return [p for p in PORTS if (p.module is None or contract.has_module(p.module))
            and not satisfied(contract, p.name)]


def unread(contract: Contract, run: str) -> list[dict]:
    """What a ``weekly`` or ``daily`` run cannot read for lack of a port."""
    return [{"port": p.name, "consequence": p.consequence} for p in missing(contract)
            if getattr(p, run) and (contract.families or not p.needs_families)]


def unread_lines(found: list[dict]) -> list[str]:
    return [f"not read this run: {f['port']} (no adapter): {f['consequence']}" for f in found]
