"""Off-site presence: who is cited when the brand is absent, and the listing tracker.

The engine never submits a listing or sends outreach. It writes drafts into the
contract's drafts folder; the owner sends them.
"""

from __future__ import annotations

import re
import tomllib
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from .. import minischema
from . import GeoError, finding
from .panel import names_in, on_hosts

SENDER_NOTE = "The owner sends this. The engine has sent and submitted nothing."


def _domain(url: str) -> str:
    text = url if "://" in url else "https://" + url
    return (urlsplit(text).hostname or "").lower().removeprefix("www.")


def cited_domains(panel: dict, records: list[dict], hosts: list[str]) -> dict:
    """Third-party domains cited in answers that do not name the brand, with n."""
    absent = [r for r in records if r.get("state", "sampled") == "sampled"
              and not names_in(r["answer_text"], panel["brand_terms"])]
    counts: dict[str, list] = {}
    competitors: dict[str, int] = {}
    for record in absent:
        for domain in {_domain(u) for u in record["cited_urls"] if not on_hosts(u, hosts)} - {""}:
            entry = counts.setdefault(domain, [0, set(), set()])
            entry[0] += 1
            entry[1].add(record["prompt_id"])
            entry[2].add(record["engine"])
        for name in names_in(record["answer_text"], panel.get("competitors", [])):
            competitors[name] = competitors.get(name, 0) + 1
    rows = [{"domain": d, "answers": c, "prompts": sorted(p), "engines": sorted(e)}
            for d, (c, p, e) in sorted(counts.items(), key=lambda i: (-i[1][0], i[0]))]
    return {"state": "sampled" if absent else "not_read", "n": len(absent), "domains": rows,
            "competitors": dict(sorted(competitors.items(), key=lambda i: (-i[1], i[0]))),
            **({} if absent else {"reason": "no sampled answer without the brand"})}


def listings_path(contract, given: str | None = None) -> Path | None:
    """``--file``, else listings.toml next to the prompt panel."""
    if given:
        return Path(given)
    panel = contract.role_path("prompt_panel")
    return panel.parent / "listings.toml" if panel else None


def load_listings(contract, given: str | None = None) -> dict | None:
    """The validated tracker, or None when there is no file."""
    path = listings_path(contract, given)
    if path is None or not path.is_file():
        if given:
            raise GeoError(f"there is no file {given}")
        return None
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise GeoError(f"{path}: not a TOML file: {exc}") from None
    data = {**data, "listing": [{k: v.isoformat() if isinstance(v, date) else v
                                 for k, v in item.items()} if isinstance(item, dict) else item
                                for item in data.get("listing", [])]}
    broken = minischema.errors(minischema.validate(data, minischema.load_schema("listings")))
    if broken:
        raise GeoError(f"{path}: " + "; ".join(f"{p.path}: {p.message}" for p in broken[:5]))
    data["file"] = str(path)
    return data


def listing_report(data: dict | None, today: str) -> dict:
    """Counts by state, listings_live and the findings of the tracker."""
    if data is None:
        return {"listings_live": {"value": None, "state": "unavailable",
                                  "reason": "there is no listing tracker"},
                "listings": [], "counts": {}, "findings": []}
    counts: dict[str, int] = {}
    findings = []
    interval = data.get("review_interval_days")
    for item in data["listing"]:
        counts[item["state"]] = counts.get(item["state"], 0) + 1
        evidence = f"{data['file']}: {item['name']}"
        age = (date.fromisoformat(today) - date.fromisoformat(item["date"])).days
        catalog = "GEO-03" if item.get("kind") == "assistant_directory" else "TRU-01"
        if item["state"] == "rejected":
            findings.append(finding("listing.rejected", "warn", f"{item['name']} was rejected on "
                                    f"{item['date']}", evidence, catalog_id=catalog))
        elif interval and item["state"] != "live" and age > interval:
            findings.append(finding("listing.stale", "warn", f"{item['name']} has been "
                                    f"'{item['state']}' for {age} days", evidence,
                                    catalog_id=catalog))
    return {"listings_live": {"value": counts.get("live", 0), "state": "measured"},
            "listings": data["listing"], "counts": counts, "findings": findings}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "listing"


def write_drafts(contract, data: dict | None, confirmed: list[str]) -> list[str]:
    """One draft per proposed listing; an existing draft is never overwritten."""
    folder = contract.role_path("drafts_dir")
    if folder is None:
        raise GeoError("the contract does not map paths.drafts_dir", 3)
    facts = "\n".join(f"- {c}" for c in confirmed) or "- (no confirmed fact yet)"
    written = []
    for item in (data or {}).get("listing", []):
        path = folder / f"listing-{_slug(item['name'])}.md"
        if item["state"] != "proposed" or path.exists():
            continue
        text = (f"# Listing draft: {item['name']}\n\n{SENDER_NOTE}\n\n"
                f"- Where: {item.get('url', 'not recorded')}\n- Product: {contract.name}\n"
                f"- Site: {contract.url}\n\n## Confirmed facts to draw on\n\n{facts}\n\n"
                "## Text\n\nTo be written from the facts above only.\n")
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(str(path))
    return written
