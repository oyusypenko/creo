"""report pdf: a readable PDF copy of a report; the markdown stays the source.

Exit codes: 0 the PDF is written; 1 refused or the markdown is missing; 2 usage
or contract error; 3 no browser can print (the HTML is kept beside the report).
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from .. import actionplan, baseline, ledgers, report_pages, report_print, runstore
from ..resolver import resolve

# kind: (markdown file, subtitle, the workflow that writes it)
KINDS = {
    "baseline": ("baseline-report.md", "SEO baseline", "/creo-seo:baseline"),
    "weekly": ("report.md", "SEO weekly report", "/creo-seo:weekly"),
    "daily": ("daily-report.md", "SEO daily report", "/creo-seo:daily"),
    "audit": ("audit-report.md", "SEO audit", "/creo-seo:audit"),
    "geo": ("geo-report.md", "AI search report", "/creo-seo:geo"),
    "ship-fixes": ("ship-fixes-report.md", "SEO fixes shipped", "/creo-seo:baseline-ship-fixes"),
    "recheck": ("recheck-report.md", "SEO re-audit", "/creo-seo:baseline-recheck"),
}


class Refused(Exception):
    pass


def register(subparsers) -> None:
    group = subparsers.add_parser("report", help="readable copies of the reports")
    commands = group.add_subparsers(metavar="<command>", required=True)
    command = commands.add_parser("pdf", help="print a report to PDF", allow_abbrev=False)
    source = command.add_mutually_exclusive_group(required=True)
    source.add_argument("--kind", choices=(*KINDS, "action-plan"))
    source.add_argument("--file", metavar="PATH", help="any markdown file inside the project")
    command.add_argument("--run-date", metavar="YYYY-MM-DD",
                         help="run folder (default: the newest that holds the report)")
    command.add_argument("--out", metavar="PATH", help="with --file: where the PDF goes")
    command.add_argument("--html", action="store_true", help="keep the HTML as well")
    command.set_defaults(func=run)


def _inside(contract, path: Path, suffix: str) -> Path:
    """The real path, which must be in the project and end in ``suffix``."""
    real = path.resolve()
    if not real.is_relative_to(contract.root.resolve()):
        raise Refused(f"{path} is outside the project folder")
    if real.suffix.lower() != suffix:
        raise Refused(f"{path} is not a {suffix} file")
    return real


def _dated(contract, name: str) -> list[str]:
    """Run dates whose folder holds ``name``, newest first."""
    base = runstore.runs_dir(contract)
    if not base.is_dir():
        return []
    return sorted((p.name for p in base.iterdir()
                   if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name) and (p / name).is_file()),
                  reverse=True)


def _run_of(contract, wanted: str | None, name: str, workflow: str) -> str:
    if wanted:
        day = runstore.check_date(wanted)
        if (runstore.run_dir(contract, day) / name).is_file():
            return day
    elif found := _dated(contract, name):
        return found[0]
    where = runstore.runs_dir(contract) / (wanted or "<run date>") / name
    raise Refused(f"missing {where}: the {workflow} workflow writes it")


def _ledger_items(contract) -> list[dict] | None:
    if contract.role_path("ledgers_dir") is None \
            or not ledgers.path(contract, actionplan.LEDGER).is_file():
        return None
    return list(actionplan.items(contract).values())


def _page(args, resolved) -> tuple[str, Path]:
    """(the HTML, where the PDF goes)."""
    contract = resolved.contract
    today = datetime.now(timezone.utc).date().isoformat()
    common = {"site": contract.name, "version": resolved.engine_version, "stage": contract.stage}
    if args.file:
        given = Path(args.file)
        given = given if given.is_absolute() else contract.root / given
        source = _inside(contract, given, ".md")
        if not source.is_file():
            raise Refused(f"missing {given}")
        out = Path(args.out) if args.out else source.with_suffix(".pdf")
        out = out if out.is_absolute() else contract.root / out
        page = report_pages.markdown_page(
            subtitle=source.name, date=today, **common,
            markdown=source.read_text(encoding="utf-8", errors="replace"))
        return page, _inside(contract, out, ".pdf")
    if args.out:
        raise Refused("--out goes with --file; the other reports are saved in their run folder")
    if args.kind == "action-plan":
        name, workflow = baseline.STATE_FILE, "/creo-seo:baseline"
    else:
        name, subtitle, workflow = KINDS[args.kind]
    day = _run_of(contract, args.run_date, name, workflow)
    folder = runstore.run_dir(contract, day)
    if args.kind in ("baseline", "recheck", "action-plan"):
        state = runstore.load_json(contract, day, baseline.STATE_FILE)
        register = runstore.load_json(contract, day, baseline.REGISTER_FILE)
        items = _ledger_items(contract)
        if state and state.get("engine_version"):
            common["started"] = state["engine_version"]
    if args.kind == "action-plan":
        findings = {f.get("id"): f for f in [*(register or {}).get("unverified", []),
                                             *(register or {}).get("findings", [])]}
        page = report_pages.action_plan_page(date=day, items=items, findings=findings, **common)
        return page, _inside(contract, folder / "action-plan.pdf", ".pdf")
    source = _inside(contract, folder / name, ".md")
    markdown = source.read_text(encoding="utf-8", errors="replace")
    if args.kind in ("baseline", "recheck"):
        shown = (folder / baseline.REGISTER_FILE).resolve()
        root = contract.root.resolve()
        shown = shown.relative_to(root).as_posix() if shown.is_relative_to(root) \
            else baseline.REGISTER_FILE
        page = report_pages.baseline_page(date=day, state=state, register=register, items=items,
                                          markdown=markdown, register_path=shown, **common)
    else:
        page = report_pages.markdown_page(subtitle=subtitle, date=day, markdown=markdown, **common)
    return page, _inside(contract, folder / name.replace(".md", ".pdf"), ".pdf")


def _save_html(contract, out: Path, page: str) -> Path:
    """Beside the PDF; a file that the engine did not write is left alone."""
    for target in (out.with_suffix(".html"), out.with_suffix(".print.html")):
        _inside(contract, target, ".html")
        if not target.exists() or (target.is_file() and report_pages.MARK.encode()
                                   in target.read_bytes()[:1000]):
            runstore.write_atomic(target, page.encode("utf-8"))
            return target
    raise Refused(f"{out.with_suffix('.html')} exists and is not a report; not overwritten")


def run(args) -> int:
    resolved = resolve(args.contract, Path(args.cwd) if args.cwd else None)
    contract = resolved.contract
    try:
        page, out = _page(args, resolved)
        if out.exists() and not report_print.is_pdf(out):
            raise Refused(f"{out} exists and is not a PDF; not overwritten")
        printed, problems = report_print.to_pdf(page, out)
        kept = _save_html(contract, out, page) if args.html or not printed else None
    except (Refused, ledgers.LedgerError, actionplan.ActionPlanError) as exc:
        print(f"report: {exc}", file=sys.stderr)
        return getattr(exc, "code", 1)
    except (runstore.RunStoreError, OSError) as exc:
        print(f"report: {exc}", file=sys.stderr)
        return 2
    pages = report_print.page_count(out) if printed else None
    for problem in problems:
        print(f"report: {problem}", file=sys.stderr)
    if args.json:
        print(json.dumps({"pdf": str(out) if printed else None, "pages": pages,
                          "html": str(kept) if kept else None}))
    elif printed:
        print(f"saved {out}" + (f" ({pages} page{'s' if pages != 1 else ''})" if pages else ""))
        if kept:
            print(f"saved {kept}")
    else:
        print(f"saved {kept}")
        print(f"no PDF: open it and print to PDF, or name a Chromium-family browser in "
              f"{report_print.BROWSER_ENV}")
    return 0 if printed else 3
