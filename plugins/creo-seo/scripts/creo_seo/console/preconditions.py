"""Preconditions of each console action, checked in code and checked now.

Rules enforced here: nothing runs while the schedule is paused; a sitemap is
removed only when it answers 404 or 410 and is absent from the sitemap index;
indexing is requested only for hand-written pages that are live, indexable and
self-canonical; Validate Fix only for technical reason groups with five fixed
examples; IndexNow only for changed URLs on contract hosts. A page or file
that cannot be read never passes.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .. import approvals, crawl, envelope, live, sitemaps, weekly
from ..fetch import FetchError, FetchRefused

GROUPS_FILE = Path(__file__).resolve().parents[3] / "reference" / "validate-fix-groups.toml"
TEMPLATED_KINDS = ("record", "listing")
EXAMPLES_NEEDED = 5
CHANGED_WINDOW_DAYS = 7
_SITEMAP_BYTES = 50 * 1024 * 1024


@dataclass
class Context:
    """One intended action and the arguments its checks need."""

    resolved: object
    action: str
    target: str
    today: str
    group: str | None = None
    verified: list[str] = field(default_factory=list)
    since: str | None = None
    changed_file: Path | None = None

    @property
    def contract(self):
        return self.resolved.contract


def finding(check: str, ok: bool, message: str, evidence: str, *, catalog_id: str | None = None,
            state: str = "measured") -> dict:
    """One check result; ``level`` is "info" when it passed and "fail" when not."""
    return {"id": f"precondition.{check}", "catalog_id": catalog_id,
            "level": "info" if ok else "fail", "family": None, "state": state,
            "evidence": evidence, "message": message}


def passed(findings: list[dict]) -> bool:
    return all(f["level"] != "fail" for f in findings)


def absolute(contract, target: str) -> str:
    """The one spelling of a URL target; a path is taken from site.url."""
    text = target.strip()
    if text.startswith("/"):
        text = urljoin(contract.url, text)
    return approvals.normalize_target(text)


def _view(contract) -> live.View:
    return live.View(contract)


def _on_host(view: live.View, url: str) -> dict:
    ok = urlsplit(url).scheme in ("http", "https") and view.is_site(url)
    return finding("host", ok, "on a contract host" if ok else "not a URL on a contract host",
                   url)


def _not_paused(ctx: Context) -> dict:
    from .. import fixes  # fixes imports modules that import this one

    # A pause stops the routines, not a fix run the owner started and approved this action in.
    paused = weekly.is_paused(ctx.contract) and not fixes.console_approved(
        ctx.contract, ctx.action, ctx.target, ctx.today)
    return finding("not_paused", not paused,
                   "schedule.paused is true: no action runs" if paused else "the run is not paused",
                   str(ctx.contract.path))


def status_of(view: live.View, url: str) -> tuple[int | None, str]:
    """(status, "") of one request without following redirects, or (None, why)."""
    try:
        response = live.fetch(view.to_fetch(url), view.policy, follow=False)
    except FetchRefused as exc:
        return None, exc.code
    except FetchError as exc:
        return None, str(exc)
    return response.status, ""


def _live_page(view: live.View, url: str, check: str, *, need_canonical: bool) -> dict:
    facts = live.page_facts(url, view.policy, view=view)
    ok, reasons = live.indexable(facts)
    if ok and need_canonical and not facts.get("canonical"):
        ok, reasons = False, ["no canonical link: the page does not name itself"]
    state = "not_read" if facts.get("state") == "not_read" else "measured"
    message = "answers 200, indexable" if ok else "; ".join(reasons)
    return finding(check, ok, message, url, state=state)


# -- sitemaps ---------------------------------------------------------------

def _sitemap_index(view: live.View) -> tuple[set[str], str | None]:
    """Every sitemap the site declares (roots and index entries), or why unknown."""
    rules, state = crawl.read_robots(view)
    if state == "unreadable":
        return set(), "robots.txt could not be read"
    roots = [view.to_public(s) for s in rules.sitemaps] or [view.public_origin + "/sitemap.xml"]
    listed: set[str] = set()
    for root in roots:
        try:
            response, _ = live.get(root, view, max_bytes=_SITEMAP_BYTES)
            if response.status != 200:
                return set(), f"{root} answers {response.status}"
            kind, entries = sitemaps.parse_document(response.body)
        except (FetchRefused, FetchError) as exc:
            return set(), f"{root} could not be read: {exc}"
        except Exception as exc:  # any unreadable sitemap leaves the index unknown
            return set(), f"{root} is not a readable sitemap: {type(exc).__name__}"
        listed.add(live.canonical_form(root))
        if kind == "index":
            listed.update(live.canonical_form(loc) for loc, _ in entries)
    return listed, None


def _sitemap_delete(ctx: Context) -> list[dict]:
    view = _view(ctx.contract)
    out = [_on_host(view, ctx.target)]
    if not passed(out):
        return out
    status, why = status_of(view, ctx.target)
    if status in (404, 410):
        out.append(finding("sitemap_gone", True, f"answers {status}", ctx.target,
                           catalog_id="IDX-05"))
    elif status == 200:
        out.append(finding("sitemap_gone", False, "floor: a live sitemap is never deleted "
                           "(it answers 200)", ctx.target, catalog_id="PRC-01"))
    else:
        out.append(finding("sitemap_gone", False,
                           f"needs 404 or 410, got {status if status else why}", ctx.target,
                           catalog_id="IDX-05", state="measured" if status else "not_read"))
    listed, problem = _sitemap_index(view)
    if problem:
        out.append(finding("not_in_index", False, f"the sitemap index is unknown: {problem}",
                           view.public_origin, catalog_id="IDX-05", state="not_read"))
    else:
        inside = live.canonical_form(ctx.target) in listed
        out.append(finding("not_in_index", not inside,
                           "still listed in the sitemap index" if inside
                           else "absent from the sitemap index", ctx.target, catalog_id="IDX-05"))
    return out


def _sitemap_submit(ctx: Context) -> list[dict]:
    view = _view(ctx.contract)
    out = [_on_host(view, ctx.target)]
    if not passed(out):
        return out
    status, why = status_of(view, ctx.target)
    out.append(finding("sitemap_live", status == 200,
                       f"answers {status}" if status else f"not read: {why}", ctx.target,
                       catalog_id="IDX-05", state="measured" if status else "not_read"))
    listed, problem = _sitemap_index(view)
    inside = not problem and live.canonical_form(ctx.target) in listed
    message = ("listed in the sitemap index (or is it)" if inside
               else f"the sitemap index is unknown: {problem}" if problem
               else "not listed in the site's sitemap index")
    out.append(finding("in_index", inside, message, ctx.target, catalog_id="IDX-05",
                       state="not_read" if problem else "measured"))
    return out


# -- pages ------------------------------------------------------------------

def _request_indexing(ctx: Context) -> list[dict]:
    view = _view(ctx.contract)
    out = [_on_host(view, ctx.target)]
    if not passed(out):
        return out
    family = ctx.contract.family_for(ctx.target)
    templated = family is not None and family.kind in TEMPLATED_KINDS
    message = (f"family {family.id} is of kind {family.kind}: indexing is requested for "
               "hand-written pages only" if templated else
               f"family {family.id} ({family.kind})" if family else "matches no page family")
    out.append(finding("hand_written", not templated, message, ctx.target))
    if not templated:  # a templated page is refused without even being fetched
        out.append(_live_page(view, ctx.target, "live_page", need_canonical=True))
    return out


def _bing_submit(ctx: Context) -> list[dict]:
    view = _view(ctx.contract)
    out = [_on_host(view, ctx.target)]
    if passed(out):
        out.append(_live_page(view, ctx.target, "live_page", need_canonical=False))
    return out


# -- validate fix -----------------------------------------------------------

def reason_groups() -> dict:
    """{"allowed": {id: label}, "never": {id: label}} of reference/validate-fix-groups.toml."""
    with GROUPS_FILE.open("rb") as handle:
        data = tomllib.load(handle)
    return {key: {g["id"]: g["label"] for g in data.get(key, [])} for key in ("allowed", "never")}


def _validate_fix(ctx: Context) -> list[dict]:
    groups = reason_groups()
    group = ctx.group or ""
    allowed = group in groups["allowed"]
    if allowed:
        message = f"{groups['allowed'][group]}: technical cause"
    elif group in groups["never"]:
        message = f"{groups['never'][group]}: quality or deliberate exclusion, never validated"
    else:
        message = (f"--group must be one of: {', '.join(groups['allowed'])}" if not group
                   else f"{group!r} is not an allowed group: {', '.join(groups['allowed'])}")
    out = [finding("reason_group", allowed, message, str(GROUPS_FILE))]
    if not allowed:
        return out
    view = _view(ctx.contract)
    urls = list(dict.fromkeys(absolute(ctx.contract, u) for u in ctx.verified))
    enough = len(urls) >= EXAMPLES_NEEDED
    out.append(finding("five_examples", enough,
                       f"{len(urls)} distinct --verified URLs, {EXAMPLES_NEEDED} needed",
                       "--verified"))
    for url in urls:
        host = _on_host(view, url)
        out.append(host if host["level"] == "fail"
                   else _live_page(view, url, "example_fixed", need_canonical=False))
    return out


# -- IndexNow ---------------------------------------------------------------

class SourceUnavailable(Exception):
    """Neither a changed-URL list nor a usable changed_urls adapter (exit 3)."""


def read_url_file(path: Path) -> list[str]:
    """One URL per line; blank lines and # comments are skipped."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def _port_urls(ctx: Context, since: str) -> set[str]:
    command = ctx.contract.adapter("changed_urls")
    if not command:
        raise SourceUnavailable("adapters.changed_urls is not declared; pass --changed-file")
    try:
        answer = envelope.run_adapter(command, "changed_urls",
                                      ["--from", since, "--to", ctx.today], cwd=ctx.contract.root)
    except envelope.AdapterError as exc:
        raise SourceUnavailable(str(exc)) from None
    if answer["status"] == "unavailable":
        raise SourceUnavailable(f"changed_urls is unavailable: {answer.get('reason')}")
    return {absolute(ctx.contract, row["url"]) for row in answer["rows"]}


