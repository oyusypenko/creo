"""Read a report from the statistics endpoint or from a command adapter.

Read-only. The answer is an envelope whose rows keep the panel's three cell
values apart: a number (zero included), ``null`` (not collected) and
``"suppressed"`` (withheld for privacy). The bearer token comes from the
environment variable named in ``[stats]``; it is never printed and is only
sent over https, or over http to the contract's own local URL.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit

from .. import credentials, envelope, fetch
from ..resolver import Resolved
from . import conformance

PORTS = {"funnel": "outcomes", "families": "family_counts", "crawlers": "crawler_summary",
         "assistant": "assistant_usage", "landing": "landing", "revenue": "revenue"}
# Reports another declared port already answers when there is no endpoint.
_OTHER_ADAPTERS = ("families", "crawlers", "assistant")
DEFAULT_BY = {"funnel": ["channel"], "landing": ["path", "channel"], "revenue": ["channel"],
              "families": ["family"], "crawlers": ["bot", "purpose", "verification", "status_class"],
              "assistant": ["day"]}
# Findings that are reported as caveats; any other error refuses the report.
_CAVEATS = ("small_cell", "cohort", "suppressed_count", "complement")


class ReaderUnavailable(Exception):
    """The report cannot be read; str() is the reason, free of secrets."""


def default_window(today: str | None = None, days: int = 7) -> dict:
    """The last ``days`` complete days (UTC), ending the day before ``today``."""
    now = date.fromisoformat(today) if today else datetime.now(timezone.utc).date()
    end = now - timedelta(days=1)
    return {"from": (end - timedelta(days=days - 1)).isoformat(), "to": end.isoformat()}


class Endpoint:
    """The five GET routes of one product."""

    def __init__(self, base_url: str, policy: fetch.FetchPolicy, token: str):
        self.base = base_url.rstrip("/")
        self.policy = policy
        self._token = token

    def __repr__(self) -> str:
        return f"Endpoint({credentials.redact(self.base)!r})"

    def get(self, route: str, params: dict | None = None, *, token: bool = True) -> tuple[int, object]:
        """``(status, parsed JSON or None)``; raises ReaderUnavailable."""
        url = f"{self.base}/{route}" + (f"?{urlencode(params)}" if params else "")
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            reply = fetch.fetch(url, self.policy, headers=headers)
        except fetch.FetchRefused as exc:
            raise ReaderUnavailable(f"request refused ({exc.code}): {exc}") from None
        except fetch.FetchError as exc:
            raise ReaderUnavailable(str(exc)) from None
        if reply.status == 429:
            wait = reply.headers.get("retry-after", "an unstated time")
            raise ReaderUnavailable(f"rate limited (429); retry after {wait}")
        if reply.status != 200:
            return reply.status, None
        try:
            return 200, json.loads(reply.text())
        except (ValueError, RecursionError):
            raise ReaderUnavailable(f"{route}: the answer is not JSON") from None

    def document(self, route: str, params: dict | None = None) -> dict:
        status, payload = self.get(route, params)
        if status in (401, 403):
            raise ReaderUnavailable(f"{route}: the token was refused ({status})")
        if status != 200 or not isinstance(payload, dict):
            raise ReaderUnavailable(f"{route}: HTTP {status} without a JSON object")
        return payload

    def report(self, name: str, window: dict, by: list[str], grain: str,
               attribution: str = "first_touch") -> dict:
        params = {"from": window["from"], "to": window["to"], "grain": grain,
                  "attribution": attribution}
        if by:
            params["by"] = ",".join(by)
        return self.document(f"reports/{name}", params)

    def fetch_documents(self, window: dict | None = None) -> tuple[dict, dict, list]:
        """Everything the endpoint serves, for the conformance check."""
        window = window or default_window(days=28)
        documents: dict = {}
        failures: list[tuple[str, str]] = []

        def take(name: str, route: str, params: dict | None = None) -> None:
            try:
                status, payload = self.get(route, params)
            except ReaderUnavailable as exc:
                failures.append((name, str(exc)))
                return
            if status == 200:
                documents[name] = payload
            elif status != 404:
                failures.append((name, f"HTTP {status}"))

        take("meta", "meta")
        take("health", "health")
        take("annotations", "annotations", {"from": window["from"], "to": window["to"]})
        meta = documents.get("meta")
        listed = meta.get("reports") if isinstance(meta, dict) else None
        for name in conformance.REPORTS:
            if name == "funnel" or not isinstance(listed, dict) or name in listed:
                take(name, f"reports/{name}", {
                    "from": window["from"], "to": window["to"], "grain": "week",
                    "by": ",".join(DEFAULT_BY[name]), "attribution": "first_touch"})
        try:
            enforced = self.get("meta", token=False)[0] in (401, 403)
        except ReaderUnavailable:
            enforced = False
        return documents, {"token_enforced": enforced}, failures


def endpoint_for(resolved: Resolved, url: str | None = None) -> Endpoint:
    """The endpoint of ``[stats]`` (or ``url`` on the same hosts) with its token."""
    contract = resolved.contract
    stats = contract.stats
    if not stats:
        raise ReaderUnavailable("the contract has no [stats] section")
    declared = urlsplit(stats["endpoint"]).hostname or ""
    target = url or stats["endpoint"]
    host = urlsplit(target).hostname or ""
    if host not in {declared, *contract.hosts}:
        raise ReaderUnavailable(f"{host or 'that URL'} is neither a contract host nor the [stats] "
                                "endpoint host; the token is not sent there")
    try:
        policy = fetch.FetchPolicy.from_contract(contract, extra_hosts=[declared])
    except fetch.FetchRefused as exc:
        raise ReaderUnavailable(str(exc)) from None
    if urlsplit(target).scheme != "https" and not policy.is_local(target):
        raise ReaderUnavailable("the token is only sent over https (or to repo.commands.local_url)")
    try:
        token = credentials.require(stats["token_env"])
    except credentials.CredentialError as exc:
        raise ReaderUnavailable(str(exc)) from None
    return Endpoint(target, policy, token)


def _access(resolved: Resolved, report: str) -> str:
    """"stats" or "command", from sources.outcomes, [stats] and the adapters."""
    contract = resolved.contract
    source = contract.source("outcomes")
    access = source.get("access") if source else None
    if access == "none":
        raise ReaderUnavailable("sources.outcomes is declared absent")
    if access in ("stats", "command"):
        return access
    if access is not None:
        raise ReaderUnavailable(f"sources.outcomes.access = {access}: files are read with data ingest")
    if contract.stats:
        return "stats"
    if contract.adapter("outcomes"):
        return "command"
    raise ReaderUnavailable("no outcomes source: no [stats] section and no adapters.outcomes")


def _command_read(resolved: Resolved, report: str, window: dict, by: list[str], grain: str) -> dict:
    contract = resolved.contract
    span = ["--from", window["from"], "--to", window["to"]]
    port = PORTS[report]
    command = contract.adapter(port) if report in _OTHER_ADAPTERS else None
    args = span
    if command is None:
        command = contract.adapter("outcomes")
        args = [report, *span, "--grain", grain, "--by", ",".join(by) or "none"]
    if command is None:
        raise ReaderUnavailable(f"no adapter answers the {report} report")
    try:
        try:
            return envelope.run_adapter(command, port, args, cwd=contract.root)
        except envelope.AdapterError as exc:
            # The plain port form of PROJECT-CONTRACT: <command> --from --to.
            if report != "funnel" or "exited 2" not in str(exc):
                raise
            return envelope.run_adapter(command, port, span, cwd=contract.root)
    except envelope.AdapterError as exc:
        raise ReaderUnavailable(" ".join(str(exc).split())[:200]) from None


def _refuse(findings: list, allowed: tuple[str, ...]) -> list[str]:
    """Raise on a blocking finding; return the others as caveats."""
    blocking = [f for f in conformance.errors(findings) if f.code not in allowed]
    if blocking:
        first = blocking[0]
        raise ReaderUnavailable(f"the report does not conform: {first.path}: {first.message} "
                                f"({len(blocking)} problem(s))")
    caveats = [f"{f.path}: {f.message}" for f in findings if f.code in _CAVEATS]
    return caveats[:3] + ([f"{len(caveats) - 3} more rule findings"] if len(caveats) > 3 else [])


def _cell_caveats(rows: list[dict]) -> list[str]:
    cells = [cell for row in rows for cell in row.values()]
    out = []
    if "suppressed" in cells:
        out.append(f"{cells.count('suppressed')} cell(s) suppressed (small group); not zero, not missing")
    if any(row.get(k) is None for row in rows for k in row if k not in conformance.DIMENSIONS):
        out.append("null cells were not collected; they are not zero")
    if any(row.get("channel") == "ai_assistant" for row in rows):
        out.append("ai_assistant is an observed minimum")
    return out


def _http_read(resolved: Resolved, report: str, window: dict, by: list[str], grain: str,
               attribution: str) -> dict:
    endpoint = endpoint_for(resolved)
    try:
        meta = endpoint.document("meta")
    except ReaderUnavailable:
        meta = None
    if meta is not None and conformance.errors(conformance.check_document("meta", meta)):
        meta = None
    document = endpoint.report(report, window, by, grain, attribution)
    caveats = _refuse(conformance.check_report(document, report, meta), _CAVEATS)
    info = document["meta"]
    rows = [dict(zip(document["columns"], row)) for row in document["rows"]]
    caveats += [f"{w.get('column') or report}: {w['message']}" for w in info["warnings"]]
    caveats.append(f"consent basis: {info['consent_basis']}")
    reply = envelope.make(PORTS[report], rows, source="statistics endpoint", access="stats",
                          window=dict(window), data_through=info["data_through"],
                          caveats=caveats + _cell_caveats(rows))
    reply["untracked"] = [w["column"] for w in info["warnings"]
                          if w["code"] == "step_not_tracked" and w.get("column")]
    return reply


def unavailable(report: str, window: dict, reason: str, access: str = "stats") -> dict:
    return envelope.make(PORTS.get(report, report), [], status="unavailable",
                         reason=credentials.redact(reason), source="statistics panel", access=access,
                         window=dict(window))


def _read_rows(resolved: Resolved, report: str, window: dict, by: list[str], grain: str,
               attribution: str) -> dict:
    access = _access(resolved, report)
    if access == "stats":
        return _http_read(resolved, report, window, by, grain, attribution)
    reply = _command_read(resolved, report, window, by, grain)
    if reply.get("status") != "unavailable":
        caveats = []
        if report == "funnel":
            caveats = _refuse(conformance.check_envelope(reply), (*_CAVEATS, "counts_missing"))
        reply["caveats"] = [*reply.get("caveats", []), *caveats, *_cell_caveats(reply["rows"])]
    return reply


def _total(reply: dict, column: str, channel: str | None, days_short: str | None) -> dict:
    """One summed column with its state; never turns a gap into zero."""
    rows = reply["rows"]
    if days_short:
        return envelope.value(None, "not_read", reason=days_short)
    if column in reply.get("untracked", []):
        return envelope.value(None, "not_read", reason=f"{column} is not tracked for the whole window")
    if not rows:
        return envelope.value(None, "not_read", reason="the report has no rows")
    if channel is not None:
        if any("channel" not in row for row in rows):
            return envelope.value(None, "unavailable", reason="no channel breakdown")
        rows = [row for row in rows if row["channel"] == channel]
    cells = [row.get(column) for row in rows]
    if "suppressed" in cells:
        return envelope.value(None, "not_read", reason="suppressed (under the minimum group size)")
    if None in cells:
        return envelope.value(None, "unavailable", reason=f"{column} is not collected")
    return envelope.value(sum(cells))


def _summary(resolved: Resolved, reply: dict, window: dict, grain: str, attribution: str) -> dict | None:
    """The run record's outcome columns, for a 7-day window and a known primary step."""
    funnel = resolved.contract.funnel
    start, end = date.fromisoformat(window["from"]), date.fromisoformat(window["to"])
    if not funnel or (end - start).days != 6:
        return None
    primary = "sessions" if funnel["primary"] == "visit" else funnel["primary"]
    through = reply.get("data_through")
    short = f"data only through {through}" if through and through < window["to"] else None
    columns = {"sessions_ai_7d": ("sessions", "ai_assistant"),
               "sessions_organic_7d": ("sessions", "organic_search"),
               "conversions_7d": (primary, None),
               "conversions_ai_7d": (primary, "ai_assistant"),
               "conversions_organic_7d": (primary, "organic_search")}
    out = {name: _total(reply, column, channel, short) for name, (column, channel) in columns.items()}
    if str(out["conversions_7d"].get("reason", "")).startswith("suppressed"):
        try:  # the ungrouped total is usually large enough to be shown
            total = _read_rows(resolved, "funnel", window, [], grain, attribution)
            if total.get("status") != "unavailable":
                out["conversions_7d"] = _total(total, primary, None, short)
        except ReaderUnavailable:
            pass
    return out


