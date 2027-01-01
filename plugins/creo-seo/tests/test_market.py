"""Market data: third-party estimates. Contract, records, checks, report and isolation."""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import pytest

from creo_seo import (actionplan, approvals, baseline, contract as contract_module, live,
                      market, run_record, runstore, sources, weekly)
from creo_seo.analyze import loss
from creo_seo.cli import main
from creo_seo.fetch import FetchError
from creo_seo.resolver import resolve

PLUGIN = Path(__file__).resolve().parents[1]
TODAY = "2027-01-04"
CAPS = ["market_links", "market_keywords", "market_ranks", "market_ai", "market_crawl"]
RIVALS = ["rival-one.example", "rival-two.example"]


def contract_text(caps=CAPS, extra='units_per_month = 1000\n') -> str:
    text = "".join(f'\n[sources.{c}]\nprovider = "ahrefs"\naccess = "mcp"\n' for c in caps)
    return text + f'\n[market]\ncompetitors = {json.dumps(RIVALS)}\n{extra}'


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    root = tmp_path / "project"
    shutil.copytree(PLUGIN / "fixtures" / "programmatic-recovery", root)
    path = without_decision(root) / ".creo" / "seo.toml"
    path.write_text(path.read_text(encoding="utf-8") + contract_text(), encoding="utf-8")
    return root


NONE = '[market]\nservice = "none"\n'


def without_decision(root: Path) -> Path:
    """The sample answers "no market data"; take the answer back."""
    path = root / ".creo" / "seo.toml"
    path.write_text(path.read_text(encoding="utf-8").replace(NONE, ""), encoding="utf-8")
    return root


def record(totals: dict, rows: list, **more) -> dict:
    return {"provider": "ahrefs", "scope": "www.example.com", "data_date": "2027-01-03",
            "method": "mcp", "row_limit_hit": False, "units_used": 100, "totals": totals,
            "rows": rows, **more}


def records() -> dict:
    return {
        "market_links": record(
            {"authority": 12, "linking_domains": 40, "backlinks": 300, "spam_domains": 20,
             "broken_inbound": 3, "link_gap": 2},
            [{"kind": "competitor", "host": RIVALS[0], "linking_domains": 900},
             {"kind": "competitor", "host": RIVALS[1], "linking_domains": 500},
             {"kind": "broken_inbound", "url": "https://www.example.com/gone", "links": 4},
             {"kind": "broken_inbound", "url": "https://www.example.com/removed", "links": 2},
             {"kind": "broken_inbound", "url": "https://www.example.com/fine", "links": 9},
             {"kind": "link_gap", "domain": "news.example", "authority": 50,
              "competitors": RIVALS},
             {"kind": "link_gap", "domain": "one.example", "competitors": RIVALS[:1]}]),
        "market_keywords": record(
            {"gap_keywords": 1},
            [{"kind": "gap", "keyword": "blue widgets", "volume": 900, "difficulty": 12,
              "competitors": RIVALS[:1]},
             {"kind": "top_page", "host": RIVALS[0], "url": "https://rival-one.example/guide"}],
            row_limit_hit=True),
        "market_ranks": record(
            {"tracked": 1},
            [{"kind": "tracked", "keyword": "widgets", "position": 8, "previous_position": 12}]),
        "market_ai": record(
            {"citations": 1},
            [{"kind": "assistant", "assistant": "chatgpt", "citations": 1},
             {"kind": "assistant", "assistant": "perplexity", "citations": 0},
             {"kind": "competitor", "host": RIVALS[0], "assistant": "perplexity",
              "citations": 7}]),
        "market_crawl": record({"reached": False, "http_status": 403, "pages_crawled": 0}, []),
    }


def run(project: Path, *argv: str) -> int:
    return main(["--cwd", str(project), *argv])


def ingest(project: Path, tmp_path: Path, capability: str, document) -> int:
    path = tmp_path / f"{capability}.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return run(project, "data", "ingest", capability, "--file", str(path), "--today", TODAY)


def ingest_all(project: Path, tmp_path: Path) -> None:
    for capability, document in records().items():
        assert ingest(project, tmp_path, capability, document) == 0


def stored(project: Path, capability: str):
    return runstore.load_reading(resolve(None, project).contract, TODAY, capability)


class Answer:
    def __init__(self, status):
        self.status = status


