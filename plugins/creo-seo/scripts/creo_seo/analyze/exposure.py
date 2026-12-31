"""First-party AI exposure: three separate columns, never added together.

Google AI impressions and clicks, Bing AI citations and AI-assistant referral
sessions are different kinds of measurement. Each column has its own state and
window. Nothing here computes a number across columns.
"""

from __future__ import annotations

from datetime import timedelta

from . import (ESTIMATED, MEASURED, NOT_READ, UNAVAILABLE, declared, family_id, item, known,
               not_read, path_of, result, tidy, unavailable, windows)

LENGTH = 28
ASSISTANT = "ai_assistant"
NO_PAGE_REFERRALS = ("the outcomes rows carry no landing page; store a landing report as "
                     "panel/landing.json")


class PageColumn:
    """One page-level source: Google AI or Bing AI."""

    def __init__(self, contract, capability: str, metrics: tuple[str, ...], run_date: str):
        self.contract, self.capability, self.metrics = contract, capability, metrics
        self.declared = declared(contract, capability)
        readings = windows.load(contract, capability, run_date) if self.declared else []
        end = windows.data_date(readings)
        self.pages = windows.PageWindow(None, reason=f"no stored {capability} reading")
        if end is not None:
            self.pages = windows.page_pair(contract, readings, metrics, LENGTH)[1]
            if self.pages.values is None:
                fallback = windows.latest_pages(readings, metrics)
                if fallback.values is not None:
                    self.pages = fallback

    def describe(self) -> dict:
        if not self.declared:
            return {"state": UNAVAILABLE, "window": None,
                    "reason": f"sources.{self.capability} is not declared"}
        if self.pages.values is None:
            return {"state": NOT_READ, "window": None, "reason": self.pages.reason}
        state = ESTIMATED if self.pages.truncated or self.pages.removed else MEASURED
        return {"state": state, "window": self.pages.window(), "evidence": self.pages.evidence,
                "reason": "the page list is truncated" if self.pages.truncated else None}

    def page(self, url: str) -> dict:
        if not self.declared:
            return {m: unavailable(f"{self.capability} is not declared") for m in self.metrics}
        return {m: self.pages.get(url, m) for m in self.metrics}

    def family(self, name: str | None) -> dict:
        if not self.declared:
            return {m: unavailable(f"{self.capability} is not declared") for m in self.metrics}
        out = {}
        for metric in self.metrics:
            if self.pages.values is None:
                out[metric] = not_read(self.pages.reason)
                continue
            values = [v.get(metric) for u, v in self.pages.values.items()
                      if family_id(self.contract, u) == name]
            if self.pages.truncated:
                out[metric] = not_read("the page list is truncated; a family sum would be partial")
            elif any(v is None for v in values):
                out[metric] = not_read(f"a page has no {metric} value")
            else:
                out[metric] = {"value": tidy(sum(values)), "state": ESTIMATED,
                               "reason": "sum of page rows, not a total of the source"}
        return out


