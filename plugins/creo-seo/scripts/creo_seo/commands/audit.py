"""Command group ``audit``: script checks beyond single pages."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from ..resolver import resolve
from . import site as site_cmd


def register(subparsers) -> None:
    group = subparsers.add_parser("audit", help="script checks of the site, by family and stage")
    commands = group.add_subparsers(dest="audit_command", required=True)

    def add(name: str, func, text: str):
        command = commands.add_parser(name, help=text)
        command.set_defaults(func=_guard(func))
        command.add_argument("--today", type=site_cmd._date, help="run date (default: UTC today)")
        return command

    command = add("run", run_run, "run every script check that fits the contract")
    command.add_argument("--family", help="sample only this page family; writes "
                         "checks/audit.<family>.json")
    command.add_argument("--merge", action="store_true",
                         help="run no check: merge the run's per-family files into checks/audit.json")
    command.add_argument("--base", metavar="URL", help="fetch contract hosts from here")
    command.add_argument("--local", action="store_true", help="read repo.commands.local_url")
    command.add_argument("--checks", metavar="ID,ID", help="catalog ids or check names")
    command.add_argument("--sample", type=site_cmd._positive, default=10,
                         help="sitemap pages per family (default 10)")
    command.add_argument("--max-pages", type=site_cmd._positive, default=100,
                         help="cap of the crawl (default 100)")
    command = add("closed-state", run_closed, "is every host closed (the fail-closed test)")
    command.add_argument("--base", metavar="URL", help="for example repo.commands.local_url")
    command = add("domain-move", run_move, "old addresses redirect to the new host")
    command.add_argument("--old", required=True, metavar="ORIGIN", help="the old site address")
    command.add_argument("--map", metavar="FILE", help='lines "old-address new-address"')
    command.add_argument("--sample", type=site_cmd._positive, default=10)
    command = add("compare-rendered", run_rendered, "served HTML against a browser's copy")
    command.add_argument("--url", required=True)
    command.add_argument("--rendered-file", required=True, metavar="FILE")
    command.add_argument("--base", metavar="URL")


def _guard(function):
    def run(args) -> int:
        from ..audit import AuditError
        from ..fetch import FetchRefused

        resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
        try:
            return function(args, resolved)
        except AuditError as exc:
            print(f"creo_seo: {exc}", file=sys.stderr)
            return 2
        except FetchRefused as exc:
            print(f"creo_seo: {exc}", file=sys.stderr)
            return 1
    return run


def _lines(findings: list[dict]) -> list[str]:
    """Findings grouped by page family; site-wide ones first."""
    out, current = [], object()
    for row in findings:
        if row["family"] != current:
            current = row["family"]
            out.append(f"family: {current or 'site-wide'}")
        state = row["state"] + (f", n={row['n']}" if "n" in row else "")
        out.append(f"  [{row['level']}] {row['catalog_id'] or '-'} ({state}) "
                   f"{row['evidence']}: {row['message']}")
    return out


def _finish(args, document: dict, lines: list[str]) -> int:
    failed = any(f["level"] == "fail" for f in document["findings"])
    if args.json:
        print(json.dumps({"command": f"audit {args.audit_command}", "ok": not failed, **document},
                         indent=2))
    else:
        print("\n".join([*lines, "FAILED" if failed else "ok"]))
    return 1 if failed else 0


def run_run(args, resolved) -> int:
    from .. import audit, market, runstore

    if args.merge:
        if args.family or args.checks or args.base or args.local:
            raise audit.AuditError("--merge runs no check: it takes no --family, --checks, "
                                   "--base or --local")
        return run_merge(args, resolved)
    context = audit.make_context(
        resolved, base=args.base, local=args.local, today=args.today, family=args.family,
        sample=args.sample, max_pages=args.max_pages)
    only = {c.strip() for c in args.checks.split(",") if c.strip()} if args.checks else None
    document = audit.run_checks(context, only)
    try:
        document["written"] = str(audit.save(context, document))
    except (runstore.RunStoreError, OSError) as exc:
        document["written"] = None
        print(f"creo_seo: the findings were not saved: {exc}", file=sys.stderr)
    lines = [f"audit of {document['base']}: {', '.join(document['checks_run']) or 'no check'}"]
    lines += _lines(document["findings"])
    lines += [f"disabled {r['catalog_id']}: {r['disabled_reason']}" for r in document["disabled"]]
    lines += [f"not run {r['id']}: {r['reason']}" for r in document["not_run"]]
    lines += [f"caveat: {c}" for c in document["caveats"]]
    found = market.audit_lines(resolved.contract, context.today.isoformat(), args.family)
    if found:
        document["market"] = found
        lines += found
    if document["written"]:
        lines.append(f"written: {document['written']}")
    return _finish(args, document, lines)


def run_merge(args, resolved) -> int:
    from .. import audit, runstore

    today = args.today or datetime.now(timezone.utc).date()
    try:
        document = audit.merge(resolved.contract, today.isoformat())
    except runstore.RunStoreError as exc:
        raise audit.AuditError(str(exc)) from None
    lines = [f"merged {', '.join(document['merged'])}", *_lines(document["findings"]),
             f"written: {document['written']}"]
    return _finish(args, document, lines)


def run_closed(args, resolved) -> int:
    from .. import audit

    context = audit.make_context(resolved, base=args.base, today=args.today)
    findings = audit.run_closed_state(context)
    base = context.view.base or context.view.public_origin
    return _finish(args, {"base": base, "findings": findings},
                   [f"closed state of {base}", *_lines(findings)])


def run_move(args, resolved) -> int:
    from .. import audit

    parts = urlsplit(args.old)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise audit.AuditError("--old expects an http or https address")
    context = audit.make_context(resolved, today=args.today, sample=args.sample,
                                 extra_hosts=(parts.hostname.lower(),))
    findings = audit.run_domain_move(context, f"{parts.scheme}://{parts.netloc}", args.map)
    return _finish(args, {"findings": findings},
                   [f"move from {args.old} to {context.view.public_origin}", *_lines(findings)])


def run_rendered(args, resolved) -> int:
    from .. import audit

    context = audit.make_context(resolved, base=args.base, today=args.today)
    facts, findings = audit.compare_rendered(context, args.url, args.rendered_file)
    lines = [f"{name}: served {v['served']!r}, rendered {v['rendered']!r}"
             for name, v in facts.items()]
    return _finish(args, {"url": args.url, "facts": facts, "findings": findings},
                   [*lines, *_lines(findings)])
