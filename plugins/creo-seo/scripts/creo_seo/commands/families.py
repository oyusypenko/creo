"""Command groups ``families``, ``rollout`` and ``removal``.

Exit codes: 0 ok, 1 findings or a refusal, 2 usage or contract error,
3 unavailable.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .. import credentials, families, index_policy, market_uses, rollout, runstore
from ..collectors import BadInput, Unavailable
from ..resolver import resolve

POLICY_SAMPLE = 5


def register(subparsers) -> None:
    def group(name: str, text: str):
        parser = subparsers.add_parser(name, help=text)
        return parser.add_subparsers(dest=f"{name}_command", required=True)

    def add(commands, name: str, func, text: str):
        command = commands.add_parser(name, help=text, allow_abbrev=False)
        command.add_argument("--today", metavar="YYYY-MM-DD", help="default: UTC today")
        command.set_defaults(func=_guarded(func))
        return command

    def base(command):
        command.add_argument("--base", metavar="URL", help="fetch contract hosts from here")

    fam = group("families", "page families: counts, samples, coverage, index policy")
    add(fam, "list", run_list, "the declared families")
    command = add(fam, "counts", run_counts, "URLs listed per family")
    base(command)
    command.add_argument("--run-date", metavar="D", help="default: --today")
    command.add_argument("--no-save", action="store_true", help="store no reading")
    command = add(fam, "sample", run_sample, "the stable URL sample of a family")
    base(command)
    command.add_argument("--family", help="default: every family")
    command.add_argument("-n", type=int, help="URLs per family (default: sample_per_family)")
    command.add_argument("--out", metavar="FILE", help="write the URLs, one per line")
    command.add_argument("--no-save", action="store_true", help="do not remember the members")
    command = add(fam, "coverage", run_coverage, "indexed share of the sample per family")
    command.add_argument("--run-date", metavar="D", help="default: --today")
    command.add_argument("--no-save", action="store_true", help="leave the reading unchanged")
    command = add(fam, "policy", run_policy, "intended index state against the served pages")
    base(command)
    command.add_argument("--sample", type=int, default=POLICY_SAMPLE, metavar="N",
                         help=f"URLs per family (default {POLICY_SAMPLE})")
    command.add_argument("--urls", metavar="FILE", help="check these URLs as well")
    command.add_argument("--no-save", action="store_true", help="store no check file")

    roll = group("rollout", "staged rollout of a template change")
    command = add(roll, "plan", run_plan, "batch sizes, one batch a week")
    command.add_argument("--family", required=True)
    command.add_argument("--total", type=int, required=True)
    command = add(roll, "next", run_next, "may the next batch ship? exit 1 when not")
    command.add_argument("--family", required=True)
    command.add_argument("--urls", metavar="FILE", help="the shipped batch (remembered)")
    command.add_argument("--run-date", metavar="D", help="run of the reading (default: --today)")
    command.add_argument("--variant", help="read url_inspection.<variant>")
    command.add_argument("--shipped-on", metavar="D", help="when the last batch shipped")

    removal = group("removal", "guarded noindex and redirect")
    command = add(removal, "check", run_removal, "exit 1 when any URL is protected")
    command.add_argument("--urls", metavar="FILE", required=True)


def _guarded(func):
    def run(args) -> int:
        try:
            args.today = runstore.check_date(
                args.today or datetime.now(timezone.utc).date().isoformat())
            resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
            return func(args, resolved)
        except Unavailable as exc:
            return _stop(args, 3, str(exc))
        except (BadInput, runstore.RunStoreError, OSError) as exc:
            return _stop(args, 2, str(exc))
    return run


def _stop(args, code: int, message: str) -> int:
    message = credentials.redact(message)
    if args.json:
        print(json.dumps({"ok": False, "code": code, "message": message}))
    print(f"creo_seo: {message}", file=sys.stderr)
    return code


def _emit(args, document: dict, lines: list[str]) -> None:
    text = json.dumps(document, indent=2) if args.json else "\n".join(lines)
    print(credentials.redact(text))


def _path(args, name: str) -> Path:
    return (Path(args.cwd) if args.cwd else Path.cwd()) / Path(name).expanduser()


def _urls(args, name: str) -> list[str]:
    text = _path(args, name).read_text(encoding="utf-8")
    return [s for s in (line.strip() for line in text.splitlines()) if s and not s.startswith("#")]


def _finding_lines(findings: list[dict]) -> list[str]:
    return [f"[{f['level']}] {f.get('catalog_id') or '-'} {f.get('url') or f.get('family') or ''}: "
            f"{f['message']}" for f in findings]


def run_list(args, resolved) -> int:
    items = [asdict(f) for f in resolved.contract.families]
    _emit(args, {"families": items},
          [f"{f['id']}: {f['kind']}, pattern {f['pattern']}, sitemap {f['sitemap']}"
           for f in items] or ["no families declared"])
    return 0


def run_counts(args, resolved) -> int:
    """Exit 3 when no count could be read."""
    run_date = runstore.check_date(args.run_date or args.today)
    env = families.counts(resolved, today=args.today, base=args.base)
    saved = None if args.no_save else families.save_counts(resolved.contract, run_date, env)
    lines = [f"{column[len('listed.'):]}: "
             f"{r['value'] if r['value'] is not None else r.get('reason')} [{r['state']}]"
             for column, r in env["summary"].items()]
    lines += [f"note: {c}" for c in env.get("caveats") or []]
    lines += [f"saved {saved}"] if saved else []
    _emit(args, {"reading": env, "path": saved}, lines)
    read = any(r["value"] is not None for r in env["summary"].values())
    return 0 if read or not env["summary"] else 3


def run_sample(args, resolved) -> int:
    contract = resolved.contract
    names = [args.family] if args.family else [f.id for f in contract.families]
    if args.family:
        families.family_of(contract, args.family)
    found = families.listing(contract, args.base)
    samples, skipped = [], []
    for name in names:
        try:
            samples.append(families.sample(resolved, name, args.n, listed=found,
                                           save=not args.no_save))
        except Unavailable as exc:
            skipped.append({"family": name, "state": "not_read", "reason": str(exc)})
    if not samples:
        raise Unavailable(skipped[0]["reason"] if skipped else "no families declared")
    urls = [u for s in samples for u in s["urls"]]
    if args.out:
        runstore.write_atomic(_path(args, args.out), "".join(f"{u}\n" for u in urls).encode("utf-8"))
    lines = [] if args.out else urls
    lines += [f"{s['family']}: {len(s['urls'])} of {s['listed']} listed"
              + (f" ({s['note']})" if s["note"] else "") for s in samples]
    lines += [f"{s['family']}: {s['reason']}" for s in skipped]
    _emit(args, {"samples": samples, "skipped": skipped}, lines)
    return 0


def run_coverage(args, resolved) -> int:
    """Exit 1 when a family's share fell, 3 when nothing was read."""
    result = families.coverage(resolved, runstore.check_date(args.run_date or args.today),
                               save=not args.no_save)
    lines = []
    for f in result["families"]:
        if f["state"] != "sampled":
            lines.append(f"{f['family']}: {f['state']}: {f['reason']}")
            continue
        lines.append(f"{f['family']}: {f['indexed']} of {f['n']} sampled indexed, share "
                     f"{f['share']} (95% {f['low']} to {f['high']}); {f['comparison']}")
        if f["canonical_differs"]:
            lines.append(f"  canonical: {f['canonical_differs']} of {f['canonical_compared']} "
                         "differ from the declared one")
        if f["rich_results_invalid"]:
            lines.append(f"  rich results: {f['rich_results_invalid']} of "
                         f"{f['rich_results_checked']} with a verdict are invalid")
    _emit(args, result, lines + _finding_lines(result["findings"]))
    if not any(f["state"] == "sampled" for f in result["families"]):
        return 3
    return 1 if result["findings"] else 0


