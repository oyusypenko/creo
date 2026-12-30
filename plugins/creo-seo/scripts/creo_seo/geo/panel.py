"""The prompt panel: sampled answers, rates with n and a Wilson 95% interval.

Rules enforced:

* one answer proves nothing: every rate carries n and an interval;
* a change is reported only when the intervals of two comparable runs do not
  overlap, otherwise "no change shown";
* runs compare only with the same panel version, prompts, engines, route and
  web-search mode; a prompt that did not run is left out of n;
* a raw answer is never overwritten or deleted.
"""

from __future__ import annotations

import json
import math
import re
import shlex
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from .. import approvals, credentials, envelope, ledgers, minischema, runstore
from . import GeoError, now_iso

Z95 = 1.959964
RECIPE = "reference/console-recipes/ai-assistants.md"
PROVIDER_TIMEOUT = 300


def load(contract, path: str | None = None) -> dict:
    """The validated panel file; ``version`` as text."""
    file = Path(path) if path else contract.role_path("prompt_panel")
    if file is None:
        raise GeoError("the contract does not map paths.prompt_panel", 3)
    if not file.is_file():
        raise GeoError(f"there is no prompt panel at {file}", 3)
    try:
        data = tomllib.loads(file.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise GeoError(f"{file}: not a TOML file: {exc}") from None
    broken = minischema.errors(minischema.validate(data, minischema.load_schema("prompt-panel")))
    if broken:
        raise GeoError(f"{file}: " + "; ".join(f"{p.path}: {p.message}" for p in broken[:5]))
    ids = [p["id"] for p in data["prompts"]]
    if len(ids) != len(set(ids)):
        raise GeoError(f"{file}: two prompts share an id")
    data["version"] = str(data["version"])
    data["file"] = str(file)
    return data


def items(panel: dict) -> list[dict]:
    return [{"engine": engine, "prompt_id": p["id"], "run_n": n, "text": p["text"],
             "intent": p["intent"], "family": p["family"]}
            for engine in panel["engines"] for p in panel["prompts"]
            for n in range(1, p.get("runs", panel["runs_per_prompt"]) + 1)]


def _folder(contract, run_date: str) -> Path:
    return runstore.run_dir(contract, run_date) / "panel"


def answers(contract, run_date: str, version: str | None = None) -> list[dict]:
    """One answer per (engine, prompt, run): the latest sampled one, else the latest."""
    folder = _folder(contract, run_date)
    best: dict[tuple, tuple] = {}
    for path in sorted(folder.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            key = (record["engine"], record["prompt_id"], record["run_n"])
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            continue
        if version is not None and str(record.get("panel_version")) != version:
            continue
        rank = (record.get("state", "sampled") == "sampled", record.get("stored_at", ""), path.name)
        if key not in best or rank > best[key][0]:
            best[key] = (rank, {"state": "sampled", **record, "file": str(path)})
    return [record for _, record in best.values()]


def _free_name(folder: Path, stem: str) -> Path:
    number, path = 1, folder / f"{stem}.json"
    while path.exists():
        number += 1
        path = folder / f"{stem}.{number}.json"
    return path


def _write(path: Path, data) -> Path:
    runstore.write_atomic(path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode())
    return path


def _answer_problems(panel: dict, record) -> list[str]:
    schema = minischema.load_schema("panel-answer")
    found = [f"{p.path or '(root)'}: {p.message}"
             for p in minischema.errors(minischema.validate(record, schema))]
    if found:
        return found
    if str(record["panel_version"]) != panel["version"]:
        found.append(f"panel_version: the panel is at version {panel['version']}")
    if record["engine"] not in panel["engines"]:
        found.append(f"engine: not one of {', '.join(panel['engines'])}")
    if record["prompt_id"] not in [p["id"] for p in panel["prompts"]]:
        found.append("prompt_id: not a prompt of the panel")
    if record.get("state", "sampled") == "sampled" and not record["answer_text"].strip():
        found.append("answer_text: a sampled answer needs the full text")
    if record.get("state") == "not_read" and not record.get("reason"):
        found.append("reason: a not_read answer needs one")
    return found


def store(contract, panel: dict, run_date: str, record) -> Path:
    """Keep one raw answer. An invalid one is kept under panel/rejected/ and refused."""
    folder = _folder(contract, run_date)
    problems = _answer_problems(panel, record)
    if problems:
        kept = _write(_free_name(folder / "rejected", "answer"),
                      {"problems": problems, "record": record})
        raise GeoError(f"the answer was refused ({'; '.join(problems[:5])}); kept at {kept}")
    stored = {**record, "state": record.get("state", "sampled"), "stored_at": now_iso()}
    stored = json.loads(credentials.redact(json.dumps(stored)))
    stem = f"{stored['engine']}.{stored['prompt_id']}.{stored['run_n']}"
    return _write(_free_name(folder, stem), stored)


# -- approval ----------------------------------------------------------------

def target(panel: dict) -> str:
    return f"panel-v{panel['version']}"


def started(contract, panel: dict, run_date: str) -> bool:
    entries = ledgers.read_all(ledgers.path(contract, "console-actions"))
    return any(e.get("action") == "panel.run" and e.get("run_date") == run_date
               and e.get("target") == target(panel) and e.get("result") != "refused"
               for e in entries)


def decide(resolved, panel: dict, today: str, run_date: str,
           owner_said: str | None = None) -> dict:
    """The panel.run decision; a run already in the ledger may be resumed."""
    if started(resolved.contract, panel, run_date):
        return {"allowed": True, "code": 0, "reason": "this panel run is already in the ledger"}
    return approvals.decide_with_session(resolved, "panel.run", target(panel), today=today,
                                         run_date=run_date, owner_said=owner_said).as_dict()


def mark_started(resolved, panel: dict, today: str, run_date: str,
                 owner_said: str | None = None) -> str | None:
    """Ledger the panel run once; returns why it could not be recorded."""
    if started(resolved.contract, panel, run_date):
        return None
    try:
        approvals.record(resolved, "panel.run", target(panel), "started", approval_id=None,
                         run_date=run_date, at=f"{today}T{now_iso()[11:]}",
                         owner_said=owner_said)
    except approvals.ApprovalRefused as exc:
        return f"panel.run was not allowed: {exc}"
    return None


# -- provider runner ---------------------------------------------------------

def run_provider(resolved, panel: dict, command: str, today: str, run_date: str,
                 limit: int | None = None, owner_said: str | None = None) -> dict:
    """Run the contract's command once per pending prompt, each behind paid.api_call.

    One ``owner_said`` covers the calls of this invocation only, and only up to a
    stated ``limit``. Nothing is written unless panel.run and paid.api_call are
    both allowed.
    """
    contract = resolved.contract
    done = {(a["engine"], a["prompt_id"], a["run_n"])
            for a in answers(contract, run_date, panel["version"])
            if a.get("state") == "sampled"}
    pending = [i for i in items(panel) if (i["engine"], i["prompt_id"], i["run_n"]) not in done]
    stored, failed, stopped = [], [], None
    argv = shlex.split(command)
    if not argv:
        raise GeoError("sources.ai_panel.command is empty")
    if pending:
        stopped = _refusal(resolved, panel, today, run_date, len(pending), limit, owner_said)
    for item in [] if stopped else pending[:limit]:
        name = f"ai_panel:{target(panel)}:{item['engine']}:{item['prompt_id']}:{item['run_n']}"
        try:
            approvals.record(resolved, "paid.api_call", name, "requested", approval_id=None,
                             run_date=run_date, at=f"{today}T{now_iso()[11:]}",
                             owner_said=owner_said)
        except approvals.ApprovalRefused as exc:
            stopped = {"code": exc.code, "reason": str(exc)}
            break
        args = ["--engine", item["engine"], "--prompt-id", item["prompt_id"], "--run-n",
                str(item["run_n"]), "--panel-version", panel["version"], "--prompt", item["text"]]
        try:
            code, out, err = envelope._run(argv + args, "ai_panel", contract.root, PROVIDER_TIMEOUT)
            if code != 0:
                raise envelope.AdapterError(f"exit {code}: {err.strip()[:200]}")
            record = json.loads(out)
            if isinstance(record, dict):
                record.update(panel_version=panel["version"], engine=item["engine"],
                              prompt_id=item["prompt_id"], run_n=item["run_n"], route="provider")
            stored.append(str(store(contract, panel, run_date, record)))
        except (envelope.AdapterError, ValueError, GeoError) as exc:
            failed.append({**{k: item[k] for k in ("engine", "prompt_id", "run_n")},
                           "reason": credentials.redact(str(exc))})
    return {"pending": len(pending), "stored": stored, "failed": failed, "stopped": stopped}


def _refusal(resolved, panel: dict, today: str, run_date: str, pending: int,
             limit: int | None, owner_said: str | None) -> dict | None:
    """Why no paid call may be made, else None after the panel run is ledgered."""
    run = decide(resolved, panel, today, run_date, owner_said)
    if not run["allowed"]:
        return {"code": run["code"], "reason": run["reason"]}
    paid = approvals.decide_with_session(resolved, "paid.api_call", "ai_panel", today=today,
                                         run_date=run_date, owner_said=owner_said)
    if not paid.allowed:
        reason = paid.reason
        if paid.code == 4:
            reason += f" ({pending} paid call(s) pending)"
        return {"code": paid.code, "reason": reason}
    if paid.owner_said and limit is None:
        raise GeoError(f"--owner-said needs --limit N: the owner's yes is for a stated number "
                       f"of paid calls; {pending} pending")
    problem = mark_started(resolved, panel, today, run_date, owner_said)
    return {"code": 1, "reason": problem} if problem else None


# -- rates -------------------------------------------------------------------

def wilson(successes: int, n: int) -> tuple[float, float]:
    """Wilson 95% score interval of a proportion."""
    if n <= 0 or not 0 <= successes <= n:
        raise ValueError("need 0 <= successes <= n and n > 0")
    p, z2 = successes / n, Z95 * Z95
    centre = p + z2 / (2 * n)
    spread = Z95 * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    low, high = (centre - spread) / (1 + z2 / n), (centre + spread) / (1 + z2 / n)
    return round(max(0.0, low), 4), round(min(1.0, high), 4)


def names_in(text: str, names: list[str]) -> list[str]:
    return [n for n in names if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text, re.I)]


def on_hosts(url: str, hosts: list[str]) -> bool:
    text = url if "://" in url else "https://" + url
    host = (urlsplit(text).hostname or "").lower()
    return any(host == h.lower() or (h.startswith("*.") and host.endswith(h[1:].lower()))
               for h in hosts)


def _rate(successes: int, n: int, reason: str) -> dict:
    if not n:
        return {"value": None, "state": "not_read", "reason": reason, "n": 0, "count": 0,
                "interval": None}
    return {"value": round(successes / n, 4), "state": "sampled", "n": n, "count": successes,
            "interval": list(wilson(successes, n))}


def measure(panel: dict, records: list[dict], hosts: list[str]) -> dict:
    """Mention and citation rate of the sampled records."""
    read = [r for r in records if r.get("state") == "sampled"]
    mentions = sum(bool(names_in(r["answer_text"], panel["brand_terms"])) for r in read)
    cited = sum(any(on_hosts(u, hosts) for u in r["cited_urls"]) for r in read)
    reason = "no sampled answer"
    return {"n": len(read), "not_read": len(records) - len(read),
            "mention_rate": _rate(mentions, len(read), reason),
            "citation_rate": _rate(cited, len(read), reason),
            "routes": sorted({r.get("route", "browser") for r in read}),
            "web_search": sorted({r.get("web_search", "unknown") for r in read}),
            "prompts": sorted({r["prompt_id"] for r in read}),
            "models": sorted({r["model"] for r in read}),
            "evidence": sorted(r["file"] for r in read)}


def change(current: dict, previous: dict | None) -> str:
    """"up" or "down" only when two comparable intervals do not overlap."""
    if previous is None:
        return "no earlier run"
    for key, label in (("routes", "route"), ("web_search", "web search mode"),
                       ("prompts", "set of prompts read")):
        if current[key] != previous[key]:
            return f"not comparable: the {label} differs"
    return "no change shown"


def _compare(current: dict, previous: dict | None) -> dict:
    out = {}
    for key in ("mention_rate", "citation_rate"):
        verdict = change(current, previous)
        now, before = current[key], (previous or {}).get(key)
        if verdict == "no change shown" and now["interval"] and before["interval"]:
            if now["interval"][0] > before["interval"][1]:
                verdict = "up"
            elif now["interval"][1] < before["interval"][0]:
                verdict = "down"
        elif verdict == "no change shown":
            verdict = "not comparable: a run has no sampled answer"
        out[key] = verdict
    return out


def previous_run(contract, version: str, before: str) -> str | None:
    date_ = before
    while (date_ := runstore.previous_run(contract, date_)) is not None:
        if any(a.get("state") == "sampled" for a in answers(contract, date_, version)):
            return date_
    return None


def latest_run(contract, version: str | None, upto: str) -> str | None:
    """The newest run date up to ``upto`` that holds panel answers."""
    if answers(contract, upto, version):
        return upto
    date_ = upto
    while (date_ := runstore.previous_run(contract, date_)) is not None:
        if answers(contract, date_, version):
            return date_
    return None


def report(contract, panel: dict, run_date: str) -> dict:
    """Per engine and pooled rates of one run, compared with the previous one."""
    records = answers(contract, run_date, panel["version"])
    before = previous_run(contract, panel["version"], run_date)
    old = answers(contract, before, panel["version"]) if before else []
    planned = items(panel)

    def block(engine: str | None) -> dict:
        def of(found):
            return [r for r in found if engine is None or r["engine"] == engine]
        now = measure(panel, of(records), contract.hosts)
        then = measure(panel, of(old), contract.hosts) if before else None
        if then is not None and not then["n"]:
            then = None
        now["planned"] = sum(engine is None or i["engine"] == engine for i in planned)
        now["previous"] = None if then is None else {
            k: then[k] for k in ("n", "mention_rate", "citation_rate")}
        now["change"] = _compare(now, then)
        return now

    engines = {engine: block(engine) for engine in panel["engines"]}
    overall = block(None)
    read_now = {a for a, b in engines.items() if b["n"]}
    read_then = {r["engine"] for r in old if r.get("state") == "sampled"}
    if before and read_now != read_then:
        overall["change"] = {k: "not comparable: the engines read differ" for k in overall["change"]}
    overall["note"] = "pooled answers of all engines: it moves with the engine mix; read each engine"
    return {"panel_version": panel["version"], "run_date": run_date, "previous_run": before,
            "engines": engines, "overall": overall}


def reading(result: dict) -> dict:
    """The ``ai_panel`` reading that fills the run record."""
    overall = result["overall"]
    rate = overall["mention_rate"]
    if overall["n"]:
        summary = {
            "panel_mention_rate": envelope.value(rate["value"], "sampled", n=overall["n"],
                                                 reason=f"n={overall['n']}"),
            "panel_n": envelope.value(overall["n"]),
            "panel_version": envelope.value(result["panel_version"]),
        }
    else:
        summary = {c: envelope.value(None, "not_read", reason="no sampled answer")
                   for c in ("panel_mention_rate", "panel_n", "panel_version")}
    rows = [{"engine": name, "n": b["n"], "mention_rate": b["mention_rate"],
             "citation_rate": b["citation_rate"]} for name, b in result["engines"].items()]
    access = "provider" if overall["routes"] == ["provider"] else "browser"
    return envelope.make("ai_panel", rows, source="prompt panel", access=access, summary=summary,
                         caveats=["sampled answers; signed-in web and provider answers differ",
                                  overall["note"]],
                         status="ok" if overall["n"] == overall["planned"] else "partial")
