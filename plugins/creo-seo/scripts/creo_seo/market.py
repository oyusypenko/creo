"""Market data: what a third-party SEO data service says about the site and its competitors.

Rules held here: every figure of the service is an estimate, and no market
reading takes part in a verdict, a gate, a panel figure or an alarm; it is
never shown as the site's own traffic. A check whose reading is missing is
``not_read``, never a pass. An inbound target is called broken only when the
engine's own fetch answers 404 or 410. The engine sends no outreach and
changes nothing at the service or the edge.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

from . import geo, live, market_joined, runstore
from .collectors.market import CAPABILITIES, ROWS_PER_LIST
from .fetch import FetchError, FetchRefused

CHECKS_NAME = "market"
FRESH_DAYS = 35          # an older reading is not judged
REFRESH_DAYS = 7         # the service is read at most this often for one capability
WEEKLY = ("market_links", "market_ranks", "market_ai", "market_crawl")
ON_DEMAND = ("market_serp",)   # read per target search, when content is prepared
ROUTINES = ("baseline", "audit", "weekly", "daily")
USAGE = "market_usage"
# The order of a read: (step, capabilities, needs a project, baseline only, what to read).
STEPS = (
    ("usage", (), False, False, "the account's limits and usage"),
    ("project", (), False, False,
     "the site's own project: does it exist, is the search console connected to it, how many "
     "searches are tracked (stored with the usage)"),
    ("totals", ("market_links", "market_keywords"), False, False,
     "totals for the site and every competitor in one batched read"),
    ("own_linking", ("market_links",), False, False,
     "the site's linking domains that are not flagged as spam: live, one row per domain, and "
     "their number"),
    ("link_changes", ("market_links",), False, False,
     "linking domains gained and lost since {since}, without spam, each with the page linked"),
    ("broken_inbound", ("market_links",), False, False,
     "inbound links to pages that do not answer"),
    ("linked_pages", ("market_links",), False, False,
     "the site's most-linked pages, each with its linking domains"),
    ("competitor_linking", ("market_links",), False, True,
     "each competitor's linking domains"),
    ("own_ranked", ("market_keywords",), False, False, "the searches the site ranks for"),
    ("competitor_ranked", ("market_keywords",), False, True,
     "each competitor's ranked searches and top pages"),
    ("competing_sites", ("market_keywords",), False, False,
     "sites that compete for the same searches, shown to the owner as suggestions"),
    ("ai_citations", ("market_ai",), False, False,
     "AI-assistant citations and the pages cited (not read when the plan lacks it)"),
    ("tracked", ("market_ranks",), True, False, "tracked searches"),
    ("crawl", ("market_crawl",), True, False, "the service's crawl of the site"),
    ("usage_again", (), False, False, "usage again; record the difference"),
)
NO_PROJECT = "no project in the service yet"
# The service can hold the site's own search console figures: measured, first-party, and
# complete where a browser shows one page of a table. (variant, what to read)
CONSOLE = "search_performance"
CONSOLE_READS = (
    ("queries", "every search query of the last 90 days from the search console connected to "
                    "the service (first-party, measured)"),
    ("daily", "clicks and impressions by day for the last 112 days from the same console, so "
                   "that excluded days can be left out of a comparison"))
NO_CONSOLE = "the search console is not connected to the project in the service"
FIRST_CHANGES_DAYS = 90  # how far back gained and lost links go when nothing was read before
NEW_LINKS_SHOWN = 10
RETRIEVED = "the counts include answers that only retrieved a page, without citing it"
_AI_ISSUE = re.compile(r"\bAI\b|\bLLM|ai[ _-](bot|crawler|search|agent)", re.IGNORECASE)
GAP_RATIO = 0.5          # far below: under half of the competitors' median
SPAM_SHARE = 0.3
CITATION_RATIO = 0.5
SIDE_BY_SIDE = 5         # console and service link counts this far apart are noted
FETCH_CAP = 50
TOP_KEYWORDS = 20
LISTS = {"keyword_gap": "lists/keyword-gap.json", "link_gap": "lists/link-gap.json",
         "broken_inbound": "lists/broken-inbound.json",
         "page_problems": "lists/page-problems.json",
         "family_presence": "lists/family-presence.json",
         "crawl_second_opinion": "lists/crawl-second-opinion.json",
         "lost_links": "lists/lost-links.json", "new_links": "lists/new-links.json",
         "tracked_searches": "lists/tracked-searches.json"}
RECIPES = Path(__file__).resolve().parents[2] / "reference" / "console-recipes"

# check name -> catalog id, in the order of the report
CHECKS = {"market_authority": "TRU-02", "market_spam_domains": "TRU-03",
          "market_broken_inbound": "TRU-04", "market_link_gap": "TRU-05",
          "market_ai_citations": "GEO-06", "market_crawler": "CRW-09",
          "market_tracked": "MSR-08", "market_positions": None, "market_link_value": "TRU-06",
          "market_page_problems": "IDX-11", "market_presence": "TRU-07",
          "market_policy": "IDX-12", "market_setup": None,
          "market_gained_links": "TRU-06", "market_lost_links": None}
# check name -> the capabilities whose readings it uses
USES = {"market_authority": ("market_links",), "market_spam_domains": ("market_links",),
        "market_broken_inbound": ("market_links",), "market_link_gap": ("market_links",),
        "market_ai_citations": ("market_ai",), "market_crawler": ("market_crawl",),
        "market_tracked": ("market_ranks",), "market_positions": ("market_ranks",),
        "market_link_value": ("market_links",),
        "market_page_problems": ("market_keywords", "market_ai", "market_links"),
        "market_presence": ("market_links", "market_keywords", "market_ai"),
        "market_policy": ("market_links", "market_keywords", "market_ai"),
        "market_gained_links": ("market_links",), "market_lost_links": ("market_links",)}
_TARGETS_HEADING = re.compile(r"^#{2,3} +Target searches\b", re.IGNORECASE)


# -- reading -----------------------------------------------------------------

def declared(contract) -> list[str]:
    """The declared market capabilities, in order of value."""
    return [c for c in CAPABILITIES
            if (contract.source(c) or {}).get("access", "none") != "none"]


def undecided(contract) -> bool:
    """Neither a market source nor "there is none" is written in the contract."""
    return contract.market.get("service") != "none" \
        and all(contract.source(c) is None for c in CAPABILITIES)


def recipe(contract, capability: str) -> str | None:
    """The recipe file of the capability's provider, when there is one."""
    provider = str((contract.source(capability) or {}).get("provider", ""))
    if re.fullmatch(r"[a-z0-9-]+", provider) and (RECIPES / f"{provider}.md").is_file():
        return f"reference/console-recipes/{provider}.md"
    return None


def setup_file(contract) -> str | None:
    """The set-up procedure of the first declared provider that has one."""
    for capability in declared(contract):
        found = recipe(contract, capability)
        if found and (RECIPES / f"{Path(found).stem}-setup.md").is_file():
            return f"reference/console-recipes/{Path(found).stem}-setup.md"
    return None


