"""Access logs into the ``crawler_summary`` shape. No network.

A user-agent name is a claim: ``verification`` is ``user_agent_only`` unless the
address lies in a range file the owner supplies, then ``ip_verified`` (the values
of schemas/ports/crawler_summary.schema.json).
"""

from __future__ import annotations

import ipaddress
import json
import re
from pathlib import Path

from . import CONTROL_TOKENS, GeoError, matrix

_COMBINED = re.compile(r'^(\S+) \S+ \S+ \[[^\]]*\] "(?:[^"\\]|\\.)*" (\d{3}) \S+ '
                       r'"(?:[^"\\]|\\.)*" "((?:[^"\\]|\\.)*)"')
_GENERIC_BOT = re.compile(r"bot|crawler|spider|slurp|fetch", re.I)
_KEYS = {
    "agent": ("user_agent", "userAgent", "ua", "http_user_agent", "ClientRequestUserAgent"),
    "status": ("status", "status_code", "statusCode", "EdgeResponseStatus"),
    "ip": ("ip", "remote_addr", "client_ip", "clientIp", "ClientIP"),
}


def parse_line(line: str) -> tuple[str, int, str] | None:
    """(user agent, status, address) of a JSON or combined-format line."""
    line = line.strip()
    if line.startswith("{"):
        try:
            data = json.loads(line)
        except (ValueError, RecursionError):
            return None
        picked = {k: next((data[n] for n in names if data.get(n) not in (None, "")), None)
                  for k, names in _KEYS.items()}
        try:
            return str(picked["agent"] or ""), int(picked["status"]), str(picked["ip"] or "")
        except (TypeError, ValueError):
            return None
    match = _COMBINED.match(line)
    return (match[3], int(match[2]), match[1]) if match else None


def load_ranges(specs: list[str]) -> list[tuple[str | None, object]]:
    """``[TOKEN=]FILE``: vendor JSON with "prefixes", or lines "[token] cidr"."""
    out: list[tuple[str | None, object]] = []
    for spec in specs:
        token, sep, name = spec.partition("=")
        if not sep:
            token, name = None, spec
        try:
            text = Path(name).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise GeoError(f"cannot read the range file {name}: {type(exc).__name__}") from None
        found = []
        try:
            if text.lstrip().startswith("{"):
                for item in json.loads(text)["prefixes"]:
                    found += [(token, v) for k, v in item.items() if k.endswith("Prefix")]
            else:
                for line in text.splitlines():
                    parts = line.split("#", 1)[0].split()
                    if parts:
                        found.append((parts[0] if len(parts) > 1 else token, parts[-1]))
            out += [(t.lower() if t else None, ipaddress.ip_network(v, strict=False))
                    for t, v in found]
        except (ValueError, KeyError, TypeError, AttributeError):
            raise GeoError(f"{name} is not a list of address ranges") from None
    return out


def _inside(address: str, token: str, ranges) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(t in (None, token.lower()) and ip.version == net.version and ip in net
               for t, net in ranges)


def summarize(lines, ranges=(), crawlers: list[dict] | None = None) -> dict:
    """{"rows", "lines", "unparsed", "not_bots"} for an iterable of log lines."""
    crawlers = matrix() if crawlers is None else crawlers
    patterns = [(c, re.compile(rf"(?<![A-Za-z-]){re.escape(c['token'])}(?![A-Za-z-])", re.I))
                for c in sorted(crawlers, key=lambda c: -len(c["token"]))
                if c["token"].lower() not in CONTROL_TOKENS]
    hits: dict[tuple, int] = {}
    total = unparsed = not_bots = 0
    for line in lines:
        if not line.strip():
            continue
        total += 1
        parsed = parse_line(line)
        if parsed is None:
            unparsed += 1
            continue
        agent, status, address = parsed
        crawler = next((c for c, p in patterns if p.search(agent)), None)
        if crawler:
            checked = "ip_verified" if _inside(address, crawler["token"], ranges) \
                else "user_agent_only"
            key = (crawler["token"], crawler["class"], checked, f"{status // 100}xx")
        elif _GENERIC_BOT.search(agent):
            key = ("other", "unknown", "user_agent_only", f"{status // 100}xx")
        else:
            not_bots += 1
            continue
        hits[key] = hits.get(key, 0) + 1
    rows = [{"bot": b, "purpose": p, "verification": v, "status_class": s, "hits": n}
            for (b, p, v, s), n in sorted(hits.items())]
    return {"rows": rows, "lines": total, "unparsed": unparsed, "not_bots": not_bots}