@pytest.fixture
def statuses(monkeypatch):
    table = {"/gone": 404, "/removed": 410, "/fine": 200}
    asked = []

    def get(url, view, **_):
        asked.append(url)
        status = table.get("/" + url.rsplit("/", 1)[1])
        if status is None:
            raise FetchError("no answer")
        return Answer(status), url

    monkeypatch.setattr(live, "get", get)
    return asked


def findings(found: dict) -> dict:
    out: dict = {}
    for row in found["findings"]:
        out.setdefault(row["id"], []).append(row)
    return out


def checked(project: Path) -> dict:
    return market.check(resolve(None, project), TODAY)


# -- contract ----------------------------------------------------------------

def test_contract_accepts_the_block_and_resolve_prints_it(project):
    resolved = resolve(None, project)
    assert resolved.warnings == []
    assert resolved.contract.market["competitors"] == RIVALS
    assert resolved.effective["market"]["units_per_month"] == 1000
    assert market.declared(resolved.contract) == CAPS


def test_contract_without_market_data_behaves_as_before(tmp_path):
    root = tmp_path / "old"
    shutil.copytree(PLUGIN / "fixtures" / "programmatic-recovery", root)
    resolved = resolve(None, without_decision(root))
    loaded = resolved.contract
    assert "market" not in resolved.effective
    assert loaded.market == {} and market.declared(loaded) == []
    assert not [e for e in weekly.reading_plan(loaded)[0] if e["capability"].startswith("market_")]


@pytest.mark.parametrize("extra", [
    '[market]\ncompetitors = ["https://rival-one.example/"]\n',
    '[market]\ncompetitors = ["a.example", "b.example", "c.example", "d.example", '
    '"e.example", "f.example"]\n',
    '[market]\ncompetitors = ["www.example.com"]\n',
    '[market]\ncompetitors = ["a.example", "a.example"]\n',
    '[market]\nunits_per_month = 0\n',
    '[sources.market_links]\naccess = "api"\n',
])
def test_contract_refuses_a_bad_market_block(project, extra):
    path = project / ".creo" / "seo.toml"
    base = (PLUGIN / "fixtures" / "programmatic-recovery" / ".creo" / "seo.toml").read_text()
    path.write_text(base + "\n" + extra)
    with pytest.raises(contract_module.ContractError):
        resolve(None, project)


# -- records -----------------------------------------------------------------

def test_ingest_stores_each_capability_as_an_estimate(project, tmp_path):
    ingest_all(project, tmp_path)
    for capability in CAPS:
        env = stored(project, capability)
        assert env["basis"] == "estimate" and env["summary"] == {}
        assert env["data_through"] == "2027-01-03" and env["units_used"] == 100
    assert stored(project, "market_keywords")["status"] == "partial"


@pytest.mark.parametrize("change", [
    {"scope": "other.example"},
    {"members": ["a name"]},
    {"totals": {"billing": 1}},
    {"rows": [{"kind": "competitor", "host": "stranger.example"}]},
    {"rows": [{"kind": "link_gap", "domain": "news.example",
               "competitors": ["stranger.example"]}]},
    {"rows": [{"kind": "broken_inbound", "url": "https://other.example/x"}]},
    {"rows": [{"kind": "linking_domain", "domain": "a.example", "owner_email": "x"}]},
    {"rows": [{"kind": "linking_domain", "domain": "someone@mail.example"}]},
    {"rows": [{"kind": "project", "name": "another"}]},
])
def test_ingest_refuses_and_stores_nothing(project, tmp_path, change):
    document = {**records()["market_links"], **change}
    assert ingest(project, tmp_path, "market_links", document) == 1
    assert stored(project, "market_links") is None


def test_ingest_refuses_a_competitor_page_outside_its_host(project, tmp_path):
    document = record({}, [{"kind": "top_page", "host": RIVALS[0],
                            "url": "https://stranger.example/page"}])
    assert ingest(project, tmp_path, "market_keywords", document) == 1


def test_ingest_refuses_an_undeclared_capability(project, tmp_path):
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace(
        '[sources.market_crawl]\nprovider = "ahrefs"\naccess = "mcp"',
        '[sources.market_crawl]\naccess = "none"'))
    assert ingest(project, tmp_path, "market_crawl", records()["market_crawl"]) == 1


