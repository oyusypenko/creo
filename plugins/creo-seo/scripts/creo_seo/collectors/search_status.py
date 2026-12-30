"""Ranking updates from the search status incident feed (capability algorithm_updates).

The feed address is taken from reference/console-recipes/search-status.md. It is
not listed in the engine rules file and must be checked against it (and against
the live feed) before being relied on: only ``updates[].text`` was seen there,
so the other field names are read leniently and tests use a hand-written sample.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from . import BadInput, Unavailable, parse_day, reading

FEED_HOST = "status.search.google.com"
FEED_URL = f"https://{FEED_HOST}/incidents.json"  # needs checking against the rules file
_RANKING = re.compile(r"ranking|core update|spam update|helpful content|reviews? update", re.I)


def _titles(item: dict) -> str:
    products = [p.get("title", "") for p in item.get("affected_products") or []
                if isinstance(p, dict)]
    return " ".join([str(item.get("external_desc") or item.get("title") or ""),
                     str(item.get("service_name") or ""), *products])


def parse(data: object) -> list[dict]:
    """Every incident with a start date, ranking updates marked; newest first."""
    if not isinstance(data, list):
        raise Unavailable("the status feed is not a list of incidents; its format may have changed")
    found = []
    for item in data:
        if not isinstance(item, dict):
            continue
        start = parse_day(item.get("begin") or item.get("start"))
        if not start:
            continue
        end = parse_day(item.get("end"))
        name = str(item.get("external_desc") or item.get("title") or item.get("id") or "unnamed")
        found.append({"name": name.strip()[:200], "start": start.isoformat(),
                      "end": end.isoformat() if end else None,
                      "kind": "ranking" if _RANKING.search(_titles(item)) else "incident"})
    if data and not found:
        raise Unavailable("no dated incident found; the feed format may have changed")
    return sorted(found, key=lambda r: (r["start"], r["name"]), reverse=True)


def build(data: object, since: date | None = None, *, kinds=("ranking",),
          source: str = FEED_URL) -> dict:
    """A reading of the updates that were running on or after ``since``."""
    rows = [r for r in parse(data) if r["kind"] in kinds
            and (since is None or r["end"] is None or r["end"] >= since.isoformat())]
    return reading("algorithm_updates", rows, source=source, access="built_in",
                   caveats=["live feed format not verified; read the entry text before acting",
                            "an entry without an end date is treated as open"])


def from_file(path: Path, since: date | None = None) -> dict:
    """The same reading from a saved copy of the feed; makes no request."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise BadInput(f"cannot read {path}: {type(exc).__name__}") from None
    except ValueError:
        raise BadInput(f"{path} is not a JSON document") from None
    return build(data, since, source=f"status feed file {path.name}")


def pull(resolved, since: date | None = None) -> dict:
    from ..fetch import FetchError, FetchPolicy, FetchRefused, fetch

    try:
        policy = FetchPolicy.from_contract(resolved.contract, [FEED_HOST])
        answer = fetch(FEED_URL, policy)
        if answer.status != 200:
            raise Unavailable(f"the status feed answered HTTP {answer.status}")
        data = json.loads(answer.text())
    except (FetchError, FetchRefused) as exc:
        raise Unavailable(f"cannot fetch the status feed: {exc}") from None
    except ValueError:
        raise Unavailable("the status feed is not JSON") from None
    return build(data, since)
