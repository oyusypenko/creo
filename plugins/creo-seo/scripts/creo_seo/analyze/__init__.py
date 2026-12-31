"""Comparisons and lists for the diagnose step and the strategy workflow.

Rules held by every module here: numbers come from stored readings only; a
window the readings do not fully cover is ``not_read``, never a partial sum;
a missing number is never zero; no result carries a composite score; every
item has an id, a catalog id when one applies, a value state and its evidence.
"""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlsplit

from .. import envelope, run_record

MEASURED, ESTIMATED, NOT_READ, UNAVAILABLE = "measured", "estimated", "not_read", "unavailable"


def not_read(reason: str) -> dict:
    return envelope.value(None, NOT_READ, reason=reason)


def unavailable(reason: str) -> dict:
    return envelope.value(None, UNAVAILABLE, reason=reason)


def estimated(value, reason: str) -> dict:
    return envelope.value(value, ESTIMATED, reason=reason)


def tidy(value: float) -> int | float:
    return int(value) if float(value).is_integer() else round(float(value), 4)


def known(record: dict | None):
    """The number of a value record, or None."""
    return None if record is None else record.get("value")


def declared(contract, *capabilities: str) -> bool:
    return any(run_record.declared(contract, c) for c in capabilities)


def family_id(contract, url: str | None) -> str | None:
    family = contract.family_for(url) if url else None
    return family.id if family else None


def path_of(url: str) -> str:
    return urlsplit(url).path or "/"


def item(ident: str, *, state: str, evidence, family: str | None = None,
         catalog_id: str | None = None, **more) -> dict:
    return {"id": ident, "catalog_id": catalog_id, "family": family, "state": state,
            "evidence": evidence, **more}


def result(name: str, run_date: str, *, state: str, reason: str | None = None, **more) -> dict:
    return {"list": name, "run_date": run_date,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "state": state, "reason": reason, **more}


def cell(record: dict | None) -> str:
    """One value for a text table: the number, or the state."""
    if record is None:
        return "-"
    if record.get("value") is None:
        return record["state"]
    mark = "~" if record["state"] == ESTIMATED else ""
    return f"{mark}{record['value']:g}" if isinstance(record["value"], (int, float)) \
        else f"{mark}{record['value']}"


def table(header: list[str], rows: list[list]) -> list[str]:
    cells = [header] + [[str(c) for c in row] for row in rows]
    widths = [max(len(row[i]) for row in cells) for i in range(len(header))]
    return ["  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in cells]