def indexnow_checks(ctx: Context, urls: list[str]) -> list[dict]:
    """Host and "changed" checks for a batch; the adapter is run at most once."""
    view = _view(ctx.contract)
    out = [_not_paused(ctx)]
    hosted = []
    for url in urls:
        check = _on_host(view, url)
        out.append(check)
        if check["level"] != "fail":
            hosted.append(url)
    listed: set[str] = set()
    if ctx.changed_file:
        listed = {absolute(ctx.contract, u) for u in read_url_file(ctx.changed_file)}
    since = ctx.since or (date.fromisoformat(ctx.today)
                          - timedelta(days=CHANGED_WINDOW_DAYS)).isoformat()
    origin = str(ctx.changed_file) if ctx.changed_file else "changed_urls port"
    if any(u not in listed for u in hosted) and (ctx.contract.adapter("changed_urls")
                                                 or not ctx.changed_file):
        listed |= _port_urls(ctx, since)
        origin = f"changed_urls port since {since}" + (
            f" and {ctx.changed_file}" if ctx.changed_file else "")
    for url in hosted:
        ok = url in listed
        out.append(finding("changed", ok, "in the changed URLs" if ok
                           else "not among the changed URLs", f"{url} against {origin}"))
    return out


_CHECKS = {
    "console.sitemap.delete_stale": _sitemap_delete,
    "console.sitemap.submit": _sitemap_submit,
    "console.request_indexing": _request_indexing,
    "console.validate_fix": _validate_fix,
    "console.bing.submit_url": _bing_submit,
}


def check(ctx: Context) -> list[dict]:
    """Every precondition of one action. ``ctx.target`` is already normalized."""
    if ctx.action == "indexnow.ping":
        return indexnow_checks(ctx, [ctx.target])
    extra = _CHECKS.get(ctx.action)
    return [_not_paused(ctx)] + (extra(ctx) if extra else [])