def test_the_provider_names_the_recipe_and_the_engine_names_no_provider(project):
    loaded = resolve(None, project).contract
    assert sources.recipe_for(loaded, "market_links") == "reference/console-recipes/ahrefs.md"
    code = list((PLUGIN / "scripts").rglob("*.py")) + list((PLUGIN / "schemas").rglob("*.json"))
    assert not [p.name for p in code if "ahrefs" in p.read_text(encoding="utf-8").lower()]


# -- plan --------------------------------------------------------------------

def test_plan_orders_the_reads_and_counts_units(project, tmp_path, capsys):
    found = market.plan(resolve(None, project).contract, TODAY)
    assert [r["capability"] for r in found["reads"]] == CAPS
    assert found["units_used"] == 0 and found["units_left"] == 1000
    ingest_all(project, tmp_path)
    found = market.plan(resolve(None, project).contract, TODAY)
    assert found["units_used"] == 500 and found["units_left"] == 500
    assert not any(r["due"] for r in found["reads"])
    assert run(project, "market", "plan", "--today", TODAY) == 0


def test_plan_exits_1_when_the_cap_is_used_up(project, tmp_path, capsys):
    ingest(project, tmp_path, "market_links", records()["market_links"] | {"units_used": 1000})
    assert run(project, "market", "plan", "--today", TODAY) == 1
    assert "nothing left of the units cap" in capsys.readouterr().out
    assert run(project, "market", "plan", "--today", "2027-02-01") == 0


def test_market_commands_are_unavailable_without_a_capability():
    fixture = PLUGIN / "fixtures" / "programmatic-recovery"
    assert run(fixture, "market", "plan", "--today", TODAY) == 3


# -- check -------------------------------------------------------------------

def test_checks_and_lists(project, tmp_path, statuses):
    ingest_all(project, tmp_path)
    found = checked(project)
    rows = findings(found)
    assert {r["catalog_id"] for r in found["findings"] if r["level"] == "warn"} == {
        "TRU-02", "TRU-03", "TRU-05", "GEO-06", "CRW-09"}
    assert {r["catalog_id"] for r in found["findings"] if r["level"] == "fail"} == {"TRU-04"}
    assert [r["evidence"].rsplit("/", 1)[1] for r in rows["market_broken_inbound"]] == [
        "gone", "removed"]
    assert sum(url.rsplit("/", 1)[1] in ("gone", "removed", "fine") for url in statuses) == 3
    assert "perplexity" in rows["market_ai_citations"][0]["message"]
    assert rows["market_tracked"][0]["state"] == "not_read"
    assert "market_tracked" not in found["checks_run"]
    for name in ("market_link_gap", "market_crawler", "market_spam_domains"):
        assert rows[name][0]["owner_action"] is True
    for name, path in found["lists"].items():
        assert json.loads(Path(path).read_text())["basis"] == "estimate", name
    gap = json.loads(Path(found["lists"]["link_gap"]).read_text())["rows"]
    assert [r["domain"] for r in gap] == ["news.example"]


def test_a_target_that_cannot_be_fetched_is_not_read(project, tmp_path, statuses):
    ingest(project, tmp_path, "market_links", record(
        {}, [{"kind": "broken_inbound", "url": "https://www.example.com/silent"}]))
    found = checked(project)
    assert findings(found)["market_broken_inbound"][0]["state"] == "not_read"
    assert "market_broken_inbound" not in found["checks_run"]


def test_at_most_fifty_targets_are_fetched(project, tmp_path, statuses):
    rows = [{"kind": "broken_inbound", "url": f"https://www.example.com/x{i}/fine"}
            for i in range(60)]
    ingest(project, tmp_path, "market_links", record({}, rows))
    found = checked(project)
    assert sum(url.endswith("/fine") for url in statuses) == market.FETCH_CAP
    assert any("not checked" in note for note in found["notes"])


def test_missing_readings_are_not_read_never_a_pass(project):
    found = checked(project)
    assert found["checks_run"] == [] and found["lists"] == {}
    assert {r["state"] for r in found["findings"]} == {"not_read"}
    assert len(found["findings"]) == len(market.CHECKS) - 1  # no set-up item without usage


