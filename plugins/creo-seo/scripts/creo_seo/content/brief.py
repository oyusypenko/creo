"""A content brief: facts come from the confirmed part of the facts file only."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import Path

from . import Facts, FactsError, fact_id
from .gate import Routes

TEMPLATE = Path(__file__).resolve().parents[3] / "templates" / "content" / "brief.md"


class BriefError(Exception):
    """Nothing is written; `code` is the exit code."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60].rstrip("-") or fact_id("topic", text)


def _facts_section(facts: Facts, ids: list[str]) -> str:
    known = {f.id: f for f in facts.confirmed}
    waiting = {f.id for f in facts.to_confirm}
    lines = []
    for wanted in dict.fromkeys(ids):
        if wanted in waiting:
            raise BriefError(f'{wanted} is under "To confirm"; it cannot go into a brief')
        if wanted not in known:
            raise BriefError(f"no confirmed fact has the id {wanted}; run: content facts")
        fact = known[wanted]
        dated = f", {fact.date}" if fact.date else ""
        lines.append(f"- [{fact.id}] {fact.claim} (source: {fact.source}{dated})")
    return "\n".join(lines) or ("No confirmed fact was selected. The page states no number, date "
                                "claim or superlative without a source link in the same paragraph.")


def _pages(routes: Routes, family) -> str:
    addresses = (p.rstrip("/") + "/" for p in routes.static)  # the root stays "/"
    found = sorted(a for a in addresses
                   if family.pattern and routes.contract.family_for(a) == family)[:5]
    where = [f"pattern `{family.pattern}`" if family.pattern else "no pattern declared"]
    if family.sitemap:
        where.append(f"sitemap `{family.sitemap}`")
    listed = f"; pages found: {', '.join(found)}" if found else ""
    return f"- {family.id} ({family.kind}): {', '.join(where)}{listed}"


def render(contract, facts: Facts, *, family_id: str, topic: str, fact_ids: list[str],
           today: date) -> str:
    family = next((f for f in contract.families if f.id == family_id), None)
    if family is None:
        known = ", ".join(f.id for f in contract.families) or "none"
        raise BriefError(f"unknown family {family_id!r}; the contract has: {known}", 2)
    topic = " ".join(topic.split())
    if not topic:
        raise BriefError("--topic must say something", 2)
    routes = Routes(contract.root, contract, [])
    converting = [f for f in contract.families if f.conversion_page]
    if family.conversion_page:
        conversion = f"This family is a conversion page.\n{_pages(routes, family)}"
    else:
        conversion = "\n".join(_pages(routes, f) for f in converting) or \
            "The contract marks no family as a conversion page."
    links = "\n".join(_pages(routes, f) for f in contract.families if f.id != family.id) or \
        "The contract declares no other family."
    values = {
        "TOPIC": topic, "FAMILY": family.id, "KIND": family.kind, "DATE": today.isoformat(),
        "SITE": contract.name,
        "LOCALES": ", ".join(family.locales or contract.locales) or "not declared",
        "PRIMARY_STEP": (contract.funnel or {}).get("primary", "no funnel declared"),
        "CONVERSION": conversion, "LINKS": links, "FACTS": _facts_section(facts, fact_ids),
    }
    template = TEMPLATE.read_text(encoding="utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], template)


def write(contract, facts: Facts, *, family_id: str, topic: str, fact_ids: list[str],
          today: date) -> Path:
    folder = contract.role_path("drafts_dir")
    if folder is None:
        raise BriefError("the contract maps no paths.drafts_dir", 3)
    text = render(contract, facts, family_id=family_id, topic=topic, fact_ids=fact_ids, today=today)
    path = folder / f"brief-{family_id}-{slug(topic)}.md"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write(text)
    except FileExistsError:
        raise BriefError(f"the brief exists already and is not overwritten: {path}") from None
    return path