def metered(contract, capability: str) -> bool:
    return (contract.source(capability) or {}).get("metered", True) is not False


def usage(contract, run_date: str) -> dict | None:
    """The latest usage reading of the running period, or None."""
    env = latest(contract, USAGE, run_date, max_age=None)
    if not env or not env.get("rows"):
        return None
    row = env["rows"][0]
    reset = row.get("reset_date")
    current = run_date < reset if reset else env["run_date"][:7] == run_date[:7]
    return {**row, "run_date": env["run_date"], "data_date": env.get("data_through"),
            "current": current}


def units(contract, run_date: str) -> dict:
    """Units used and left, and where the figure comes from."""
    found = usage(contract, run_date)
    cap = contract.market.get("units_per_month")
    limit = None
    if found and found["current"] and found.get("units_used") is not None:
        used, limit = found["units_used"], found.get("units_limit")
        source = f"the usage reading of {found['run_date']}"
    else:
        used, source = units_used(contract, run_date), "summed from stored readings"
    ceilings = [c - used for c in (cap, limit) if c is not None]
    return {"units_used": used, "units_source": source, "units_per_month": cap,
            "units_limit": limit, "units_left": max(min(ceilings), 0) if ceilings else None}


def units_line(contract, run_date: str) -> str:
    found = units(contract, run_date)
    cap, limit = found["units_per_month"], found["units_limit"]
    text = f"market data units used this month: {found['units_used']} ({found['units_source']})"
    text += f", project cap {cap}" if cap else ", no project cap"
    if limit is not None:
        text += f", account limit {limit}"
    if found["units_left"] is not None:
        text += f", {found['units_left']} left"
    return text


def ai_checks(contract, run_date: str) -> dict:
    """AI-visibility checks are metered apart from units; None is not read."""
    found = usage(contract, run_date)
    found = found if found and found["current"] else {}
    used, limit = found.get("ai_checks_used"), found.get("ai_checks_limit")
    cap = contract.market.get("ai_checks_per_month")
    ceilings = [c - used for c in (cap, limit) if c is not None and used is not None]
    return {"used": used, "limit": limit, "cap": cap,
            "left": max(min(ceilings), 0) if ceilings else None}


def _runs(contract) -> list[str]:
    """Run dates that have a folder, newest first."""
    base = runstore.runs_dir(contract)
    found = []
    for path in base.iterdir() if base.is_dir() else []:
        try:
            found.append(runstore.check_date(path.name))
        except runstore.RunStoreError:
            continue
    return sorted(found, reverse=True)


def latest(contract, capability: str, run_date: str,
           max_age: int | None = FRESH_DAYS) -> dict | None:
    """The newest stored reading on or before ``run_date``, not older than ``max_age``."""
    oldest = None if max_age is None else (
        date.fromisoformat(run_date) - timedelta(days=max_age)).isoformat()
    for day in _runs(contract):
        if day > run_date or (oldest and day < oldest):
            continue
        env = runstore.load_reading(contract, day, capability)
        if env and env.get("status") != "unavailable":
            return {**env, "run_date": day}
    return None


def units_used(contract, run_date: str) -> int:
    """Units stated by the stored readings of the run date's month."""
    total = 0
    for day in _runs(contract):
        if day[:7] != run_date[:7]:
            continue
        for name, env in runstore.list_readings(contract, day).items():
            if name.partition(".")[0] in CAPABILITIES:
                total += env.get("units_used") or 0
    return total


def _rows(env: dict | None, kind: str) -> list[dict]:
    return [r for r in (env or {}).get("rows", []) if r.get("kind") == kind]


def _total(env: dict | None, name: str):
    return (env or {}).get("totals", {}).get(name)


def _was_read(env: dict | None, kind: str, total: str) -> bool:
    """A section was read when it has rows or the record states its total."""
    return env is not None and (bool(_rows(env, kind)) or _total(env, total) is not None)


def _tag(env: dict) -> str:
    partial = ", partial" if env.get("row_limit_hit") else ""
    return f"estimate, data {env.get('data_through')}{partial}"


# -- plan --------------------------------------------------------------------

def _refused(env: dict | None) -> bool:
    return _total(env, "reached") is False or (_total(env, "http_status") or 0) >= 400


def hints(contract, run_date: str) -> list[str]:
    """The set-up steps still open, as far as readings say; nothing unread is a hint."""
    found = usage(contract, run_date) or {}
    have = declared(contract)
    out = []
    if found.get("project_exists") is False:
        out.append("no project for the site in the service yet")
    if found.get("project_exists") and found.get("ownership_verified") is False:
        out.append("ownership of the site is not verified in the service")
    if "market_ranks" in have and _total(latest(contract, "market_ranks", run_date, None),
                                         "tracked") == 0:
        out.append("no tracked searches yet")
    if "market_crawl" in have:
        crawl = latest(contract, "market_crawl", run_date, None)
        if crawl and _refused(crawl):
            out.append("the service's crawler is refused; the edge decision is the owner's")
        elif found.get("project_exists") and (not crawl or _total(crawl, "pages_crawled") == 0):
            out.append("the service's crawl never ran")
    if have and found.get("console_connected") is False:
        out.append(f"{NO_CONSOLE}; connecting it is the owner's act")
    tracked = found.get("tracked_used")
    for capability in CAPABILITIES:
        if have and capability not in ON_DEMAND and contract.source(capability) is None:
            what = f"; the service tracks {tracked} searches nobody reads" \
                if capability == "market_ranks" and tracked else ""
            out.append(f"{capability} is not declared, so it is not read{what}: declare it, or "
                       'write access = "none"')
    return out


def _stored(contract, run_date: str, variant: str) -> str | None:
    """The newest run that holds this cut of the console's figures."""
    for day in _runs(contract):
        env = runstore.load_reading(contract, day, CONSOLE, variant) if day <= run_date else None
        if env and env.get("status") != "unavailable":
            return day
    return None


def console_steps(contract, run_date: str) -> list[dict]:
    """Console figures read through the service, where no script already reads the console."""
    access = (contract.source(CONSOLE) or {}).get("access")
    if access not in ("browser", "mcp", "csv") or not any(
            contract.source(c)["access"] == "mcp" for c in declared(contract)):
        return []
    found = usage(contract, run_date) or {}
    why = NO_PROJECT if found.get("project_exists") is False else \
        NO_CONSOLE if found.get("console_connected") is False else None
    steps = []
    for variant, text in CONSOLE_READS:
        last = _stored(contract, run_date, variant)
        if last and (date.fromisoformat(run_date) - date.fromisoformat(last)).days < REFRESH_DAYS:
            continue
        steps.append({"step": f"console_{variant}", "capabilities": [CONSOLE], "not_read": why,
                      "read": f"{text}: data ingest {CONSOLE} --variant {variant}"})
    return steps