def test_tracked_searches_of_the_plan(project, tmp_path, statuses):
    plan = resolve(None, project).contract.role_path("plan")
    plan.write_text(plan.read_text() + "\n## Target searches\n\n- widgets\n- red widgets\n")
    ingest_all(project, tmp_path)
    message = findings(checked(project))["market_tracked"][0]["message"]
    assert "not tracked: red widgets" in message and "not tracked: widgets" not in message


def test_console_and_service_link_counts_side_by_side(project, tmp_path, statuses):
    ingest(project, tmp_path, "market_links", record({"linking_domains": 4000}, []))
    loaded = resolve(None, project).contract
    from creo_seo import collectors
    runstore.save_reading(loaded, TODAY, "links", collectors.reading(
        "links", [], source="console export", access="browser",
        summary={"linking_domains": {"value": 100, "state": "measured"}}), replace=True)
    found = checked(project)
    assert found["link_counts"] == {"console": 100, "service_estimate": 4000}
    assert any("console reports 100" in note for note in found["notes"])
    assert not [r for r in found["findings"] if "console" in r["message"]]


# -- report ------------------------------------------------------------------

def test_report_labels_estimates_dates_and_partial_rows(project, tmp_path, capsys):
    ingest_all(project, tmp_path)
    capsys.readouterr()
    assert run(project, "market", "report", "--today", TODAY) == 0
    out = capsys.readouterr().out
    assert "not the site's traffic" in out
    assert "blue widgets: volume 900, difficulty 12 [estimate, data 2027-01-03, partial]" in out
    assert "units used this month: 500 (summed from stored readings), project cap 1000" in out
    numbered = [line for line in out.splitlines() if line.startswith("  ")]
    assert numbered and all("estimate, data 2027-01-03" in line for line in numbered)


# -- isolation ---------------------------------------------------------------

def test_no_market_reading_reaches_a_verdict_a_gate_the_record_or_an_alarm(
        project, tmp_path, statuses):
    ingest_all(project, tmp_path)
    checked(project)
    loaded = resolve(None, project).contract
    assert not [n for n in runstore.list_readings(loaded, TODAY)
                if n.startswith("market_") and runstore.load_reading(loaded, TODAY, n)["summary"]]
    row = run_record.build_row(loaded, TODAY, resolve(None, project))
    assert "market" not in json.dumps(row, default=str)
    assert not [r for r in loss._check_findings(loaded, TODAY)
                if "market" in json.dumps(r, default=str)]
    for name in ("alarms.py", "verdict.py", "geo/panel.py", "run_record.py", "weekly.py"):
        text = (PLUGIN / "scripts" / "creo_seo" / name).read_text(encoding="utf-8")
        assert "market_uses" not in text and "market_joined" not in text, name


def test_weekly_reads_only_what_changes_weekly(project):
    entries = weekly.reading_plan(resolve(None, project).contract)[0]
    found = {e["capability"]: e for e in entries if e["capability"].startswith("market_")}
    assert sorted(found) == sorted(market.WEEKLY)
    assert "market_keywords" not in found
    assert all("estimates" in e["use"] for e in found.values())


# -- baseline and action plan ------------------------------------------------

def test_baseline_step_only_when_declared(project):
    names = [s.name for s in baseline.STEPS]
    assert names.index("offsite") < names.index("market") < names.index("edge")
    step = baseline.STEPS[names.index("market")]
    assert list(step.needs) == [*CAPS, "market_serp"]
    assert baseline._step_of_file("market.json", "market_link_gap") == "market"


