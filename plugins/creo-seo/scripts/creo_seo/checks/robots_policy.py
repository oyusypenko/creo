"""robots.txt read as policy: named groups, crawler classes, the served file.

The owner's choice per crawler class is read from ``[policy.ai_crawlers]``
(training, search, user_triggered = "allow" or "block") when the contract has
it; there is no default: without it the check says the owner has not chosen
and never chooses.
"""

from __future__ import annotations

import json
from pathlib import Path

from .. import live, robots as robots_module
from ..fetch import FetchError, FetchRefused
from . import Context, check, finding

MATRIX = Path(__file__).resolve().parents[3] / "reference" / "crawler-matrix.json"
CLASSES = ("training", "search", "user_triggered")


def matrix() -> list[dict]:
    return json.loads(MATRIX.read_text(encoding="utf-8"))["crawlers"]


def choices(contract) -> dict[str, str]:
    found = contract.data.get("policy", {}).get("ai_crawlers")
    found = found if isinstance(found, dict) else {}
    return {c: found[c] for c in CLASSES if found.get(c) in ("allow", "block")}


@check("robots_groups", "CRW-03")
def named_groups(context: Context) -> list[dict]:
    """A named group replaces ``*``: it must carry every private rule of it."""
    out = []
    for host in context.hosts():
        status, rules, url = context.robots(host)
        if rules is None:
            if status is None or status >= 500:
                out.append(finding("robots_groups", "fail", f"robots.txt answers {status}" if status
                                   else "robots.txt could not be read", url=url, state="not_read"))
            continue
        for agent in rules.groups:
            lost = rules.lost_rules(agent)
            if lost:
                out.append(finding("robots_groups", "fail", f"the group for {agent} leaves open "
                                   f"what the general group disallows: {', '.join(lost)}",
                                   url=url, catalog="CRW-03"))
    return out


@check("robots_classes", "GEO-05")
def crawler_classes(context: Context) -> list[dict]:
    """Each class of the matrix against the owner's choice; search is never
    blocked without one."""
    if context.contract.stage == "prelaunch":
        return []  # a closed site blocks everything on purpose; see the stage check
    chosen = choices(context.contract)
    out = []
    for host in context.hosts():
        _, rules, url = context.robots(host)
        if rules is None:
            continue
        closed = None
        if not all(rules.is_allowed(c["token"], "/") for c in matrix() if c["class"] in CLASSES):
            closed = context.no_pages(host)
        if closed:
            out.append(finding("robots_classes", "info", f"{host} keeps crawlers out and has no "
                               f"pages to show them ({closed}): nothing to fix, as long as public "
                               "pages carry their content without it", url=url))
            continue
        for name in CLASSES:
            tokens = [c["token"] for c in matrix() if c["class"] == name]
            blocked = [t for t in tokens if not rules.is_allowed(t, "/")]
            wanted = chosen.get(name)
            if wanted == "allow" and blocked:
                out.append(finding("robots_classes", "fail", f"{host}: the owner allows {name} "
                                   f"crawlers, robots.txt blocks: {', '.join(blocked)}",
                                   url=url, catalog="GEO-05"))
            elif wanted == "block" and len(blocked) < len(tokens):
                open_ones = [t for t in tokens if t not in blocked]
                out.append(finding("robots_classes", "warn", f"{host}: the owner blocks {name} "
                                   f"crawlers, robots.txt leaves open: {', '.join(open_ones)}",
                                   url=url, catalog="GEO-05"))
            elif wanted is None and name == "search" and blocked:
                out.append(finding("robots_classes", "fail", f"{host}: search crawlers blocked with "
                                   f"no recorded decision: {', '.join(blocked)}",
                                   url=url, catalog="GEO-05"))
            elif wanted is None:
                state = f"blocks {', '.join(blocked)}" if blocked else "allows all of them"
                out.append(finding("robots_classes", "info", f"{host}: owner has not chosen for "
                                   f"{name} crawlers; robots.txt {state}", url=url, catalog="GEO-05"))
    return out


def _rules(parsed: robots_module.Robots) -> dict[str, set[tuple[bool, str]]]:
    return {agent: set(group.rules) for agent, group in parsed.groups.items()}


@check("robots_served", "CRW-02", modules=("edge",))
def served_file(context: Context) -> list[dict]:
    """The live robots.txt against the one the local build serves."""
    local_url = context.contract.repo.get("commands", {}).get("local_url")
    url = context.view.public_origin + "/robots.txt"

    def skipped(why: str) -> list[dict]:
        return [finding("robots_served", "info", f"served and repository robots.txt were not "
                        f"compared: {why}", url=url, catalog="CRW-02", state="not_read")]

    if context.view.local:
        return skipped("this run reads the local build only")
    if not local_url:
        return skipped("repo.commands.local_url is not set")
    status, served, _ = context.robots(context.hosts()[0])
    local = live.View(context.contract, local_url)
    try:
        response, _ = live.get(url, local)
    except (FetchRefused, FetchError):
        return skipped("the local build does not answer")
    if response.status != 200 or served is None:
        return skipped(f"local answers {response.status}, live answers {status}")
    wanted = robots_module.parse(response.text())
    differences = []
    mine, theirs = _rules(wanted), _rules(served)
    for agent in sorted(mine.keys() | theirs.keys()):
        if mine.get(agent) != theirs.get(agent):
            differences.append(f"group {agent}")
    if set(wanted.sitemaps) != set(served.sitemaps):
        differences.append("sitemap lines")
    if not differences:
        return []
    return [finding("robots_served", "fail", "the served robots.txt differs from the local build: "
                    + ", ".join(differences), url=url, catalog="CRW-02")]