def changes_since(contract, run_date: str) -> str:
    """From when gained and lost links are read: the reading before, else a fixed time back."""
    before = (date.fromisoformat(run_date) - timedelta(days=1)).isoformat()
    last = latest(contract, "market_links", before, max_age=None)
    return last["run_date"] if last else (
        date.fromisoformat(run_date) - timedelta(days=FIRST_CHANGES_DAYS)).isoformat()


def plan(contract, run_date: str, routine: str = "baseline") -> dict:
    """What one routine reads, in order, and what is left of the units."""
    have = declared(contract)
    if routine == "weekly":
        chosen = [c for c in have if c in WEEKLY]
    elif routine == "daily":
        chosen = [c for c in have if not metered(contract, c)]
    else:
        chosen = have
    reads = []
    for capability in chosen:
        if capability in ON_DEMAND:
            continue
        source = contract.source(capability)
        last = latest(contract, capability, run_date, max_age=None)
        # The audit uses a stored reading as long as the checks accept it; a free one is renewed.
        wait = FRESH_DAYS + 1 if routine == "audit" and metered(contract, capability) \
            else REFRESH_DAYS
        next_day = None if last is None else (
            date.fromisoformat(last["run_date"]) + timedelta(days=wait)).isoformat()
        reads.append({"capability": capability, "access": source["access"],
                      "provider": source.get("provider"), "metered": metered(contract, capability),
                      "recipe": recipe(contract, capability),
                      "weekly": capability in WEEKLY,
                      "last_read": None if last is None else last["run_date"],
                      "due": next_day is None or run_date >= next_day})
    left = units(contract, run_date)
    if routine == "audit":
        for item in reads:
            if item["metered"] and left["units_left"] == 0:
                item["due"] = False
    named = contract.market.get("competitors", [])
    no_project = (usage(contract, run_date) or {}).get("project_exists") is False
    due = [r["capability"] for r in reads if r["due"]]
    steps = []
    console = console_steps(contract, run_date)
    for name, capabilities, project, baseline_only, text in STEPS:
        mine = [c for c in capabilities if c in (due if routine == "audit" else chosen)]
        if name == "competing_sites" and (named or routine == "weekly"):
            continue
        if name == "project" and routine == "daily":
            continue
        if routine == "audit" and not due and not (name == "project" and console):
            continue  # the console reads need the project, and cost nothing
        if not chosen or (capabilities and not mine) or (baseline_only and routine != "baseline"):
            continue
        steps.append({"step": name, "capabilities": mine,
                      "read": text.format(since=changes_since(contract, run_date)),
                      "not_read": NO_PROJECT if project and no_project else None})
    logs = contract.source("crawler_logs") or {}
    if routine == "daily":
        steps = _daily_steps(contract, steps)
    else:  # free and first-party: read even when every metered reading is still good
        last = [s for s in steps if s["step"] == "usage_again"]
        steps = [s for s in steps if s not in last] + console + last
    if steps and logs.get("access") == "mcp" and routine in ("baseline", "audit"):
        steps.append({"step": "crawler_visits", "capabilities": ["crawler_logs"],
                      "read": "crawler visits with their status codes (first-party, measured): "
                              "data ingest crawler_logs", "not_read": None})
    return {"run_date": run_date, "routine": routine, "reads": reads, "steps": steps,
            "competitors": contract.market.get("competitors", []),
            "rows_per_list": contract.market.get("rows_per_list", ROWS_PER_LIST),
            **left, "suggestions": [] if named else suggestions(contract, run_date),
            "ai_checks": ai_checks(contract, run_date),
            "setup": setup_file(contract), "hints": hints(contract, run_date)}


def _daily_steps(contract, steps: list[dict]) -> list[dict]:
    """Unmetered reads only: usage, the two first-party feeds, then the crawl."""
    def feed(capability: str) -> bool:
        source = contract.source(capability) or {}
        providers = {(contract.source(c) or {}).get("provider") for c in declared(contract)}
        return source.get("access") == "mcp" and source.get("provider") in providers - {None}

    first = [s for s in steps if s["step"] == "usage"]
    if not first and (feed("crawler_logs") or feed("analytics")):
        first = [{"step": "usage", "capabilities": [], "read": STEPS[0][4], "not_read": None}]
    for name, capability, text in (
            ("crawler_visits", "crawler_logs",
             "crawler visits with their status codes (first-party, measured)"),
            ("channel_visits", "analytics", "visits by channel (first-party, measured)")):
        if feed(capability):
            first.append({"step": name, "capabilities": [capability], "read": text,
                          "not_read": None})
    return first + [s for s in steps if s["step"] not in ("usage", "usage_again")] \
        + [s for s in steps if s["step"] == "usage_again"]


def capped(env: dict | None) -> bool:
    """The crawl stopped at its page cap: it has not seen the whole site."""
    return _total(env, "cap_hit") is True


_WHOLE_SITE = re.compile(r"orphan|internal link|incoming|crawl depth|\bdepth\b", re.IGNORECASE)
UNRELIABLE = "capped crawl: not reliable"


def needs_whole_site(issue: str) -> bool:
    return bool(_WHOLE_SITE.search(issue))


def cited_word(env: dict | None) -> str:
    return "cited or retrieved" if _total(env, "includes_retrieved") else "citations"


def suggestions(contract, run_date: str) -> list[dict]:
    """Competing sites the service shows; the owner chooses, nothing is written here."""
    if "market_keywords" not in declared(contract):
        return []
    env = latest(contract, "market_keywords", run_date, max_age=None)
    rows = [r for r in _rows(env, "competing_site") if not _site(contract, r["host"])]
    rows.sort(key=lambda r: (-(r.get("shared_keywords") or 0), r["host"]))
    return [{"host": r["host"].lower(), "shared_keywords": r.get("shared_keywords"),
             "data_date": env.get("data_through")} for r in rows]


# -- check -------------------------------------------------------------------

class _Result:
    def __init__(self) -> None:
        self.findings: list[dict] = []
        self.judged: list[str] = []
        self.notes: list[str] = []

    def add(self, check: str, level: str, message: str, evidence: str,
            state: str = "estimated", owner: bool = False, kind: str | None = None,
            family: str | None = None) -> None:
        if state != "measured" and level == "fail":
            level = "warn"  # an estimate alone never fails
        row = {"id": check, "catalog_id": CHECKS[check], "level": level, "family": family,
               "state": state, "evidence": evidence, "message": message}
        if state != "measured":
            row["status"] = "not_read" if state == "not_read" else "info"  # never an open figure
        if owner:
            row["owner_action"] = True
        if kind:
            row["kind"] = kind
        self.findings.append(row)
        if state != "not_read" and check not in self.judged:
            self.judged.append(check)

    def unread(self, check: str, why: str) -> None:
        self.add(check, "info", f"{check}: not read: {why}", "market data", state="not_read")

    def passed(self, check: str) -> None:
        if check not in self.judged:
            self.judged.append(check)