def test_baseline_without_market_data_marks_the_step_not_read(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    for name, extra, expected in (("plain", "", "not_read"), ("full", contract_text(), "pending"),
                                  ("none", '\n[sources.market_links]\naccess = "none"\n',
                                   "not_read")):
        root = tmp_path / name
        shutil.copytree(PLUGIN / "fixtures" / "programmatic-recovery", root)
        if name == "full":
            without_decision(root)
        with (root / ".creo" / "seo.toml").open("a") as handle:
            handle.write(extra)
        capsys.readouterr()
        assert run(root, "--json", "baseline", "start", "--today", TODAY) == 0
        state = json.loads((runstore.run_dir(resolve(None, root).contract, TODAY)
                            / "baseline.json").read_text())
        steps = state["steps"]
        step = steps["market"] if isinstance(steps, dict) else \
            next(s for s in steps if s["name"] == "market")
        assert step["status"] == expected, name


def test_outreach_and_the_crawler_are_owner_items_and_a_redirect_is_code(
        project, tmp_path, statuses):
    ingest_all(project, tmp_path)
    checked(project)
    assert run(project, "baseline", "start", "--today", TODAY) == 0
    assert run(project, "baseline", "collect", "--today", TODAY) in (0, 1)
    assert run(project, "actionplan", "propose", "--today", TODAY) in (0, 1)
    loaded = resolve(None, project).contract
    register = runstore.load_json(loaded, TODAY, "lists/findings.json")
    kinds = {f["catalog_id"]: (f["kind"], f.get("owner_action", False))
             for f in register["findings"] if f["step"] == "market"}
    assert kinds["TRU-04"] == ("code", False)
    assert kinds["TRU-05"] == ("offsite", True) and kinds["CRW-09"] == ("edge", True)
    owner = [i for i in actionplan.items(loaded).values() if i.get("owner_action")]
    text = json.dumps(owner)
    assert "Sites link to competitors" in text and "crawler cannot reach" in text


# -- the service's account ---------------------------------------------------

MARKET_ACTIONS = ["market.project.create", "market.keywords.track",
                  "market.competitors.set", "market.crawl.schedule"]


@pytest.mark.parametrize("action", MARKET_ACTIONS)
def test_account_actions_ask_first(project, action):
    target = "www.example.com max_pages=500 speed=1"
    assert approvals.decide(resolve(None, project), action, target, today=TODAY).code == 4


def test_a_crawl_schedule_names_its_limits(project):
    decision = approvals.decide(resolve(None, project), "market.crawl.schedule",
                                "www.example.com", today=TODAY)
    assert decision.code == 1 and "page cap" in decision.reason


@pytest.mark.parametrize("action", MARKET_ACTIONS)
def test_the_read_only_start_refuses_them(project, action):
    path = project / ".creo" / "seo.toml"
    text = path.read_text()
    if "[policy]" in text:
        text = text.replace("[policy]\n", "[policy]\nread_only_until_plan = true\n")
    else:
        text += "\n[policy]\nread_only_until_plan = true\n"
    path.write_text(text)
    decision = approvals.decide_with_session(
        resolve(None, project), action, "www.example.com max_pages=500 speed=1", today=TODAY,
        owner_said="yes")
    assert decision.code == 1


# -- routines, usage and set-up ----------------------------------------------

def usage_record(**more) -> dict:
    return {"provider": "ahrefs", "data_date": "2027-01-04", "method": "mcp",
            "units_used": 700, **more}


def steps_of(project, routine):
    found = market.plan(resolve(None, project).contract, TODAY, routine)
    return [s["step"] for s in found["steps"]], [r["capability"] for r in found["reads"]]


def unmetered(project, capability):
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace(f"[sources.{capability}]\n",
                                             f"[sources.{capability}]\nmetered = false\n"))


def test_each_routine_has_its_reads(project, capsys):
    steps, reads = steps_of(project, "baseline")
    console = ["console_queries", "console_daily"]
    names = [s[0] for s in market.STEPS if s[0] != "competing_sites"]
    assert steps == names[:-1] + console + names[-1:] and reads == CAPS
    steps, reads = steps_of(project, "weekly")
    assert "market_keywords" not in reads and "competitor_linking" not in steps
    assert steps[0] == "usage" and steps[-1] == "usage_again" and "crawl" in steps
    assert steps_of(project, "daily") == ([], [])
    assert run(project, "market", "plan", "--routine", "daily", "--today", TODAY) == 0
    assert capsys.readouterr().out.strip().count("\n") == 0
    unmetered(project, "market_ranks")
    assert steps_of(project, "daily") == (["usage", "tracked", "usage_again"], ["market_ranks"])


def test_usage_reading_takes_precedence_over_the_sum(project, tmp_path):
    ingest(project, tmp_path, "market_links", records()["market_links"])
    contract = resolve(None, project).contract
    assert market.units(contract, TODAY)["units_source"] == "summed from stored readings"
    assert ingest(project, tmp_path, "market_usage", usage_record(units_limit=900)) == 0
    found = market.units(contract, TODAY)
    assert (found["units_used"], found["units_left"]) == (700, 200)
    assert "usage reading" in found["units_source"]
    assert ingest(project, tmp_path, "market_usage", usage_record(units_used=800)) == 0
    assert market.units(contract, TODAY)["units_used"] == 800
    assert market.units_used(contract, TODAY) == 100  # the usage record costs nothing


