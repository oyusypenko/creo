"""Turn a market data record into a reading.

Rules enforced here: a market number is an estimate of a third-party service and
is stored with ``basis: "estimate"``; it has no run-record column. A record is
refused, and nothing is stored, when its scope or an own URL is outside the
contract's site hosts, when it holds data about a host that is not a named
competitor, and when it holds anything the format has no place for, such as an
account detail or an e-mail address.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..minischema import errors, load_schema, validate as validate_schema
from . import parse_day, reading

CAPABILITIES = ("market_links", "market_keywords", "market_ranks", "market_ai", "market_crawl",
                "market_serp")
USAGE = "market_usage"
ALLOWED_ACCESS = ("mcp", "export", "browser")
ROWS_PER_LIST = 250
OWN_OR_COMPETITOR = ("top_page", "ranked", "linking_domain")   # rows whose host may be the site
# Rows about public search results: a host name and what is said about it there.
PUBLIC_ROWS = ("competing_site", "result", "ai_source", "cited_domain")
# What an adapter's envelope may hold besides the record's own fields.
_ENVELOPE_KEYS = frozenset(("spec", "port", "status", "rows", "reason", "source", "access",
                            "generated_at", "data_through", "window", "caveats", "summary",
                            "timezone"))
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")


class Refused(Exception):
    """The record may not be stored (exit 1)."""


def _strings(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def _problems(record: object, capability: str) -> list:
    found = errors(validate_schema(record, load_schema("market-record")))
    if found:
        return found
    schema = load_schema(f"readings/{capability}")
    found = errors(validate_schema(record["totals"], schema["x-totals"], "totals"))
    for index, row in enumerate(record["rows"]):
        # Judge a row against the form of its own kind, so the message names the field.
        forms = {f["properties"]["kind"]["const"]: f for f in schema["anyOf"]}
        kind = row.get("kind")
        if not isinstance(kind, str) or kind not in forms:
            found += errors(validate_schema(kind, {"enum": sorted(forms)}, f"rows[{index}].kind"))
        else:
            found += errors(validate_schema(row, forms[kind], f"rows[{index}]"))
    return found


def _url_host(url: str) -> str:
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return ""
    return host if parts.scheme in ("http", "https") else ""


def _site_host(contract, host: str) -> bool:
    host = host.lower()
    return bool(host) and any(
        host == h.lower() or (h.startswith("*.") and host.endswith(h[1:].lower()))
        for h in contract.hosts)


def _check_hosts(contract, record: dict) -> None:
    competitors = {h.lower() for h in contract.market.get("competitors", [])}
    if not _site_host(contract, record["scope"]):
        raise Refused("scope: not one of the contract's site hosts")
    for index, row in enumerate(record["rows"]):
        where = f"rows[{index}]"
        for url in row.get("urls", []):
            if not _site_host(contract, _url_host(url)):
                raise Refused(f"{where}.urls: not a URL on the contract's site hosts")
        if row["kind"] == "result":
            host, page = row["host"].lower(), _url_host(row["url"]).lower()
            if page != host and not page.endswith("." + host):
                raise Refused(f"{where}.url: not a URL of the row's host")
        if row["kind"] in PUBLIC_ROWS:
            continue  # the host is a public search result; the schema admits nothing else
        named = list(row.get("competitors", []))
        named += [r["host"] for r in row.get("rivals", [])]
        own = row["kind"] in OWN_OR_COMPETITOR and "host" in row \
            and _site_host(contract, row["host"])
        if "host" in row and not own:
            named.append(row["host"])
        if any(h.lower() not in competitors for h in named):
            raise Refused(f"{where}: a host that is not listed in [market].competitors; data "
                          "about other sites is not recorded")
        url = row.get("url")
        if url is None:
            continue
        if row["kind"] in ("top_page", "ranked") and row.get("host"):
            host, page = row["host"].lower(), _url_host(url).lower()
            if page != host and not page.endswith("." + host):
                raise Refused(f"{where}.url: not a URL of the row's host")
        elif not _site_host(contract, _url_host(url)):
            raise Refused(f"{where}.url: not a URL on the contract's site hosts")


def check_usage(record: object) -> None:
    """Raise Refused unless the usage record may be stored."""
    broken = errors(validate_schema(record, load_schema("market-usage-record")))
    if broken:
        detail = "; ".join(f"{p.path or '(record)'}: {p.message}" for p in broken[:8])
        raise Refused(f"not a {USAGE} record: {detail}")
    if parse_day(record["data_date"]) is None:
        raise Refused("data_date: not a date")
    if any(_EMAIL.search(text) for text in _strings(record)):
        raise Refused("the record holds an e-mail address; account and personal details are "
                      "not recorded")


def usage_reading(record: dict, access: str) -> dict:
    row = {k: v for k, v in record.items() if k not in ("provider", "data_date", "method")}
    env = reading(USAGE, [row], source=f"market data service ({record['method']})",
                  access=access, data_through=record["data_date"], summary={},
                  caveats=["account limits as the service shows them"])
    env.update(provider=record["provider"], method=record["method"])
    return env


def capped(record: dict, limit: int) -> tuple[dict, bool]:
    """The record with at most ``limit`` rows in each list (kind, host, change); was any cut?"""
    seen: dict[tuple, int] = {}
    rows = []
    for row in record["rows"]:
        key = (row["kind"], str(row.get("host", "")).lower(), str(row.get("assistant", "")),
               str(row.get("change", "live")))
        seen[key] = seen.get(key, 0) + 1
        if seen[key] <= limit:
            rows.append(row)
    cut = len(rows) < len(record["rows"])
    return ({**record, "rows": rows, "row_limit_hit": True} if cut else record), cut


def from_envelope(contract, env: dict, capability: str) -> dict:
    """The reading of what a project adapter printed, under the same refusals."""
    if env.get("status") == "unavailable":
        return env
    fields = ("provider", "scope", "row_limit_hit", "units_used", "totals", "target")
    if capability == USAGE:
        rows = env.get("rows") or []
        if len(rows) != 1:
            raise Refused(f"the {USAGE} adapter prints exactly one row")
        record = {"provider": env.get("provider"), "data_date": env.get("data_through"),
                  "method": "command", **rows[0]}
        check_usage(record)
        return usage_reading(record, "command")
    unknown = sorted(set(env) - _ENVELOPE_KEYS - set(fields))
    if unknown:
        raise Refused(f"the adapter output has {len(unknown)} unknown field(s); account details "
                      "are not recorded")
    record = {**{k: env[k] for k in fields if k in env}, "data_date": env.get("data_through"),
              "method": "command", "rows": env.get("rows")}
    check_record(contract, record, capability)
    return to_reading(record, capability, "command", contract)


def target_slug(record: object) -> str:
    """The variant name of a research record: one reading per target search."""
    target = record.get("target") if isinstance(record, dict) else None
    slug = re.sub(r"[^a-z0-9]+", "-", str(target or "").casefold()).strip("-")[:60].strip("-")
    return slug or "target"


def check_record(contract, record: object, capability: str) -> None:
    """Raise Refused unless the whole record may be stored."""
    broken = _problems(record, capability)
    if broken:
        detail = "; ".join(f"{p.path or '(record)'}: {p.message}" for p in broken[:8])
        raise Refused(f"not a {capability} record: {detail}")
    if parse_day(record["data_date"]) is None:
        raise Refused("data_date: not a date")
    if any(_EMAIL.search(text) for text in _strings(record)):
        raise Refused("the record holds an e-mail address; account and personal details are "
                      "not recorded")
    if capability == "market_serp" and not record.get("target"):
        raise Refused("target: a research record names the target search")
    _check_hosts(contract, record)


def to_reading(record: dict, capability: str, access: str, contract=None) -> dict:
    """The envelope of one checked record."""
    limit = contract.market.get("rows_per_list", ROWS_PER_LIST) if contract else ROWS_PER_LIST
    record, cut = capped(record, limit)
    partial = record["row_limit_hit"]
    caveats = ["estimates of the market data service, not measurements of the site"]
    if partial:
        caveats.append("a row limit was hit: the rows are partial")
    if cut:
        caveats.append(f"cut to market.rows_per_list = {limit} rows in each list")
    env = reading(capability, record["rows"], source=f"market data service ({record['method']})",
                  access=access, data_through=record["data_date"], caveats=caveats,
                  status="partial" if partial else "ok", summary={})
    env.update(basis="estimate", provider=record["provider"], scope=record["scope"].lower(),
               method=record["method"], row_limit_hit=partial,
               units_used=record.get("units_used"), totals=record["totals"])
    if record.get("target"):
        env["target"] = record["target"]
    return env