class Referrals:
    """Assistant referral sessions and primary conversions from the outcomes source."""

    def __init__(self, contract, run_date: str):
        self.contract = contract
        self.capability = next((c for c in ("outcomes", "analytics") if declared(contract, c)), None)
        self.primary = (contract.funnel or {}).get("primary")
        self.rows, self.window, self.evidence = None, None, []
        self.reason = "neither outcomes nor analytics is declared"
        if self.capability:
            self._load(run_date)
        self.landing, self.landing_window, self.landing_ref = windows.landing(contract, run_date)

    def _load(self, run_date: str) -> None:
        readings = windows.load(self.contract, self.capability, run_date)
        end = windows.data_date(readings)
        self.reason = f"no stored {self.capability} reading"
        if end is None:
            return
        start = end - timedelta(days=LENGTH - 1)
        rows, used = windows.outcome_rows(readings, start, end)
        if rows is None:  # the newest whole reading, with its own stated window
            latest = next((r for r in readings if r.rows), None)
            if latest is None:
                return
            rows, used, start, end = latest.rows, [latest.ref], latest.start, latest.end
        self.rows, self.evidence = rows, used
        self.window = {"from": start.isoformat(), "to": end.isoformat()}

    def describe(self) -> dict:
        if not self.capability:
            return {"state": UNAVAILABLE, "window": None, "reason": self.reason}
        if self.rows is None:
            return {"state": NOT_READ, "window": None, "reason": self.reason}
        return {"state": MEASURED, "window": self.window, "evidence": self.evidence,
                "reason": "assistant referrals are an observed minimum"}

    def _family_rows(self, name: str) -> tuple[list[dict] | None, str | None]:
        if self.rows is None:
            return None, self.reason
        if not any(r.get("family") for r in self.rows):
            return None, "the report has no family breakdown"
        rows = [r for r in self.rows if r.get("family") == name]
        return (rows, None) if rows else (None, "no row for this family")

    def family(self, name: str | None) -> dict:
        if not self.capability:
            return {"sessions": unavailable(self.reason)}
        if name is None:
            return {"sessions": not_read("pages outside every family have no family rows")}
        rows, reason = self._family_rows(name)
        if rows is None:
            return {"sessions": not_read(reason)}
        chosen = [r for r in rows if r.get("channel") == ASSISTANT]
        if not chosen:
            return {"sessions": not_read(f"no {ASSISTANT} row for this family")}
        return {"sessions": windows.cells(chosen, "sessions")}

    def conversions(self, name: str) -> dict:
        """Primary conversions of a family over every channel."""
        if not self.primary:
            return not_read("no funnel is declared")
        rows, reason = self._family_rows(name)
        return not_read(reason) if rows is None else windows.cells(rows, self.primary)

    def page_rows(self, path: str) -> list[dict]:
        return [r for r in self.landing or [] if r.get("path") == path]

    def page(self, url: str) -> dict:
        if self.landing is None:
            return {"sessions": unavailable(NO_PAGE_REFERRALS) if not self.capability
                    else not_read(NO_PAGE_REFERRALS)}
        chosen = [r for r in self.page_rows(path_of(url)) if r.get("channel") == ASSISTANT]
        if not chosen:
            return {"sessions": not_read(f"no {ASSISTANT} row for this path in the landing report")}
        return {"sessions": windows.cells(chosen, "sessions")}


class Columns:
    """The three columns, loaded once."""

    NAMES = ("google_ai", "bing_ai", "assistant_referrals")

    def __init__(self, contract, run_date: str):
        self.contract = contract
        self.google = PageColumn(contract, "search_ai_performance", ("impressions", "clicks"),
                                 run_date)
        self.bing = PageColumn(contract, "bing_ai_performance", ("citations",), run_date)
        self.assistant = Referrals(contract, run_date)
        self.sources = dict(zip(self.NAMES, (self.google, self.bing, self.assistant)))

    def describe(self) -> dict:
        return {name: source.describe() for name, source in self.sources.items()}

    def any_source(self) -> bool:
        return any(d["state"] != UNAVAILABLE for d in self.describe().values())

    def page(self, url: str) -> dict:
        return {name: source.page(url) for name, source in self.sources.items()}

    def family(self, name: str | None) -> dict:
        return {column: source.family(name) for column, source in self.sources.items()}

    def evidence(self) -> list[str]:
        return sorted({ref for d in self.describe().values() for ref in d.get("evidence") or []})


def _row_state(columns: dict) -> str:
    states = {record["state"] for column in columns.values() for record in column.values()}
    return next((s for s in (MEASURED, ESTIMATED, NOT_READ) if s in states), UNAVAILABLE)


def _top_pages(columns: Columns, top: int) -> list[str]:
    chosen: list[str] = []
    for source, metric in ((columns.google, "impressions"), (columns.bing, "citations")):
        values = source.pages.values or {}
        ranked = sorted(values, key=lambda u: (-(values[u].get(metric) or 0), u))
        chosen += [u for u in ranked[:top] if u not in chosen]
    return chosen


def build(resolved, run_date: str, *, top: int = 10) -> dict:
    contract = resolved.contract
    columns = Columns(contract, run_date)
    if not columns.any_source():
        return result("exposure", run_date, state=UNAVAILABLE,
                      reason="no AI exposure source is declared", columns=columns.describe(),
                      families=[], pages=[])
    evidence = columns.evidence()
    families = []
    for family in contract.families:
        values = columns.family(family.id)
        families.append(item(f"exposure-family:{family.id}", state=_row_state(values),
                             evidence=evidence, family=family.id, **values))
    pages = []
    for url in _top_pages(columns, top):
        values = columns.page(url)
        pages.append(item(f"exposure-page:{url}", state=_row_state(values), evidence=evidence,
                          family=family_id(contract, url), page=url, **values))
    described = columns.describe()
    read = any(known(r) is not None for row in families + pages
               for name in Columns.NAMES for r in row[name].values())
    state = ESTIMATED if read else NOT_READ
    return result("exposure", run_date, state=state,
                  reason=None if read else "no column has a value", columns=described,
                  families=families, pages=pages,
                  caveats=["the three columns are different measurements and are never summed"])