@pytest.mark.parametrize("change", [{"members": 3}, {"billing": "x"},
                                    {"reset_date": "soon"}, {"provider": "a@b.example"}])
def test_usage_refuses_account_details(project, tmp_path, change):
    assert ingest(project, tmp_path, "market_usage", usage_record(**change)) == 1
    assert stored(project, "market_usage") is None


def test_ai_checks_and_hints_from_usage(project, tmp_path, capsys):
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace("[market]\n",
                                             "[market]\nai_checks_per_month = 100\n"))
    ingest(project, tmp_path, "market_usage", usage_record(
        ai_checks_used=40, ai_checks_limit=150, project_exists=False))
    found = market.plan(resolve(None, project).contract, TODAY)
    assert found["ai_checks"]["left"] == 60
    assert found["hints"] == ["no project for the site in the service yet"]
    not_read = {s["step"]: s["not_read"] for s in found["steps"] if s["not_read"]}
    assert not_read == dict.fromkeys(("tracked", "crawl", "console_queries", "console_daily"),
                                     market.NO_PROJECT)
    assert found["setup"] == "reference/console-recipes/ahrefs-setup.md"
    capsys.readouterr()
    run(project, "market", "plan", "--today", TODAY)
    assert "set-up still open" in capsys.readouterr().out


@pytest.mark.parametrize("more, hint", [
    ({"project_exists": True, "ownership_verified": False}, "not verified"),
    ({"project_exists": True}, "crawl never ran"),
])
def test_hints_name_the_open_step(project, tmp_path, more, hint):
    ingest(project, tmp_path, "market_usage", usage_record(**more))
    assert hint in " ".join(market.hints(resolve(None, project).contract, TODAY))


def test_no_project_adds_one_set_up_item(project, tmp_path, statuses):
    ingest(project, tmp_path, "market_usage", usage_record(project_exists=False))
    found = checked(project)
    assert findings(found)["market_crawler"][0]["state"] == "not_read"
    assert market.NO_PROJECT in findings(found)["market_crawler"][0]["message"]
    for step in (["baseline", "start"], ["baseline", "collect"], ["actionplan", "propose"]):
        run(project, *step, "--today", TODAY)
    items = [i for i in actionplan.items(resolve(None, project).contract).values()
             if "set up the market data service" in i["title"]]
    assert len(items) == 1 and items[0]["kind"] == "harness" and items[0]["owner_action"]


# -- gaps the engine computes ------------------------------------------------

def linking(domain, host=None, **more):
    return {"kind": "linking_domain", "domain": domain, **({"host": host} if host else {}),
            **more}


def ranked(keyword, host=None, **more):
    return {"kind": "ranked", "keyword": keyword, **({"host": host} if host else {}), **more}


def test_the_link_gap_and_keyword_gap_are_computed(project, tmp_path, statuses):
    ingest(project, tmp_path, "market_links", record({}, [
        linking("mine.example", spam=True), linking("shared.example", spam=False),
        *[linking(d, host) for host in RIVALS
          for d in ("shared.example", "news.example")],
        linking("one.example", RIVALS[0])]))
    ingest(project, tmp_path, "market_keywords", record({}, [
        ranked("widgets"), ranked("Widgets", RIVALS[0]),
        ranked("blue widgets", RIVALS[0], volume=50,
               url="https://rival-one.example/parts/blue"),
        {"kind": "top_page", "host": RIVALS[0], "visits_estimate": 30,
         "url": "https://rival-one.example/company"}]))
    found = checked(project)
    gap = json.loads(Path(found["lists"]["link_gap"]).read_text())["rows"]
    assert [r["domain"] for r in gap] == ["news.example"]
    words = json.loads(Path(found["lists"]["keyword_gap"]).read_text())["rows"]
    assert [r["keyword"] for r in words] == ["blue widgets"]
    assert "1 of 2 linking domains" in findings(found)["market_spam_domains"][0]["message"]
    report = "\n".join(market.report(resolve(None, project).contract, TODAY)[1])
    assert "unmatched: 1 top page(s), visits 30" in report


