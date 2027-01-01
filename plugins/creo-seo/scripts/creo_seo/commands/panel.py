"""Command group ``panel``: plan, ingest, run (provider) and report.

Exit codes: 0 ok, 1 refused, 2 usage or input error, 3 unavailable, 4 needs the
owner's approval (nothing was run).
"""

from __future__ import annotations

import json

from .console import OWNER_SAID_HELP
from .geo import _positive, add_command, dates, emit, resolved_of


def _refuse_chosen_date(today: str) -> None:
    """ingest and run write the console-actions ledger: the date must be real."""
    from .. import approvals

    approvals.real_date_or_refuse(today)


def register(subparsers) -> None:
    group = subparsers.add_parser("panel", help="the AI prompt panel: sampled visibility")
    commands = group.add_subparsers(dest="panel_command", required=True)

    def add(name, func, text):
        command = add_command(commands, name, func, text)
        command.add_argument("--panel", metavar="FILE", help="default: paths.prompt_panel")
        return command

    command = add("plan", run_plan, "check the approval and print what to run")
    command.add_argument("--owner-said", metavar="TEXT", help=OWNER_SAID_HELP)
    command = add("ingest", run_ingest, "validate and keep one raw answer")
    command.add_argument("--file", required=True, help="the answer, as JSON")
    command = add("run", run_provider, "run the contract's provider command per prompt")
    command.add_argument("--limit", type=_positive, metavar="N")
    command.add_argument("--owner-said", metavar="TEXT", help=OWNER_SAID_HELP)
    add("report", run_report, "rates per engine with n and interval")
    add("suggest", run_suggest, "questions to consider for the panel, from market data")


def _source(contract) -> dict:
    return contract.source("ai_panel") or {}


def _declared(contract) -> str:
    from ..geo import GeoError

    access = _source(contract).get("access", "none")
    if access not in ("browser", "provider"):
        raise GeoError("sources.ai_panel is not declared with access browser or provider", 3)
    return access


def _needs(resolved, decision: dict, calls: int) -> str:
    """What panel run needs before it may make ``calls`` paid calls."""
    paid = resolved.effective["policy"].get("paid_api", "ask")
    if paid == "never":
        return "panel run cannot run: policy.paid_api is never"
    if paid == "capped":
        return (f"panel run needs an approval of paid.api_call with max_per_month "
                f"({calls} call(s) pending)")
    return (f"panel run needs the owner's yes for {calls} paid call(s): "
            f"panel run --limit {calls} --owner-said \"<the owner's words>\"")


def run_plan(args) -> int:
    from ..geo import panel

    resolved = resolved_of(args)
    contract = resolved.contract
    run_date, today = dates(args)
    access = _declared(contract)
    loaded = panel.load(contract, args.panel)
    done = {(a["engine"], a["prompt_id"], a["run_n"])
            for a in panel.answers(contract, run_date, loaded["version"])
            if a.get("state") == "sampled"}
    todo = [i for i in panel.items(loaded) if (i["engine"], i["prompt_id"], i["run_n"]) not in done]
    if access == "browser":
        decision = panel.decide(resolved, loaded, today, run_date, args.owner_said)
        how = {"recipe": panel.RECIPE, "then": "panel ingest --file answer.json per answer"}
    else:
        from .. import approvals
        decision = panel.decide(resolved, loaded, today, run_date, args.owner_said)
        if decision["allowed"]:
            decision = approvals.decide_with_session(
                resolved, "paid.api_call", "ai_panel", today=today, run_date=run_date,
                owner_said=args.owner_said).as_dict()
        how = {"command": _source(contract).get("command"), "then": "panel run"}
    allowed = decision["allowed"]
    data = {"panel_version": loaded["version"], "run_date": run_date, "access": access,
            "web_search": loaded.get("web_search", "on"), "decision": decision, "how": how,
            "already_stored": len(done), "items": todo if allowed else []}
    lines = [f"panel version {loaded['version']}: {decision['reason']}"]
    if access == "provider" and todo:
        data["needs"] = _needs(resolved, decision, len(todo))
        lines.append(data["needs"])
    if allowed:
        lines.append(f"web search {data['web_search']}; follow {how.get('recipe') or how['then']}")
        lines += [f"{i['engine']} {i['prompt_id']} run {i['run_n']}: {i['text']}" for i in todo]
    return emit(args, contract, "panel plan", data, [], lines, code=decision["code"])


