"""Command group ``geo``: robots, access, botlogs, integrity, facts-fit, listings,
surface, report.

Exit codes: 0 ok, 1 a finding of level "fail", 2 usage or input error,
3 unavailable. Findings are saved to the run folder unless --no-save is given.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .. import credentials
from ..resolver import resolve


def _date(text: str) -> str:
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from None


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("expected a number of 1 or more")
    return value


def dates(args) -> tuple[str, str]:
    """(run date, today)."""
    today = args.today or datetime.now(timezone.utc).date().isoformat()
    return args.run_date or today, today


def resolved_of(args):
    return resolve(args.contract, Path(args.cwd) if args.cwd else None)


def view_of(contract, base: str | None):
    from ..fetch import FetchRefused
    from ..live import View
    from ..geo import GeoError

    try:
        return View(contract, base)
    except FetchRefused as exc:
        raise GeoError(f"policy.no_fetch_file: {exc}") from None


def guarded(func):
    """Turn the errors of the GEO modules into a message and an exit code."""
    def run(args) -> int:
        from ..approvals import ApprovalsError
        from ..geo import GeoError
        from ..ledgers import LedgerError
        from ..runstore import RunStoreError
        try:
            return func(args)
        except (GeoError, ApprovalsError, LedgerError, RunStoreError) as exc:
            code = getattr(exc, "code", 2)
            if args.json:
                print(json.dumps({"ok": False, "code": code,
                                  "message": credentials.redact(str(exc))}))
            print(credentials.redact(str(exc)), file=sys.stderr)
            return code
    return run


def add_command(commands, name: str, func, text: str):
    command = commands.add_parser(name, help=text, allow_abbrev=False)
    command.set_defaults(func=guarded(func))
    command.add_argument("--today", type=_date, help="default: the UTC date")
    command.add_argument("--run-date", type=_date, help="run folder; default: --today")
    return command


def emit(args, contract, command: str, data: dict, findings: list[dict], lines: list[str],
         save: str | None = None, code: int | None = None) -> int:
    """Print, save the findings, and return 1 when any finding has level "fail"."""
    from ..geo import save_checks

    off = contract.disabled_checks if contract else {}
    disabled = [{**f, "disabled_reason": off[f["catalog_id"]]} for f in findings
                if f.get("catalog_id") in off]
    findings = [f for f in findings if f.get("catalog_id") not in off]
    saved = None
    if save and not getattr(args, "no_save", False):
        saved = save_checks(contract, dates(args)[0], save, findings, data)
    failed = any(f["level"] == "fail" for f in findings)
    code = code if code is not None else (1 if failed else 0)
    if args.json:
        document = {"command": command, "ok": code == 0, **data, "findings": findings,
                    "disabled": disabled, "saved": saved}
        print(credentials.redact(json.dumps(document, indent=2)))
    else:
        for line in lines:
            print(credentials.redact(line))
        for f in findings:
            catalog = f" {f['catalog_id']}" if f.get("catalog_id") else ""
            print(credentials.redact(f"[{f['level']}] {f['id']}{catalog} ({f['state']}) "
                                     f"{f['evidence']}: {f['message']}"))
    return code


def register(subparsers) -> None:
    group = subparsers.add_parser("geo", help="AI search: access, integrity, listings, scorecards")
    commands = group.add_subparsers(dest="geo_command", required=True)

    def add(name, func, text, *, save=True, base=False, sampled=False):
        command = add_command(commands, name, func, text)
        if save:
            command.add_argument("--no-save", action="store_true", help="write no run file")
        if base:
            command.add_argument("--base", metavar="URL", help="fetch contract hosts from here")
        if sampled:
            command.add_argument("--per-family", type=_positive, default=2, metavar="N")
            command.add_argument("--url", action="append", default=[], help="check these instead")
        return command

    command = add("robots", run_robots, "generate robots.txt", save=False, base=True)
    command.add_argument("--training", choices=("allow", "block"),
                         help="default: [policy.ai_crawlers].training; exit 4 without either")
    command.add_argument("--from", dest="source", metavar="FILE",
                         help="robots.txt with the general rules (default: the served one)")
    command.add_argument("--disallow", action="append", default=[], metavar="PATH",
                         help="a further private path")
    command.add_argument("--out", metavar="FILE", help="write here; nothing else is written")
    command = add("access", run_access, "what each AI agent gets", base=True, sampled=True)
    command.add_argument("--agent", action="append", default=[], metavar="TOKEN")
    command = add("botlogs", run_botlogs, "summarise bot hits from access logs", save=False)
    command.add_argument("--file", action="append", required=True)
    command.add_argument("--ip-ranges", action="append", default=[], metavar="[TOKEN=]FILE")
    command.add_argument("--save", action="store_true", help="store as the crawler_logs reading")
    command = add("integrity", run_integrity, "hidden text, AI instructions, unshown reviews",
                  base=True, sampled=True)
    command.add_argument("--file", action="append", default=[], help="content file")
    command = add("facts-fit", run_facts_fit, "claims against the facts file")
    command.add_argument("files", nargs="+", metavar="FILE")
    command = add("listings", run_listings, "listing tracker and cited third-party sites")
    command.add_argument("--file", help="default: listings.toml next to the prompt panel")
    command.add_argument("--draft", action="store_true",
                         help="draft proposed listings into drafts_dir; the owner sends them")
    command = add("surface", run_surface, "tool list, llms.txt, pages and usage", base=True)
    command.add_argument("--tools", metavar="FILE|URL", help="the published tool list")
    command.add_argument("--llms", metavar="FILE|URL", help="default: the site's /llms.txt")
    command.add_argument("--page", action="append", default=[], metavar="FILE|URL",
                         help="public page naming the tools (default: the home page)")
    command.add_argument("--listings", metavar="FILE")
    add("report", run_report, "the search and GEO scorecards", save=False)


def run_robots(args) -> int:
    from .. import live
    from ..fetch import FetchError, FetchRefused
    from ..geo import GeoError, read_source, robots_gen

    from ..checks.robots_policy import choices

    contract = resolved_of(args).contract
    chosen = choices(contract)
    training = args.training or chosen.get("training")
    search = chosen.get("search", "allow")
    if not training:
        message = "the owner has not chosen how to treat training crawlers"
        if args.json:
            print(json.dumps({"ok": False, "code": 4, "message": message}))
        else:
            print(message, file=sys.stderr)
        return 4
    if args.source:
        origin, text = args.source, read_source(args.source)
    else:
        view = view_of(contract, args.base)
        origin = view.public_origin + "/robots.txt"
        try:
            response, _ = live.get(origin, view)
        except (FetchRefused, FetchError) as exc:
            response, problem = None, str(exc)
        else:
            problem = f"HTTP {response.status}"
        if response is not None and response.status in (200, 404):
            text = response.text() if response.status == 200 else ""
        elif args.disallow:
            text, origin = "", "--disallow only"
        else:
            raise GeoError(f"the general rules cannot be read from {origin} ({problem}); "
                           "give --from FILE or --disallow PATH", 3)
    generated, notes = robots_gen.generate(text, training, args.disallow, search=search)
    if args.out:
        Path(args.out).write_text(generated, encoding="utf-8")
    if args.json:
        print(json.dumps({"command": "geo robots", "ok": True, "training": training,
                          "search": search, "rules_from": origin, "robots_txt": generated, "notes": notes,
                          "written": args.out, "findings": []}, indent=2))
    else:
        print(generated, end="")
        for note in notes:
            print(f"note: {note}", file=sys.stderr)
    return 0


def _pairs(contract, view, args) -> list[tuple[str, str | None]]:
    from ..geo import access

    if args.url:
        found = [(u, contract.family_for(u)) for u in args.url]
        return [(u, f.id if f else None) for u, f in found]
    return access.sitemap_sample(contract, view, args.per_family)


def run_access(args) -> int:
    from ..geo import GeoError, access, matrix

    resolved = resolved_of(args)
    contract = resolved.contract
    crawlers = matrix()
    if args.agent:
        wanted = {a.lower() for a in args.agent}
        crawlers = [c for c in crawlers if c["token"].lower() in wanted]
        if len(crawlers) != len(wanted):
            raise GeoError("--agent takes tokens of reference/crawler-matrix.json")
    view = view_of(contract, args.base)
    from ..checks.robots_policy import choices

    result = access.run(view, _pairs(contract, view, args), crawlers,
                        choices(contract).get("training"))
    findings = result.pop("findings")
    if contract.stage == "prelaunch":
        findings = _expected_closed(resolved, args, findings)
    data = {**result, "llms_txt": access.llms_txt(view),
            "console_setting": access.CONSOLE_SETTING, "caveats": [access.CAVEAT]}
    lines = [f"{p['url']}: {p['answer']}, main text {p['main_text']}, snippet controls: "
             f"{', '.join(p['snippet_controls']) or 'none'}" for p in data["pages"]]
    lines += [f"{name}: {block['agents']} agents, answers {block['answers']}, robots blocked "
              f"{block['robots_blocked']}" for name, block in data["classes"].items()]
    lines.append(f"note: {access.CAVEAT}")
    return emit(args, contract, "geo access", data, findings, lines, save="geo-access")


def _expected_closed(resolved, args, findings: list[dict]) -> list[dict]:
    """On a host that is closed before launch, "blocked" and "noindex" are no
    failures; a host that is not closed still fails."""
    from ..audit import AuditError, make_context
    from ..checks.stage import expected_closed
    from ..geo import GeoError

    try:
        context = make_context(resolved, base=args.base, today=date.fromisoformat(dates(args)[1]))
    except AuditError as exc:
        raise GeoError(str(exc)) from None
    closed, lines = expected_closed(context)

    def expected(row: dict) -> bool:
        first = row["evidence"].split(" ")[0]
        if (urlsplit(first).hostname or "") not in closed:
            return False
        if row["id"] in ("access.blocked", "access.challenge", "access.robots_blocks_search"):
            return True
        if row["id"] == "access.baseline":
            return row["message"].endswith(("blocked", "challenge"))
        return row["id"] == "access.snippet_control" and row["message"].endswith(": noindex")

    return lines + [f for f in findings if not expected(f)]


def run_botlogs(args) -> int:
    from .. import envelope, runstore
    from ..geo import GeoError, botlogs, finding

    contract = resolved_of(args).contract
    ranges = botlogs.load_ranges(args.ip_ranges)

    def lines():
        for name in args.file:
            try:
                with open(name, encoding="utf-8", errors="replace") as handle:
                    yield from handle
            except OSError as exc:
                raise GeoError(f"cannot read {name}: {exc.strerror}") from None

    result = botlogs.summarize(lines(), ranges)
    caveats = ["user_agent_only means the name is claimed; ip_verified means the address is in a "
               "supplied range"]
    if any(t is None for t, _ in ranges):
        caveats.append("a range given without a bot token was applied to every bot")
    env = envelope.make("crawler_logs", result["rows"], source="access log files", access="csv",
                        caveats=caveats, status="partial" if result["unparsed"] else "ok")
    stored = None
    if args.save:
        stored = str(runstore.save_reading(contract, dates(args)[0], "crawler_logs", env,
                                           replace=True))
    findings = []
    for row in result["rows"]:
        if row["purpose"] == "search" and row["status_class"] in ("4xx", "5xx"):
            findings.append(finding(
                "botlogs.search_errors", "warn", f"{row['bot']} ({row['verification']}) got "
                f"{row['hits']} {row['status_class']} answer(s)", ", ".join(args.file),
                catalog_id="GEO-05"))
    data = {**result, "caveats": caveats, "reading": stored}
    text = [f"{r['bot']} {r['purpose']} {r['verification']} {r['status_class']}: {r['hits']}"
            for r in result["rows"]]
    text.append(f"{result['lines']} lines, {result['unparsed']} unparsed, "
                f"{result['not_bots']} not from bots")
    return emit(args, contract, "geo botlogs", data, findings, text)


def run_integrity(args) -> int:
    from .. import live
    from ..fetch import FetchError, FetchRefused
    from ..geo import finding, integrity, read_source

    contract = resolved_of(args).contract
    findings, checked = [], []
    for name in args.file:
        findings += integrity.lint(read_source(name), name, hosts=contract.hosts)
        checked.append(name)
    if args.url or not args.file:
        view = view_of(contract, args.base)
        for url, family in _pairs(contract, view, args):
            try:
                response, _ = live.get(url, view)
                problem = None if response.status == 200 else f"HTTP {response.status}"
            except (FetchRefused, FetchError) as exc:
                problem = str(exc)
            if problem:
                findings.append(finding("integrity.not_read", "warn", f"not read: {problem}", url,
                                        state="not_read", family=family))
                continue
            findings += integrity.lint(response.text(), url, family,
                                       hosts=contract.hosts)
            checked.append(url)
    data = {"checked": checked, "limits": "text hidden by style sheets or scripts is not seen"}
    return emit(args, contract, "geo integrity", data, findings,
                [f"checked {len(checked)} page(s) and file(s)"], save="geo-integrity",
                code=None if checked else 3)


def _facts(contract) -> dict:
    from ..geo import GeoError, facts_fit, read_source

    path = contract.role_path("facts")
    if path is None or not path.is_file():
        raise GeoError("there is no facts file (paths.facts)", 3)
    return {**facts_fit.parse_facts(read_source(str(path))), "file": str(path)}


def run_facts_fit(args) -> int:
    from ..geo import facts_fit, read_source

    contract = resolved_of(args).contract
    facts = _facts(contract)
    findings, files = [], []
    for name in args.files:
        result = facts_fit.check(read_source(name), name, facts, hosts=contract.hosts)
        findings += result["findings"]
        files.append({"file": name, "claims": result["claims"],
                      "problems": len(result["findings"])})
    data = {"facts": facts["file"], "confirmed": len(facts["confirmed"]),
            "to_confirm": len(facts["to_confirm"]), "files": files,
            "limits": "matched by words and numbers; a pass is not proof a claim is true"}
    lines = [f"{f['file']}: {f['claims']} claim(s), {f['problems']} problem(s)" for f in files]
    return emit(args, contract, "geo facts-fit", data, findings, lines, save="geo-facts-fit")


def _off_site(contract, run_date: str) -> dict:
    from ..geo import GeoError, offsite, panel

    try:
        loaded = panel.load(contract)
    except GeoError as exc:
        if exc.code != 3:
            raise
        return {"state": "unavailable", "reason": str(exc), "n": 0, "domains": []}
    found = panel.latest_run(contract, loaded["version"], run_date)
    records = panel.answers(contract, found, loaded["version"]) if found else []
    return {**offsite.cited_domains(loaded, records, contract.hosts), "run_date": found}


def run_listings(args) -> int:
    from .. import envelope, market_uses, runstore
    from ..geo import offsite

    contract = resolved_of(args).contract
    run_date, today = dates(args)
    tracker = offsite.load_listings(contract, args.file)
    report = offsite.listing_report(tracker, today)
    findings = report.pop("findings")
    drafts = []
    if args.draft:
        facts_path = contract.role_path("facts")
        confirmed = _facts(contract)["confirmed"] if facts_path and facts_path.is_file() else []
        drafts = offsite.write_drafts(contract, tracker, confirmed)
    data = {**report, "cited_when_absent": _off_site(contract, run_date), "drafts": drafts,
            "sending": offsite.SENDER_NOTE}
    live_count = report["listings_live"]
    if live_count["state"] == "measured" and not args.no_save:
        runstore.save_reading(contract, run_date, "listings", envelope.make(
            "listings", [], source="listing tracker", access="file",
            summary={"listings_live": live_count}), replace=True)
    lines = [f"listings live: {live_count['value']} [{live_count['state']}]"]
    lines += [f"{i['name']}: {i['state']} ({i['date']})" for i in report["listings"]]
    cited = data["cited_when_absent"]
    lines += [f"cited without the brand: {d['domain']} in {d['answers']} of {cited['n']} answers"
              for d in cited["domains"][:20]]
    data["market_candidates"] = market_uses.listing_candidates(contract, run_date)
    lines += [f"candidate (estimate): {c['host']} cited {c['citations']} time(s) by AI answers, "
              f"data {c['data_date']}" for c in data["market_candidates"][:20]]
    lines += [f"draft written: {p}" for p in drafts]
    if drafts:
        lines.append(offsite.SENDER_NOTE)
    return emit(args, contract, "geo listings", data, findings, lines, save="geo-listings")


def run_surface(args) -> int:
    from ..geo import GeoError, assistant_surface, offsite, read_source

    resolved = resolved_of(args)
    contract = resolved.contract
    run_date, today = dates(args)
    if not contract.has_module("assistant-surface"):
        raise GeoError("the contract does not list the module assistant-surface", 3)
    env = assistant_surface.read_usage(resolved, run_date, today, save=not args.no_save)
    used = assistant_surface.usage(env)
    findings = used.pop("findings")
    listing = offsite.listing_report(offsite.load_listings(contract, args.listings), today)
    listing["listings"] = [i for i in listing["listings"]
                           if i.get("kind") == "assistant_directory"]
    findings += [f for f in listing.pop("findings") if f["catalog_id"] == "GEO-03"]
    listing.pop("counts")
    listing.pop("listings_live")
    compared = {"state": "not_read", "reason": "no tool list was given (--tools)"}
    if args.tools:
        view = view_of(contract, args.base)
        names = assistant_surface.tool_names(read_source(args.tools, view))

        def text_of(source: str) -> str | None:
            try:
                return read_source(source, view)
            except GeoError:
                return None

        pages = [text_of(p) for p in args.page or [view.public_origin + "/"]]
        documents = {"llms.txt": text_of(args.llms or view.public_origin + "/llms.txt"),
                     "public pages": None if None in pages else "\n".join(pages)}
        compared = assistant_surface.agreement(names, documents, args.tools)
        findings += compared.pop("findings")
        compared["state"] = "measured"
    data = {"directory_listings": listing["listings"], "usage": used, "agreement": compared}
    lines = [f"listing {i['name']}: {i['state']}" for i in listing["listings"]]
    lines += [f"{k}: {used[k]['value']} [{used[k]['state']}]" for k in
              ("calls", "errors", "accounts_peak_day", "signups_after_connect")]
    lines.append(f"tool agreement: {compared['state']}")
    return emit(args, contract, "geo surface", data, findings, lines, save="geo-surface")


def run_report(args) -> int:
    from .. import runstore
    from .. import market, market_uses
    from ..geo import scorecards

    resolved = resolved_of(args)
    run_date, today = dates(args)
    contract = resolved.contract
    if not args.run_date and not runstore.run_dir(contract, run_date).is_dir():
        run_date = runstore.previous_run(contract, run_date) or run_date
    result = scorecards.build(resolved, run_date, today)

    def show(title: str, block: dict) -> list[str]:
        out = [f"{title}: {block['counts']}"]
        out += [f"  {c['id']}: {c['result']} [{c['state']}]"
                + (f" {c['reason']}" if c.get("reason") else "") for c in block["checks"]]
        return out

    lines = [f"run {run_date}"] + show("Search scorecard", result["search"])
    lines += show("GEO scorecard", result["geo"])
    for name, block in result["geo"]["engines"].items():
        lines += show(f"GEO, {name}", block)
    data = {"scorecards": result}
    found = market.geo_lines(contract, run_date)
    found += [f"  retrieved, not cited: {r['url']} ({r['retrieved']}; estimate, data "
              f"{r['data_date']}): a candidate for an answer-first rewrite (/creo-seo:content)"
              for r in market_uses.rewrite_candidates(contract, run_date)]
    if found:
        data["market"] = found
        lines += found
    return emit(args, contract, "geo report", data, [], lines)