def test_a_ready_made_list_wins(project, tmp_path, statuses):
    ingest(project, tmp_path, "market_links", record({}, [
        linking("mine.example"), *[linking("news.example", h) for h in RIVALS],
        {"kind": "link_gap", "domain": "ready.example", "competitors": RIVALS}]))
    gap = json.loads(Path(checked(project)["lists"]["link_gap"]).read_text())["rows"]
    assert [r["domain"] for r in gap] == ["ready.example"]


def test_without_the_own_list_the_gap_is_not_read(project, tmp_path, statuses):
    ingest(project, tmp_path, "market_links", record(
        {}, [linking("news.example", h) for h in RIVALS]))
    found = checked(project)
    assert findings(found)["market_link_gap"][0]["state"] == "not_read"
    assert "link_gap" not in found["lists"]


def test_lists_are_cut_to_the_row_cap(project, tmp_path):
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace("[market]\n", "[market]\nrows_per_list = 2\n"))
    ingest(project, tmp_path, "market_links", record(
        {}, [linking(f"d{i}.example") for i in range(5)]
        + [linking(f"e{i}.example", RIVALS[0]) for i in range(2)]))
    env = stored(project, "market_links")
    assert len(env["rows"]) == 4 and env["row_limit_hit"] and env["status"] == "partial"


# -- command access ----------------------------------------------------------

def adapter(project, payload: dict) -> None:
    (project / "market.py").write_text(f"print({json.dumps(json.dumps(payload))})")
    path = project / ".creo" / "seo.toml"
    text = path.read_text().replace('[sources.market_links]\nprovider = "ahrefs"\naccess = "mcp"',
                                    '[sources.market_links]\naccess = "command"')
    line = f'market_links = "{sys.executable} market.py"\n'
    text = text.replace("[adapters]\n", "[adapters]\n" + line) if "[adapters]" in text \
        else text + "\n[adapters]\n" + line
    path.write_text(text)


def envelope_of(**more) -> dict:
    from creo_seo import envelope
    env = envelope.make("market_links", [{"kind": "competitor", "host": RIVALS[0]}],
                        source="script", access="command", data_through="2027-01-03")
    env.update(provider="ahrefs", scope="www.example.com", row_limit_hit=False,
               totals={"linking_domains": 4}, **more)
    return env


def test_command_access_reads_through_the_adapter(project):
    adapter(project, envelope_of())
    assert run(project, "data", "pull", "market_links", "--today", TODAY) == 0
    env = stored(project, "market_links")
    assert env["basis"] == "estimate" and env["totals"] == {"linking_domains": 4}
    entry = [e for e in weekly.reading_plan(resolve(None, project).contract)[0]
             if e["capability"] == "market_links"][0]
    assert entry["how"] == "adapter"


@pytest.mark.parametrize("change", [{"members": 2}, {"scope": "other.example"}])
def test_command_output_is_refused_like_a_record(project, change):
    adapter(project, {**envelope_of(), **change})
    assert run(project, "data", "pull", "market_links", "--today", TODAY) == 1
    assert stored(project, "market_links") is None


def test_command_access_needs_the_adapter(project):
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace('access = "mcp"', 'access = "command"'))
    with pytest.raises(contract_module.ContractError):
        resolve(None, project)


# -- what the other commands show --------------------------------------------

def full(project, tmp_path):
    ingest_all(project, tmp_path)
    checked(project)


def test_audit_and_geo_show_the_market_lines(project, tmp_path, statuses, capsys):
    full(project, tmp_path)
    contract = resolve(None, project).contract
    lines = "\n".join(market.audit_lines(contract, TODAY))
    assert "keyword gap searches" in lines and "estimate" in lines
    geo_text = "\n".join(market.geo_lines(contract, TODAY))
    assert "not the prompt panel" in geo_text and "chatgpt: this site 1" in geo_text
    capsys.readouterr()
    run(project, "geo", "report", "--today", TODAY)
    assert "Third-party index" in capsys.readouterr().out


def test_crawl_issues_about_ai_access_are_listed(project, tmp_path):
    ingest(project, tmp_path, "market_crawl", record(
        {}, [{"kind": "issue", "type": "Page blocked to AI crawlers", "count": 3},
             {"kind": "issue", "type": "Missing title", "count": 9}]))
    text = "\n".join(market.geo_lines(resolve(None, project).contract, TODAY))
    assert "blocked to AI crawlers, 3" in text and "Missing title" not in text