def run_ingest(args) -> int:
    from ..geo import GeoError, panel, read_source

    resolved = resolved_of(args)
    contract = resolved.contract
    run_date, today = dates(args)
    _refuse_chosen_date(today)
    _declared(contract)
    loaded = panel.load(contract, args.panel)
    text = read_source(args.file)
    try:
        record = json.loads(text)
    except ValueError:
        raise GeoError(f"{args.file} is not JSON; the file is left as it is") from None
    path = panel.store(contract, loaded, run_date, record)
    warnings = []
    if record.get("route", "browser") == "browser":
        problem = panel.mark_started(resolved, loaded, today, run_date)
        if problem:
            warnings.append(problem)
    data = {"stored": str(path), "warnings": warnings}
    return emit(args, contract, "panel ingest", data, [],
                [f"stored {path}", *[f"warning: {w}" for w in warnings]])


def run_provider(args) -> int:
    from ..geo import GeoError, panel

    resolved = resolved_of(args)
    contract = resolved.contract
    run_date, today = dates(args)
    _refuse_chosen_date(today)
    command = _source(contract).get("command")
    if _declared(contract) != "provider" or not command:
        raise GeoError("panel run needs sources.ai_panel access = \"provider\" and a command", 3)
    loaded = panel.load(contract, args.panel)
    result = panel.run_provider(resolved, loaded, command, today, run_date, args.limit,
                                args.owner_said)
    code = result["stopped"]["code"] if result["stopped"] else (1 if result["failed"] else 0)
    lines = [f"{len(result['stored'])} of {result['pending']} pending answer(s) stored"]
    lines += [f"failed: {f['engine']} {f['prompt_id']} run {f['run_n']}: {f['reason']}"
              for f in result["failed"]]
    if result["stopped"]:
        lines.append(f"stopped: {result['stopped']['reason']}")
    return emit(args, contract, "panel run", result, [], lines, code=code)


def run_suggest(args) -> int:
    """Prints and saves a list; the panel file is never written."""
    from .. import market_uses, runstore
    from ..geo import GeoError

    contract = resolved_of(args).contract
    run_date, _ = dates(args)
    rows = market_uses.panel_suggestions(contract, run_date)
    if rows is None:
        raise GeoError("no market_ai reading with answer rows: nothing to suggest from", 3)
    path = runstore.save_json(contract, run_date, "lists/panel-suggest.json",
                              {"basis": "estimate", "rows": rows})
    lines = [f"{r['question']} (cited: {', '.join(r['competitors'])}; not the site; estimate, "
             f"data {r['data_date']})" for r in rows] or ["no such question"]
    lines += [f"saved {path}", "candidates only: the owner adds them to the panel file"]
    return emit(args, contract, "panel suggest", {"rows": rows}, [], lines)


def run_report(args) -> int:
    from .. import runstore
    from ..geo import GeoError, finding, panel

    resolved = resolved_of(args)
    contract = resolved.contract
    run_date, _ = dates(args)
    loaded = panel.load(contract, args.panel)
    if not args.run_date:
        run_date = panel.latest_run(contract, loaded["version"], run_date) or run_date
        args.run_date = run_date
    if not panel.answers(contract, run_date, loaded["version"]):
        raise GeoError(f"no panel answer of version {loaded['version']} in {run_date}", 3)
    result = panel.report(contract, loaded, run_date)
    runstore.save_reading(contract, run_date, "ai_panel", panel.reading(result), replace=True)
    findings = []
    for engine, block in result["engines"].items():
        if block["n"] and not block["mention_rate"]["count"]:
            findings.append(finding(
                "panel.brand_absent", "warn", f"{engine}: the brand is named in 0 of "
                f"{block['n']} sampled answers", f"panel run {run_date}", catalog_id="GEO-02",
                state="sampled", n=block["n"]))

    def line(name: str, block: dict) -> str:
        parts = [name, f"n={block['n']} of {block['planned']}"]
        for key in ("mention_rate", "citation_rate"):
            rate = block[key]
            if rate["value"] is None:
                parts.append(f"{key} not_read")
            else:
                low, high = rate["interval"]
                parts.append(f"{key} {rate['value']:.2f} [{low:.2f}, {high:.2f}] "
                             f"({block['change'][key]})")
        return ", ".join(parts)

    lines = [f"panel version {result['panel_version']}, run {run_date}, sampled"]
    lines += [line(name, block) for name, block in result["engines"].items()]
    lines.append(line("pooled (moves with the engine mix)", result["overall"]))
    return emit(args, contract, "panel report", result, findings, lines, save="geo-panel")