def _evidence(env: dict, capability: str) -> str:
    return f"market data reading {capability} ({_tag(env)})"


def _no_reading(capability: str) -> str:
    return f"no {capability} reading of the last {FRESH_DAYS} days"


def _authority(links: dict | None, out: _Result) -> None:
    check = "market_authority"
    if links is None:
        return out.unread(check, _no_reading("market_links"))
    own = _total(links, "linking_domains")
    others = {r["host"]: r["linking_domains"] for r in _rows(links, "competitor")
              if r.get("linking_domains") is not None}
    if own is None or not others:
        return out.unread(check, "the reading holds no linking domain count for the site and at "
                                 "least one named competitor")
    middle = median(others.values())
    if own >= GAP_RATIO * middle:
        return out.passed(check)
    shown = ", ".join(f"{h} {n}" for h, n in sorted(others.items()))
    out.add(check, "warn", f"linking domains far below the named competitors (estimate): "
            f"{own} against {shown}", _evidence(links, "market_links"))


def _spam(links: dict | None, out: _Result) -> None:
    check = "market_spam_domains"
    spam, total = _total(links, "spam_domains"), _total(links, "linking_domains")
    real = _total(links, "real_linking_domains")
    if spam is None and real is not None and total is not None:
        spam = max(total - real, 0)
    if spam is None:  # count the flags on the site's own linking domains
        flagged = list({r["domain"]: r["spam"] for r in _own(links, "linking_domain")
                        if r.get("spam") is not None and r.get("change") != "lost"}.values())
        # A list without one flagged domain, shorter than the total, was read without spam.
        if flagged and (any(flagged) or total is None or total <= len(flagged)):
            spam, total = sum(flagged), len(flagged)
    if spam is None or not total:
        return out.unread(check, _no_reading("market_links") if links is None else
                          "the reading holds no count of linking domains flagged as spam")
    if spam / total < SPAM_SHARE:
        return out.passed(check)
    out.add(check, "warn", f"{spam} of {total} linking domains are flagged as spam by the "
            "service (estimate); the default is never to disavow, the owner decides",
            _evidence(links, "market_links"), owner=True)


def _fetch_status(view, url: str) -> int | None:
    try:
        return live.get(url, view)[0].status
    except (FetchRefused, FetchError):
        return None


def _broken_inbound(links: dict | None, view, out: _Result) -> list[dict] | None:
    """Confirm every target with a fetch; only 404 and 410 enter the finding."""
    check = "market_broken_inbound"
    if not _was_read(links, "broken_inbound", "broken_inbound"):
        out.unread(check, _no_reading("market_links") if links is None else
                   "inbound links to failing pages are not in the reading")
        return None
    targets: dict[str, int] = {}
    for row in _rows(links, "broken_inbound"):
        targets[row["url"]] = targets.get(row["url"], 0) + (row.get("links") or 0)
    ordered = sorted(targets, key=lambda u: (-targets[u], u))
    listed, unconfirmed = [], 0
    for index, url in enumerate(ordered):
        status = _fetch_status(view, url) if index < FETCH_CAP else None
        confirmed = status in (404, 410)
        unconfirmed += index < FETCH_CAP and status is None
        listed.append({"url": url, "links_estimate": targets[url], "status": status,
                       "checked": index < FETCH_CAP, "confirmed": confirmed})
        if confirmed:
            out.add(check, "fail", f"inbound links point to a page that answers {status}: "
                    "redirect it to the closest live page", url, state="measured")
    out.passed(check)
    if len(ordered) > FETCH_CAP:
        out.notes.append(f"{len(ordered) - FETCH_CAP} inbound targets were not checked (cap "
                         f"{FETCH_CAP} a run)")
    if unconfirmed:
        out.notes.append(f"{unconfirmed} inbound target(s) could not be fetched: not confirmed")
        if not any(r["confirmed"] for r in listed):
            out.judged.remove(check)
            out.unread(check, f"{unconfirmed} inbound target(s) could not be fetched")
    return listed


def _own(env: dict | None, kind: str, contract=None) -> list[dict]:
    """Rows of the site itself: no host, or one of its hosts."""
    return [r for r in _rows(env, kind)
            if not r.get("host") or (contract and _site(contract, r["host"]))]


def _site(contract, host: str) -> bool:
    return any(host.lower() == h.lower().removeprefix("*.") for h in contract.hosts)