def test_dead_targets_and_the_gap_show_under_their_family(project):
    contract = resolve(None, project).contract
    runstore.save_json(contract, TODAY, market.LISTS["broken_inbound"], {"rows": [
        {"url": "https://www.example.com/parts/gone/", "confirmed": True},
        {"url": "https://www.example.com/brands/gone/", "confirmed": False}]})
    runstore.save_json(contract, TODAY, market.LISTS["keyword_gap"], {
        "data_date": "2027-01-03", "rows": [{"family": "parts"}, {"family": None}]})
    text = "\n".join(market.audit_lines(contract, TODAY, "parts"))
    assert "/parts/gone/" in text and "brands" not in text and "1 of 2 keyword gap" in text
    assert "/brands/gone/" not in "\n".join(market.audit_lines(contract, TODAY))


def test_a_refused_tool_crawler_names_the_confirming_check(project, tmp_path):
    contract = resolve(None, project).contract
    runstore.save_json(contract, TODAY, "checks/geo-access.json", {"rows": [
        {"agent": "AhrefsSiteAudit", "class": "seo_tool", "robots_allowed": False,
         "answer": "ok"}]})
    found = findings(checked(project))["market_crawler"][0]
    assert "checks/geo-access.json" in found["message"] and found["owner_action"]


def test_ops_due_asks_for_a_weekly_refresh(project, tmp_path):
    from creo_seo import ops
    routines = lambda day: [d["routine"] for d in ops.due(resolve(None, project), day)["due"]]
    assert "market" in routines(TODAY)
    ingest_all(project, tmp_path)
    assert "market" not in routines(TODAY)
    assert "market" in routines("2027-01-11")


def test_daily_start_shows_units_and_reads_nothing(project, capsys):
    assert run(project, "daily", "start", "--today", TODAY) == 0
    assert "market data units used this month: 0" in capsys.readouterr().out
    assert runstore.list_readings(resolve(None, project).contract, TODAY) == {}


def test_the_board_column(project, tmp_path):
    contract = resolve(None, project).contract
    assert market.board_cell(contract, TODAY) == "not read"
    ingest_all(project, tmp_path)
    assert market.board_cell(contract, TODAY) == "40 (estimate, 2027-01-03)"
    plain = resolve(None, PLUGIN / "fixtures" / "programmatic-recovery").contract
    assert market.board_cell(plain, TODAY) == ""


# -- the two added actions, the floor and the set-up file --------------------

@pytest.mark.parametrize("action", ["market.ai_report.create", "market.ai_prompts.set"])
def test_ai_visibility_actions_ask_and_wait_for_the_read_only_start(project, action):
    assert approvals.decide(resolve(None, project), action, "brand", today=TODAY).code == 4
    path = project / ".creo" / "seo.toml"
    text = path.read_text()
    text = text.replace("[policy]\n", "[policy]\nread_only_until_plan = true\n") \
        if "[policy]\n" in text else text + "\n[policy]\nread_only_until_plan = true\n"
    path.write_text(text)
    assert approvals.decide(resolve(None, project), action, "brand", today=TODAY).code == 1


def test_deleting_in_the_service_is_on_the_floor(project):
    assert "never deletes" in approvals.FLOOR["floor.market_delete"]
    assert "market data service" in (PLUGIN / "reference" / "never-list.md").read_text()


def test_every_set_up_step_says_who_where_stage_approval_and_check():
    text = (PLUGIN / "reference" / "console-recipes" / "ahrefs-setup.md").read_text()
    steps = re.split(r"^### Step (\d+)\.", text, flags=re.M)[1:]
    numbers = [int(n) for n in steps[::2]]
    assert numbers == list(range(1, len(numbers) + 1)) and len(numbers) >= 13
    table = text.split("## Summary")[1]
    for number, body in zip(numbers, steps[1::2]):
        body = body.split("\n## ")[0]
        assert re.search(r"- Who: [^.]+\. Where: [^.]+\. Stage: [1-7]\.\s+Approval:", body), number
        assert "- Check:" in body, number
        assert re.search(rf"^\| {number} [^|]+\|[^|]+\| [1-7] \|$", table, re.M), number