def run_policy(args, resolved) -> int:
    """Exit 1 on a failed finding, 3 when no page could be read."""
    contract = resolved.contract
    if args.sample < 0:
        raise BadInput("--sample must be 0 or more")
    urls = _urls(args, args.urls) if args.urls else []
    found = families.listing(contract, args.base)
    for family in contract.families if args.sample else []:
        try:
            urls += families.sample(resolved, family.id, args.sample, listed=found,
                                    save=False)["urls"]
        except Unavailable as exc:
            print(f"creo_seo: {exc}", file=sys.stderr)
    if not urls and contract.stage != "prelaunch":
        raise Unavailable("no URL to check: the sitemaps gave none and --urls was not given")
    result = index_policy.check(resolved, urls, today=args.today, base=args.base, listed=found,
                                save=not args.no_save)
    lines = [f"checked {result['checked']} URLs, read {result['read']}"]
    if result["sitemaps"]:
        lines.append(f"absence from sitemaps not judged: {result['sitemaps']}")
    internal = result["internal_links"]
    lines.append(f"internal links: {internal['state']}"
                 + (f" ({internal['reason']})" if internal.get("reason") else ""))
    excluded = []
    if urls and contract.adapter("index_policy"):
        try:
            rows = index_policy.intentions(resolved, list(dict.fromkeys(urls)),
                                           today=args.today)["rows"]
            excluded = [r["url"] for r in rows if r.get("intended") in ("noindex", "gone")]
        except Unavailable as exc:
            lines.append(f"link value of excluded pages not checked: {exc}")
    if excluded:
        lines += market_uses.value_lines(
            market_uses.link_value(contract, args.today, excluded))
    _emit(args, result, lines + _finding_lines(result["findings"]))
    if any(f["level"] == "fail" for f in result["findings"]):
        return 1
    return 0 if result["read"] or not result["checked"] else 3