def read_report(resolved: Resolved, report: str, window: dict, *, by: list[str] | None = None,
                grain: str = "month", attribution: str = "first_touch") -> dict:
    """One report as an envelope; ``status`` is ``unavailable`` with a reason when unreadable.

    ``window`` is ``{"from": date, "to": date}``, inclusive, in UTC. The
    default grain keeps a 7-day window in as few periods as possible, so that
    fewer cells fall under the suppression floor.
    """
    if report not in conformance.REPORTS:
        raise ValueError(f"unknown report {report!r}; one of {', '.join(conformance.REPORTS)}")
    by = DEFAULT_BY[report] if by is None else by
    try:
        reply = _read_rows(resolved, report, window, by, grain, attribution)
    except ReaderUnavailable as exc:
        return unavailable(report, window, str(exc))
    if report == "funnel" and reply.get("status") != "unavailable":
        summary = _summary(resolved, reply, window, grain, attribution)
        if summary is not None:
            reply["summary"] = summary
    reply.pop("untracked", None)
    return reply


def read_annotations(resolved: Resolved, window: dict) -> dict:
    """The ``annotations`` document of the endpoint; raises ReaderUnavailable."""
    document = endpoint_for(resolved).document("annotations", {"from": window["from"],
                                                              "to": window["to"]})
    _refuse(conformance.check_document("annotations", document), ())
    return document


def read_health(resolved: Resolved) -> dict | None:
    """The ``health`` document, or None for a product without an endpoint."""
    if not resolved.contract.stats:
        return None
    document = endpoint_for(resolved).document("health")
    _refuse(conformance.check_document("health", document), ())
    return document