def _theirs(contract, env: dict | None, kind: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for row in _rows(env, kind):
        if row.get("host") and not _site(contract, row["host"]):
            out.setdefault(row["host"].lower(), []).append(row)
    return out


def _computed_link_gap(contract, links: dict | None) -> list[dict] | None:
    """Domains that link to two or more competitors and are not in the site's own list."""
    theirs = _theirs(contract, links, "linking_domain")
    own = {r["domain"].lower() for r in _own(links, "linking_domain", contract)
           if r.get("change") != "lost"}
    if len(theirs) < 2 or not (own or _total(links, "linking_domains") == 0):
        return None
    found: dict[str, dict] = {}
    for host, rows in theirs.items():
        for row in rows:
            domain = row["domain"].lower()
            if domain in own or row.get("spam"):
                continue
            entry = found.setdefault(domain, {"domain": domain, "authority": None,
                                              "competitors": set()})
            entry["competitors"].add(host)
            if row.get("authority") is not None:
                entry["authority"] = max(entry["authority"] or 0, row["authority"])
    return [{**e, "competitors": sorted(e["competitors"])} for e in found.values()]


def _link_gap(contract, links: dict | None, out: _Result) -> list[dict] | None:
    check = "market_link_gap"
    if _was_read(links, "link_gap", "link_gap"):  # a ready-made list of the service
        rows = [{"domain": r["domain"], "authority": r.get("authority"),
                 "competitors": sorted(set(r["competitors"]))} for r in _rows(links, "link_gap")]
    else:
        rows = _computed_link_gap(contract, links)
    if rows is None:
        out.unread(check, _no_reading("market_links") if links is None else
                   "the reading holds no link gap list, and not the linking domains of the site "
                   "and two competitors")
        return None
    rows = [r for r in rows if len({c.lower() for c in r["competitors"]}) >= 2]
    rows.sort(key=lambda r: (-(r["authority"] or 0), r["domain"]))
    if rows:
        if links.get("row_limit_hit"):
            out.notes.append("the linking domain lists are partial: a listed site may already "
                             "link to the project")
        out.add(check, "warn", f"{len(rows)} site(s) link to two or more competitors and not to "
                f"the project (estimate): an outreach list for the owner in {LISTS['link_gap']}; "
                "the engine sends nothing", _evidence(links, "market_links"), owner=True)
    else:
        out.passed(check)
    return rows


def _by_assistant(rows: list[dict]) -> dict[str, int]:
    found: dict[str, int] = {}
    for row in rows:
        found[row["assistant"]] = found.get(row["assistant"], 0) + row["citations"]
    return found


def _ai(env: dict | None, out: _Result) -> None:
    check = "market_ai_citations"
    if env is None:
        return out.unread(check, _no_reading("market_ai"))
    own = _by_assistant(_rows(env, "assistant"))
    others: dict[str, list[dict]] = {}
    for row in _rows(env, "competitor"):
        others.setdefault(row["host"], []).append(row)
    if not others or not (own or _total(env, "citations") is not None):
        return out.unread(check, "the reading holds no citation count for the site and at least "
                                 "one named competitor")
    cited = {a for rows in others.values() for a, n in _by_assistant(rows).items() if n}
    # "none" needs a recorded 0: an assistant without a row of its own was not read.
    silent = sorted(a for a in cited if own.get(a) == 0)
    total = _total(env, "citations")
    total = sum(own.values()) if total is None else total
    middle = median(sum(_by_assistant(rows).values()) for rows in others.values())
    problems = []
    if silent:
        problems.append(f"none on {', '.join(silent)}, where a competitor is cited")
    retrieved = _total(env, "includes_retrieved")
    if total < CITATION_RATIO * middle:
        what = "answers cited or retrieved" if retrieved else "citations"
        problems.append(f"{total} {what} against a competitor median of {middle:g}")
    if problems:
        head = "AI answers that cite or retrieve the site (estimate) are behind" if retrieved \
            else "AI-assistant citations (estimate) are behind"
        text = "; ".join(problems)
        if retrieved:
            text = text.replace("is cited", "is cited or retrieved") + f"; {RETRIEVED}"
        out.add(check, "warn", f"{head} the named competitors: {text}", _evidence(env, "market_ai"))
    else:
        out.passed(check)



def _crawler(env: dict | None, out: _Result, refusal: str | None = None) -> None:
    check = "market_crawler"
    reached, status = _total(env, "reached"), _total(env, "http_status")
    if refusal and not (env and reached):
        confirmed = f"; confirmed by {refusal}"
    else:
        confirmed = f"; confirmed by the market_crawl reading of {env['run_date']}" if env else ""
    if refusal and (env is None or (reached is None and status is None)):
        return out.add(check, "warn", "the data service's crawler is refused by robots rules or "
                       f"the edge{confirmed}; the decision is the owner's, the engine never "
                       "changes the edge", refusal, state="measured", owner=True)
    if env is None or (reached is None and status is None):
        return out.unread(check, _no_reading("market_crawl") if env is None else
                          "the reading does not say whether the crawler reached the site")
    if reached is False or (status or 0) >= 400:
        answer = f" (HTTP {status})" if status else ""
        out.add(check, "warn", f"the data service's crawler cannot reach the site{answer}; "
                "whether the edge lets it through is the owner's decision, the engine never "
                "changes the edge" + confirmed, _evidence(env, "market_crawl"), owner=True)
    else:
        out.passed(check)


def _normal(text: str) -> str:
    return " ".join(text.split()).casefold()


def target_searches(contract) -> list[str]:
    """The list items under "Target searches" in the operating plan."""
    path = contract.role_path("plan")
    if path is None or not path.is_file():
        return []
    found, inside = [], False
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if line.startswith("#"):
            inside = bool(_TARGETS_HEADING.match(line))
        elif inside:
            item = re.match(r"\s*[-*] +(.+?)\s*$", line)
            if item and _normal(item[1]).rstrip(".") not in ("none", "none yet"):
                found.append(item[1].strip("`\"'"))
    return found


def _tracked(contract, env: dict | None, out: _Result) -> None:
    check = "market_tracked"
    wanted = target_searches(contract)
    if not wanted:
        return out.unread(check, "the operating plan lists no target searches")
    if not _was_read(env, "tracked", "tracked"):
        return out.unread(check, _no_reading("market_ranks"))
    rows = {_normal(r["keyword"]): r for r in _rows(env, "tracked")}
    missing = [w for w in wanted if _normal(w) not in rows]
    unplaced = [w for w in wanted if _normal(w) in rows and rows[_normal(w)]["position"] is None]
    if missing and env.get("row_limit_hit"):
        out.notes.append(f"{len(missing)} target search(es) are not among the rows read; the "
                         "row limit was hit, so it is not known whether they are tracked")
    problems = []
    if missing and not env.get("row_limit_hit"):
        problems.append(f"not tracked: {', '.join(missing)}")
    if unplaced:
        problems.append(f"tracked with no position: {', '.join(unplaced)}")
    if problems:
        out.add(check, "warn", f"target searches of the operating plan, {'; '.join(problems)}",
                _evidence(env, "market_ranks"))
    elif missing:
        out.unread(check, "the row limit was hit")
    else:
        out.passed(check)


def _positions(env: dict | None, out: _Result) -> list[dict] | None:
    """Every tracked search with its position; none found is a content gap, not a fault."""
    check = "market_positions"
    if not _was_read(env, "tracked", "tracked"):
        out.unread(check, _no_reading("market_ranks"))
        return None
    rows = sorted(({k: r.get(k) for k in ("keyword", "position", "previous_position", "url",
                                          "volume", "country")} for r in _rows(env, "tracked")),
                  key=lambda r: (r["position"] is None, r["position"] or 0,
                                 -(r["volume"] or 0), r["keyword"]))
    out.passed(check)
    absent = [r["keyword"] for r in rows if r["position"] is None]
    if absent:
        more = f" and {len(absent) - 5} more" if len(absent) > 5 else ""
        out.add(check, "info", f"{len(absent)} of {len(rows)} tracked searches show no position "
                f"(estimate): {', '.join(absent[:5])}{more}; the list for the strategy is "
                f"{LISTS['tracked_searches']}", _evidence(env, "market_ranks"))
    return rows


def _name_undeclared(contract, out: _Result) -> None:
    """An undeclared capability is the reason a check was not read: say that instead."""
    for row in out.findings:
        needs = USES.get(row["id"], ())
        if row["state"] == "not_read" and needs and not set(needs) & set(declared(contract)):
            row["message"] = (f"{row['id']}: not read: {', '.join(needs)} "
                              "not declared in the contract")


def _console_links(contract, links: dict | None, run_date: str, out: _Result) -> dict:
    """The console's count and the service's, side by side; a note, never a finding."""
    console = latest(contract, "links", run_date)
    seen = ((console or {}).get("summary") or {}).get("linking_domains", {}).get("value")
    estimate = _total(links, "linking_domains")
    if seen is not None and estimate is not None \
            and max(seen, estimate) > SIDE_BY_SIDE * max(min(seen, estimate), 1):
        out.notes.append(f"linking domains: the console reports {seen}, the data service "
                         f"estimates {estimate}; they count differently, so read both and do not "
                         "add or replace one with the other")
    return {"console": seen, "service_estimate": estimate}


def _family_of_url(contract, url: str) -> str | None:
    """The family whose pattern fits a path; on a competitor's URL a guess by shape."""
    family = contract.family_for(urlsplit(url).path or "/") if url else None
    return family.id if family else None


def _keyword_gap(contract, env: dict | None) -> list[dict] | None:
    """Searches competitors rank for and the site does not: ready-made, else computed."""
    if _was_read(env, "gap", "gap_keywords"):
        rows = [{"keyword": r["keyword"], "volume": r.get("volume"),
                 "difficulty": r.get("difficulty"), "competitors": sorted(set(r["competitors"])),
                 "competitor_urls": []} for r in _rows(env, "gap")]
    else:
        own = {_normal(r["keyword"]) for r in _own(env, "ranked", contract)}
        theirs = _theirs(contract, env, "ranked")
        if not theirs or not (own or _total(env, "keywords") == 0):
            return None
        found: dict[str, dict] = {}
        for host, ranked in theirs.items():
            for row in ranked:
                key = _normal(row["keyword"])
                if key in own:
                    continue
                entry = found.setdefault(key, {"keyword": row["keyword"], "volume": None,
                                               "difficulty": None, "competitors": set(),
                                               "competitor_urls": set()})
                entry["competitors"].add(host)
                if row.get("url"):
                    entry["competitor_urls"].add(row["url"])
                for name in ("volume", "difficulty"):
                    if entry[name] is None:
                        entry[name] = row.get(name)
        rows = [{**e, "competitors": sorted(e["competitors"]),
                 "competitor_urls": sorted(e["competitor_urls"])} for e in found.values()]
    for row in rows:
        families = [_family_of_url(contract, u) for u in row["competitor_urls"]]
        row["family"] = next((f for f in families if f), None)
    return sorted(rows, key=lambda r: (-(r["volume"] or 0), r["difficulty"] or 0, r["keyword"]))


def _blocked_tool_agents(contract, run_date: str) -> str | None:
    """The newest agent access check that shows an SEO tool crawler refused."""
    for day in _runs(contract):
        if day > run_date:
            continue
        document = runstore.load_json(contract, day, "checks/geo-access.json")
        if document is None:
            continue
        rows = document.get("rows") or []
        blocked = sorted({r["agent"] for r in rows if r.get("class") == "seo_tool"
                          and (r.get("robots_allowed") is False
                               or r.get("answer") not in (None, "ok", "not_read"))})
        return f"checks/geo-access.json of {day} ({', '.join(blocked)})" if blocked else None
    return None


def check(resolved, run_date: str, *, base: str | None = None) -> dict:
    """Judge the stored market readings; writes checks/market.json and the lists."""
    contract = resolved.contract
    readings = {c: latest(contract, c, run_date) if c in declared(contract) else None
                for c in CAPABILITIES}
    links = readings["market_links"]
    out = _Result()
    _authority(links, out)
    _spam(links, out)
    broken = _broken_inbound(links, live.View(contract, base), out)
    gap = _link_gap(contract, links, out)
    _ai(readings["market_ai"], out)
    no_project = (usage(contract, run_date) or {}).get("project_exists") is False
    if no_project and readings["market_crawl"] is None:
        out.unread("market_crawler", NO_PROJECT)
    else:
        _crawler(readings["market_crawl"], out,
                 _blocked_tool_agents(contract, run_date) if "market_crawl" in declared(contract)
                 else None)
    if no_project and readings["market_ranks"] is None:
        out.unread("market_tracked", NO_PROJECT)
    else:
        _tracked(contract, readings["market_ranks"], out)
    tracked = _positions(readings["market_ranks"], out)
    if no_project:
        where = setup_file(contract)
        out.add("market_setup", "warn", "set up the market data service"
                + (f": follow {where}" if where else "")
                + "; every step in the service is the owner's approval", "market data usage",
                state="measured", owner=True, kind="harness")
    view = live.View(contract, base)
    pages = market_joined.page_checks(resolved, run_date, view, readings, broken, _own, out)
    table = _family_table(resolved, run_date, readings, base) if any(readings.values()) else \
        {"rows": [], "partial": False,
         "listing_problem": f"no market reading of the last {FRESH_DAYS} days"}
    market_joined.presence_check(table, out)
    market_joined.gained_links(contract, view, links, out)
    lost = market_joined.lost_links(resolved, links, out)
    gained = market_joined.new_links(links)
    _name_undeclared(contract, out)
    out.notes += [f"the service may hold this and it was not read: {s['read']}"
                  for s in console_steps(contract, run_date) if not s["not_read"]]
    counts = _console_links(contract, links, run_date, out)
    lists = {}
    newest = max((e for e in readings.values() if e), default={},
                 key=lambda e: str(e.get("data_through")))
    if table["rows"]:
        lists["family_presence"] = _save_list(contract, run_date, "family_presence",
                                              table["rows"], newest, table["partial"])
    crawl = readings["market_crawl"]
    opinion = market_joined.second_opinion(contract, run_date, crawl)
    for name, rows, env in (("keyword_gap", _keyword_gap(contract, readings["market_keywords"]),
                             readings["market_keywords"]),
                            ("link_gap", gap, links), ("broken_inbound", broken, links),
                            ("page_problems", pages, newest),
                            ("crawl_second_opinion", opinion, crawl),
                            ("lost_links", lost, links), ("new_links", gained, links),
                            ("tracked_searches", tracked, readings["market_ranks"])):
        if rows is None:
            continue
        lists[name] = _save_list(contract, run_date, name, rows, env, env.get("row_limit_hit"))
    used = {name: [{"capability": c,
                    "data_date": (readings[c] or {}).get("data_through"),
                    "age_days": market_joined.age_days(run_date,
                                                       (readings[c] or {}).get("data_through"))}
                   for c in capabilities] for name, capabilities in USES.items()}
    path = geo.save_checks(contract, run_date, CHECKS_NAME, out.findings,
                           {"checks_run": out.judged, "notes": out.notes,
                            "link_counts": counts, "readings_used": used})
    return {"run_date": run_date, "path": path, "checks_run": out.judged,
            "findings": out.findings, "notes": out.notes, "lists": lists,
            "link_counts": counts, "readings_used": used}


def _save_list(contract, run_date: str, name: str, rows: list, env: dict, partial) -> str:
    document = {"generated_at": geo.now_iso(), "basis": "estimate",
                "data_date": env.get("data_through"), "partial": partial, "rows": rows}
    return str(runstore.save_json(contract, run_date, LISTS[name], document))


def _family_table(resolved, run_date: str, readings: dict, base: str | None) -> dict:
    inspection = latest(resolved.contract, "url_inspection", run_date)
    return market_joined.family_table(resolved, run_date, readings, inspection, _own, base)


def families(resolved, run_date: str, *, base: str | None = None) -> dict:
    """The family presence table, saved as lists/family-presence.json."""
    contract = resolved.contract
    readings = {c: latest(contract, c, run_date) if c in declared(contract) else None
                for c in CAPABILITIES}
    table = _family_table(resolved, run_date, readings, base)
    dates = [e.get("data_through") for e in readings.values() if e and e.get("data_through")]
    path = _save_list(contract, run_date, "family_presence", table["rows"],
                      {"data_through": max(dates, default=None)}, table["partial"])
    return {"run_date": run_date, "path": path, **table}


def support(contract, run_date: str) -> dict:
    """Estimates that break ties in the opportunity ranking; empty without readings.

    ``gap_volume``: per family, the estimated search volume of the keyword gap.
    ``linking_domains``: per page, the linking domains the service shows.
    """
    out = {"gap_volume": {}, "linking_domains": {}}
    have = declared(contract)
    if "market_keywords" in have:
        env = latest(contract, "market_keywords", run_date)
        for row in _keyword_gap(contract, env) or []:
            if row["family"] and row["volume"] is not None:
                found = out["gap_volume"]
                found[row["family"]] = found.get(row["family"], 0) + row["volume"]
    if "market_links" in have:
        env = latest(contract, "market_links", run_date)
        for row in _rows(env, "linked_page"):
            if row.get("linking_domains") is not None:
                out["linking_domains"][live.canonical_form(row["url"])] = row["linking_domains"]
    return out


# -- report ------------------------------------------------------------------

def _shown(value) -> str:
    return "not read" if value is None else str(value)


def _links_lines(contract, env: dict | None) -> list[str]:
    if env is None:
        return ["  not read"]
    tag = _tag(env)

    def line(name: str, data: dict) -> str:
        return (f"  {name}: authority {_shown(data.get('authority'))}, linking domains "
                f"{_shown(data.get('linking_domains'))}, backlinks "
                f"{_shown(data.get('backlinks'))} [{tag}]")

    others = {r["host"].lower(): r for r in _rows(env, "competitor")}
    lines = [line("this site", env.get("totals", {}))]
    lines += [line(h, others.get(h.lower(), {}))
              for h in contract.market.get("competitors", [])]
    lines.append(f"  new {_shown(_total(env, 'new_linking_domains'))}, lost "
                 f"{_shown(_total(env, 'lost_linking_domains'))} linking domains [{tag}]")
    if _total(env, "real_linking_domains") is not None:
        lines.append(f"  not flagged as spam: {_total(env, 'real_linking_domains')} linking "
                     f"domains [{tag}]")
    gained = market_joined.new_links(env) or []
    lines += [f"  new: {r['domain']}, authority {_shown(r['authority'])}"
              + (f", links to {r['url']}" if r["url"] else "") + f" [{tag}]"
              for r in gained[:NEW_LINKS_SHOWN]]
    if len(gained) > NEW_LINKS_SHOWN:
        lines.append(f"  and {len(gained) - NEW_LINKS_SHOWN} more new linking domains")
    return lines


def _placed(env: dict | None) -> list[str]:
    rows = _rows(env, "tracked")
    if not rows:
        return []
    placed = sum(r.get("position") is not None for r in rows)
    return [f"Tracked searches with a position: {placed} of {len(rows)} [{_tag(env)}]"]


def _moves(env: dict) -> list[str]:
    lines = []
    for row in _rows(env, "tracked"):
        now, before = row.get("position"), row.get("previous_position")
        if now == before:
            continue
        cited = " cited in the AI answer" if row.get("cited") else ""
        lines.append(f"  {row['keyword']}: position {_shown(before)} to {_shown(now)}{cited} "
                     f"[{_tag(env)}]")
    return lines or [f"  none moved [{_tag(env)}]"]


def _ai_lines(env: dict | None) -> list[str]:
    if env is None:
        return ["  not read"]
    own = _by_assistant(_rows(env, "assistant"))
    others: dict[str, list[dict]] = {}
    for row in _rows(env, "competitor"):
        others.setdefault(row["host"], []).append(row)
    counts = {host: _by_assistant(rows) for host, rows in sorted(others.items())}
    names = sorted(set(own) | {a for c in counts.values() for a in c})
    lines = []
    for name in names:
        rivals = ", ".join(f"{h} {_shown(c.get(name))}" for h, c in counts.items())
        lines.append(f"  {name}: this site {_shown(own.get(name))}"
                     f"{'; ' + rivals if rivals else '; competitors not read'} [{_tag(env)}]")
    if lines and _total(env, "includes_retrieved"):
        lines.append(f"  note: {RETRIEVED}")
    return lines or [f"  no assistant row [{_tag(env)}]"]


def _page_types(contract, env: dict | None) -> list[str]:
    """Which page types earn competitors visits, by the contract's family patterns."""
    pages = _theirs(contract, env, "top_page")
    if not pages:
        return ["  not read"]
    found: dict[str, list] = {}
    for rows in pages.values():
        for row in rows:
            name = _family_of_url(contract, row["url"]) or "unmatched"
            entry = found.setdefault(name, [0, 0, False])
            entry[0] += 1
            entry[1] += row.get("visits_estimate") or 0
            entry[2] = entry[2] or row.get("visits_estimate") is not None
    return [f"  {name}: {n} top page(s), visits {visits if known else 'not read'} [{_tag(env)}]"
            for name, (n, visits, known) in sorted(found.items(), key=lambda x: -x[1][1])]


def _previous(contract, capability: str, env: dict) -> dict | None:
    before = (date.fromisoformat(env["run_date"]) - timedelta(days=1)).isoformat()
    return latest(contract, capability, before, max_age=None)


def _changes(contract, run_date: str) -> list[str]:
    """AI citations and linking domains against the reading before."""
    lines = []
    ai_env = latest(contract, "market_ai", run_date) if "market_ai" in declared(contract) else None
    ai_label = "AI answers cited or retrieved" if _total(ai_env, "includes_retrieved") \
        else "AI citations"
    for capability, total, label in (("market_ai", "citations", ai_label),
                                     ("market_links", "linking_domains", "linking domains")):
        env = latest(contract, capability, run_date) if capability in declared(contract) else None
        old = _previous(contract, capability, env) if env else None
        if old and _total(env, total) is not None and _total(old, total) is not None:
            lines.append(f"Change in {label}: {_total(old, total)} to {_total(env, total)} "
                         f"[{_tag(env)}; before, data {old.get('data_through')}]")
    return lines


# -- what other commands show --------------------------------------------------

def _list_of(contract, run_date: str, name: str) -> dict | None:
    for day in _runs(contract):
        if day <= run_date:
            found = runstore.load_json(contract, day, LISTS[name])
            if found is not None:
                return found
    return None


def audit_lines(contract, run_date: str, family: str | None = None) -> list[str]:
    """For the audit: confirmed dead inbound targets and the keyword gap, by family."""
    if not declared(contract):
        return []
    dead = _list_of(contract, run_date, "broken_inbound")
    gap = _list_of(contract, run_date, "keyword_gap")
    lines = []
    wanted = [family] if family else [f.id for f in contract.families]
    presence = _list_of(contract, run_date, "family_presence")
    pages = _list_of(contract, run_date, "page_problems")
    for name in wanted:
        for row in (presence or {}).get("rows", []):
            if row["family"] == name:
                lines.append(f"market {name}: {market_joined.row_text(row)} (estimates except "
                             "listed and indexed)")
        for row in (pages or {}).get("rows", []):
            if row["family"] != name:
                continue
            what = "; ".join(row["problems"]) or f"marked {row.get('policy')} by the index policy"
            lines.append(f"market {name}: {row['url']} {what}")
        if dead is not None:
            urls = [r["url"] for r in dead["rows"]
                    if r["confirmed"] and _family_of_url(contract, r["url"]) == name]
            lines += [f"market {name}: inbound links to a dead page: {u}" for u in urls]
        if gap is not None and gap["rows"]:
            mine = sum(r.get("family") == name for r in gap["rows"])
            partial = ", partial" if gap.get("partial") else ""
            lines.append(f"market {name}: {mine} of {len(gap['rows'])} keyword gap searches "
                         f"match this page type (estimate, data {gap.get('data_date')}{partial})")
    return lines


def geo_lines(contract, run_date: str) -> list[str]:
    """For the geo report: the service's citation counts beside the panel, never merged."""
    have = declared(contract)
    lines = []
    if "market_ai" in have:
        env = latest(contract, "market_ai", run_date)
        lines.append("Third-party index (market data service; not the prompt panel, never "
                     "merged with it):")
        lines += _ai_lines(env)
        found = _list_of(contract, run_date, "page_problems") or {}
        lines += [f"  cited page that cannot be used: {r['url']}: {'; '.join(r['problems'])}"
                  for r in found.get("rows", []) if r.get("cited") and r["problems"]]
    if "market_crawl" in have:
        env = latest(contract, "market_crawl", run_date)
        lines += [f"  crawl issue about AI crawler access: {r['type']}, {r['count']} "
                  f"[{_tag(env)}]" for r in _rows(env, "issue") if _AI_ISSUE.search(r["type"])
                  and not (capped(env) and needs_whole_site(r["type"]))]
    return lines


def due_reason(contract, today: str) -> str | None:
    """Why a market refresh is due: weekly, when a capability is declared."""
    have = [c for c in declared(contract) if c in WEEKLY] \
        or [c for c in declared(contract) if c not in ON_DEMAND]
    if not have:
        return None
    read = [e["run_date"] for c in have if (e := latest(contract, c, today, max_age=None))]
    if not read:
        return "no market data reading yet"
    age = (date.fromisoformat(today) - date.fromisoformat(max(read))).days
    return f"the last market data reading is {age} days old" if age >= REFRESH_DAYS else None


def board_cells(contract, run_date: str) -> dict:
    """Authority and AI answers for the portfolio board; blank when not declared."""
    out = {}
    for name, capability, total in (("authority", "market_links", "authority"),
                                    ("ai_answers", "market_ai", "citations")):
        if capability not in declared(contract):
            out[name] = ""
            continue
        env = latest(contract, capability, run_date, max_age=None)
        value = _total(env, total)
        word = " cited or retrieved" if _total(env, "includes_retrieved") else ""
        out[name] = "not read" if value is None \
            else f"{value}{word} (estimate, {env.get('data_through')})"
    return out


def board_cell(contract, run_date: str) -> str:
    """Linking domains for the portfolio board; blank when not declared."""
    if "market_links" not in declared(contract):
        return ""
    env = latest(contract, "market_links", run_date, max_age=None)
    value = _total(env, "linking_domains")
    if value is None:
        return "not read"
    return f"{value} (estimate, {env.get('data_through')})"


def report(contract, run_date: str) -> tuple[dict, list[str]]:
    """(data, lines): one screen for a person."""
    readings = {c: latest(contract, c, run_date) for c in declared(contract)}
    links = readings.get("market_links")
    keywords = readings.get("market_keywords")
    ranks = readings.get("market_ranks")
    crawl = readings.get("market_crawl")
    gap = _keyword_gap(contract, keywords)
    lines = [f"Market report, run {run_date} (third-party estimates, not the site's traffic)",
             "Authority and links:", *_links_lines(contract, links),
             f"Keyword gap (top {TOP_KEYWORDS}):"]
    if gap is None:
        lines.append("  not read")
    else:
        lines += [f"  {r['keyword']}: volume {_shown(r['volume'])}, difficulty "
                  f"{_shown(r['difficulty'])} [{_tag(keywords)}]" for r in gap[:TOP_KEYWORDS]]
        lines += [] if gap else [f"  none [{_tag(keywords)}]"]
    lines += ["AI answers by assistant, cited or retrieved:" if _total(
                  readings.get("market_ai"), "includes_retrieved") else "AI citations by assistant:", *_ai_lines(readings.get("market_ai")),
              *_placed(ranks), "Tracked searches that moved:", *(_moves(ranks) if ranks else ["  not read"]),
              "Crawl:"]
    if crawl is None:
        lines.append("  not read")
    else:
        reached = _total(crawl, "reached")
        word = "not read" if reached is None else "reached" if reached else "not reached"
        lines.append(f"  site {word}, HTTP {_shown(_total(crawl, 'http_status'))}, pages "
                     f"{_shown(_total(crawl, 'pages_crawled'))} [{_tag(crawl)}]")
        if capped(crawl):
            lines.append(f"  the crawl stopped at its page cap ({_shown(_total(crawl, 'page_cap'))}): "
                         f"orphan, internal link and depth counts are {UNRELIABLE}")
        lines += [f"  {r['type']}: {UNRELIABLE if capped(crawl) and needs_whole_site(r['type']) else r['count']} "
                  f"[{_tag(crawl)}]" for r in _rows(crawl, "issue")]
    lines += ["Competitor page types (by URL shape):",
              *_page_types(contract, keywords), *_changes(contract, run_date),
              units_line(contract, run_date)[0].upper() + units_line(contract, run_date)[1:]]
    checks = ai_checks(contract, run_date)
    if checks["used"] is not None:
        lines.append(f"AI-visibility checks used: {checks['used']}"
                     + (f", {checks['left']} left" if checks["left"] is not None else ""))
    data = {"run_date": run_date, "basis": "estimate",
            "readings": {c: None if e is None else
                         {"data_date": e.get("data_through"), "partial": e.get("row_limit_hit"),
                          "totals": e.get("totals"), "rows": e.get("rows")}
                         for c, e in readings.items()},
            "keyword_gap": None if gap is None else gap[:TOP_KEYWORDS],
            **units(contract, run_date), "ai_checks": checks}
    return data, lines