def run_plan(args, resolved) -> int:
    result = rollout.plan(resolved, args.family, args.total, today=args.today)
    _emit(args, result,
          [f"batch {b['batch']}: {b['size']} URLs, not before {b['earliest']}"
           for b in result["batches"]]
          + [f"stop when the indexed share of a shipped batch is below "
             f"{result['stop_below_indexed']} or not read"])
    return 0


def run_next(args, resolved) -> int:
    urls = _urls(args, args.urls) if args.urls else None
    if args.urls and not urls:
        raise BadInput("the URL file lists no URL")
    result = rollout.next_batch(
        resolved, args.family, today=args.today,
        run_date=runstore.check_date(args.run_date or args.today), urls=urls,
        variant=args.variant, shipped_on=args.shipped_on)
    lines = ([f"allowed: next batch up to {result['next_batch_size']} URLs"] if result["allowed"]
             else [f"stop: {reason}" for reason in result["reasons"]])
    _emit(args, result, lines)
    return 0 if result["allowed"] else 1


def run_removal(args, resolved) -> int:
    result = rollout.removal_check(resolved, _urls(args, args.urls), today=args.today)
    lines = [f"{name}: {c['affected']} affected, {c['protected']} protected"
             for name, c in result["families"].items()]
    lines += [f"not covered: {gap}" for gap in result["gaps"]]
    lines += [f"protected {r['url']}: {r['reason']}" for r in result["urls"] if r["protected"]][:50]
    if not result["link_value_checked"]:
        lines.append(market_uses.NOT_CHECKED)
    lines += [f"keep or redirect {r['url']}: {r['keep_or_redirect']} (estimate)"
              for r in result["urls"] if "keep_or_redirect" in r][:50]
    _emit(args, result, lines)
    return 1 if result["protected"] else 0
