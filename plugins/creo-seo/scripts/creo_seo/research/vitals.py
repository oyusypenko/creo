"""Field data for Core Web Vitals from the Chrome UX Report API.

Rules enforced here:

* Field data only (75th percentile of real visits). A lab number is never used.
* LCP, INP and CLS; no FID.
* Good-or-not labels only when reference/search-engine-rules.md states the
  thresholds; it states no "poor" boundary, so none is used.
* The key goes in a request header, and the page URL is sent without its query.

The request and answer shapes follow the CrUX API documentation and were not
run against the live API.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .. import credentials, envelope
from ..collectors import not_read
from ..fetch import FetchError, FetchPolicy, FetchRefused, fetch

API_HOST = "chromeuxreport.googleapis.com"
ENDPOINT = f"https://{API_HOST}/v1/records:queryRecord"
FORM_FACTORS = {"mobile": "PHONE", "desktop": "DESKTOP"}
METRICS = {"lcp": "largest_contentful_paint", "inp": "interaction_to_next_paint",
           "cls": "cumulative_layout_shift"}
UNITS = {"lcp": "ms", "inp": "ms", "cls": "score"}
RULES_FILE = Path(__file__).resolve().parents[3] / "reference" / "search-engine-rules.md"
_STATED = re.compile(r"Core Web Vitals are LCP \(([\d.]+) s\), INP \(([\d.]+) ms\) and "
                     r"CLS \(([\d.]+)\)")


def thresholds(path: Path = RULES_FILE) -> dict[str, float] | None:
    """The "good" limits the rules file states, or None."""
    try:
        found = _STATED.search(path.read_text(encoding="utf-8"))
    except OSError:
        return None
    if not found:
        return None
    lcp, inp, cls = (float(n) for n in found.groups())
    return {"lcp": lcp * 1000, "inp": inp, "cls": cls}


def key_env(contract) -> tuple[str | None, str]:
    """(variable name, why there is none) from sources.web_vitals."""
    source = contract.data.get("sources", {}).get("web_vitals") or {}
    if source.get("access") == "none":
        return None, "sources.web_vitals is declared absent"
    name = source.get("key_env")
    return (name, "") if name else (None, "sources.web_vitals.key_env is not set")


def _bare(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc.rpartition("@")[2], parts.path or "/", "", ""))


def ask(policy: FetchPolicy, key: str, url: str, strategy: str) -> tuple[dict | None, str, str]:
    """(record, state, reason). record is None when there is nothing to read."""
    body = {"url": url, "formFactor": FORM_FACTORS[strategy], "metrics": list(METRICS.values())}
    try:
        answer = fetch(ENDPOINT, policy, method="POST", data=json.dumps(body).encode(),
                       content_type="application/json", headers={"X-Goog-Api-Key": key})
    except (FetchError, FetchRefused) as exc:
        return None, "not_read", credentials.redact(str(exc))
    if answer.status == 404:
        return None, "unavailable", "the API has no field data for this URL"
    if answer.status != 200:
        return None, "not_read", f"the API answered HTTP {answer.status}"
    try:
        record = json.loads(answer.text())["record"]
        if not isinstance(record["metrics"], dict):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        return None, "not_read", "the API answer has no record"
    return record, "measured", ""


def _value(record: dict, name: str) -> dict:
    try:
        number = float(record["metrics"][METRICS[name]]["percentiles"]["p75"])
    except (KeyError, TypeError, ValueError):
        return envelope.value(None, "unavailable", reason="no field data for this metric")
    return envelope.value(int(number) if name != "cls" else number)


def _day(part: object) -> str | None:
    try:
        return f"{part['year']:04d}-{part['month']:02d}-{part['day']:02d}"
    except (KeyError, TypeError, ValueError):
        return None


def _family_of(contract, url: str) -> str | None:
    parts = urlsplit(url)
    family = contract.family_for(parts.path or "/") if parts.hostname in contract.hosts else None
    return family.id if family else None


def _families(rows: list[dict], limits: dict | None) -> list[dict]:
    """Per family: URLs asked, and per metric how many have data and are good."""
    out = []
    for family in sorted({r["family"] for r in rows}, key=lambda f: f or "~"):
        part = [r for r in rows if r["family"] == family]
        entry: dict = {"family": family, "urls": len(part)}
        for name in METRICS:
            with_data = [r for r in part if r[name]["value"] is not None]
            entry[name] = {"with_data": len(with_data),
                           "good": (sum(r["rating"][name] == "good" for r in with_data)
                                    if limits else None)}
        out.append(entry)
    return out


def build(contract, urls: list[str], strategy: str = "mobile") -> dict:
    name, missing = key_env(contract)
    state = "unavailable"
    key = None
    if name:
        key = credentials.get(name)
        if not key:
            state, missing = "not_read", f"credential {name} is not set"
    limits = thresholds()
    policy = FetchPolicy.from_contract(contract, extra_hosts=[API_HOST]) if key else None
    rows, stripped = [], False
    for url in urls:
        bare = _bare(url)
        stripped = stripped or bare != url
        record, value_state, reason = (ask(policy, key, bare, strategy) if key
                                       else (None, state, missing))
        row = {"url": bare, "family": _family_of(contract, bare), "strategy": strategy}
        for metric in METRICS:
            row[metric] = (_value(record, metric) if record is not None
                           else envelope.value(None, value_state, reason=reason))
        row["rating"] = {m: (None if limits is None or row[m]["value"] is None else
                             "good" if row[m]["value"] <= limits[m] else "not good")
                         for m in METRICS}
        period = (record or {}).get("collectionPeriod") or {}
        row["period"] = {"from": _day(period.get("firstDate")), "to": _day(period.get("lastDate"))}
        rows.append(row)
    measured = [r[m]["value"] is not None for r in rows for m in METRICS]
    caveats = ["field data, 75th percentile; no lab measurement is included",
               "units: " + ", ".join(f"{k} {v}" for k, v in UNITS.items())]
    caveats.append("good means at or below the threshold in search-engine-rules.md" if limits
                   else "no good or poor label: the rules file states no threshold")
    if stripped:
        caveats.append("query strings, fragments and user names were removed before the request")
    status = "ok" if all(measured) else "partial" if any(measured) else "unavailable"
    env = envelope.make(
        "web_vitals", rows, source="Chrome UX Report API", access="api", status=status,
        reason=(missing or rows[0]["lcp"].get("reason")) if status == "unavailable" else None,
        caveats=caveats)
    env["thresholds"] = limits
    env["families"] = _families(rows, limits)
    return env
