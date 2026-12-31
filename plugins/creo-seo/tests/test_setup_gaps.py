"""Setup states that look fine and are not: doctor, the baseline and ops say so."""

from __future__ import annotations

import json
from datetime import date

import pytest

from conftest import PLUGIN_ROOT, run_cli
from creo_seo import cron, ops, rolestate, setup_gaps
from creo_seo import contract as contract_module
from creo_seo.resolver import resolve

DAY = "2027-01-04"
CADENCE = {"daily": True, "weekly_day": "mon"}
HEADER_ONLY = "docs/seo/runs/weekly.csv"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    return {"CREO_SEO_HOME": str(tmp_path / "engine-home")}


@pytest.fixture
def root(copy_fixture):
    return copy_fixture("prelaunch")


def cli(root, env, *args, code=(0,)):
    got, out, err = run_cli(["--cwd", str(root), *args], env=env)
    assert got in code, f"{args} -> {got}\n{out}{err}"
    return out


def load(root):
    return contract_module.load(root / ".creo/seo.toml")[0]


def put(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def append(root, text):
    path = root / ".creo/seo.toml"
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def checks(root, env):
    found = json.loads(cli(root, env, "--json", "doctor"))
    assert found["failed"] == 0, found
    return {c["id"]: c for c in found["checks"]}


class Fake:
    def __init__(self, text):
        self.schedule = {} if text is None else {"cron": text}


@pytest.mark.parametrize("text", ["0 9 * * *", "*/5 0-23/2 * * 0-6", "0 9 1-31 * *",
                                  "0 9 * * sun-sat/1,0", "0 9 15 * 0-7", "0 9 * jan-dec *"])
def test_crons_that_fire_every_day(text):
    assert cron.parse(text).every_day
    assert setup_gaps.schedule(Fake(text), CADENCE) == []


@pytest.mark.parametrize("text, days", [
    ("0 9 * * 1", "Monday"), ("0 9 * * MON,wed", "Monday, Wednesday"),
    ("0 9 * * 1-5", "Monday, Tuesday, Wednesday, Thursday, Friday"),
    ("0 9 1 * *", "day(s) 1 of the month"), ("0 9 * 6 *", "every day in month(s) 6")])
def test_crons_that_do_not(text, days):
    name, message = setup_gaps.schedule(Fake(text), CADENCE)[0]
    assert name == "schedule.cron" and f"runs only on {days}:" in message


def test_weekly_day_outside_the_cron_and_what_cannot_be_read():
    off = {"daily": False, "weekly_day": "sun"}
    assert [n for n, _ in setup_gaps.schedule(Fake("0 9 * * 1"), off)] == ["schedule.weekly_day"]
    assert setup_gaps.schedule(Fake("0 9 * * 7"), off) == []       # 7 is Sunday
    for text in ("@daily", "0 9 * *", "0 9 * * funday", "61 9 * * *", "0 9 * * 5-1", "0 9 * * */0"):
        found = setup_gaps.schedule(Fake(text), CADENCE)
        assert len(found) == 1 and "not read" in found[0][1], text
    assert setup_gaps.schedule(Fake(None), CADENCE) == []


def test_modules_and_their_sources(root):
    assert [n for n, _ in setup_gaps.modules(load(root))] == ["modules.programmatic.url_inspection"]
    contract = load(root)
    contract.modules = frozenset({"edge"})
    assert [n for n, _ in setup_gaps.modules(contract)] == ["modules.edge.edge_config"]
    contract.data["sources"] = {"edge_config": {"access": "export"},
                                "ai_panel": {"access": "browser"}}
    assert [n for n, _ in setup_gaps.modules(contract)] == ["modules.ai_panel.prompt_panel"]
    contract.data["paths"]["prompt_panel"] = "docs/seo/prompts.toml"
    assert setup_gaps.modules(contract) == []
    del contract.data["sources"]["ai_panel"]
    assert [n for n, _ in setup_gaps.modules(contract)] == ["modules.prompt_panel.ai_panel"]


def test_baseline_says_before_any_work_what_it_will_not_read(root, env):
    listed = checks(root, env)["baseline.steps"]
    assert listed["status"] == "info"
    line = next(x for x in listed["detail"] if x.startswith("edge:"))
    assert "declare sources.edge_config" in line
    assert "declare sources.edge_config" in cli(root, env, "baseline", "start", "--today", DAY)
    state = json.loads((root / f"docs/seo/runs/{DAY}/baseline.json").read_text())
    state["finished_at"] = "2027-01-04T10:00:00Z"
    put(root, f"docs/seo/runs/{DAY}/baseline.json", json.dumps(state))
    assert "baseline.steps" not in checks(root, env)


def test_unattended_sentence_in_doctor_and_under_the_routine_table(root, env):
    append(root, '\n[sources.bing_performance]\naccess = "browser"\n')
    assert "schedule.unattended" not in checks(root, env)     # no schedule declared
    cli(root, env, "ops", "render")
    assert "signed-in browser" not in (root / "docs/seo/PLAN.md").read_text()
    append(root, '\n[schedule]\nrunner = "desktop"\ncron = "0 9 * * *"\n')
    found = checks(root, env)["schedule.unattended"]
    assert found["status"] == "info" and "bing_performance" in found["message"]
    cli(root, env, "ops", "render")
    assert found["message"] + "." in (root / "docs/seo/PLAN.md").read_text()
    assert "signed-in browser" in ops.block(resolve(None, root), DAY)


def test_history_the_engine_files_do_not_hold(root):
    contract = load(root)
    put(root, "docs/seo/runs/old.csv", "Week,clicks\n2026-10-05,3\n2026-10-12,4\n,\n")
    assert setup_gaps.run_history(contract) == []            # the record has its own rows
    header = (root / HEADER_ONLY).read_text().splitlines()[0]
    put(root, HEADER_ONLY, header + "\n")
    [(name, message, path)] = setup_gaps.run_history(contract)
    assert name == "run.history" and path == "docs/seo/runs/old.csv"
    assert "holds 2 dated row(s)" in message and "by hand" in message
    put(root, "docs/seo/runs/old.csv", "name,clicks\na,3\n")
    assert setup_gaps.run_history(contract) == []
    (root / "docs/seo/runs/old.csv").write_bytes(b"\xff\xfe\x00date")
    assert "not read" in setup_gaps.run_history(contract)[0][1]

    assert setup_gaps.changes_history(contract) == []        # the ledger has a change
    put(root, "docs/seo/ledgers/changes.jsonl", "")
    assert setup_gaps.changes_history(contract)[0][0] == "changes.history"
    template = (PLUGIN_ROOT / "templates/HISTORY.md").read_text()
    put(root, "docs/seo/HISTORY.md", template.replace("{{DATE}}", DAY))
    assert rolestate.state(contract, "history") == "template"
    assert setup_gaps.changes_history(contract) == []
    assert "history" not in rolestate.empty(contract)        # normal on a new project


def test_prompt_list_the_contract_does_not_map(root):
    contract = load(root)
    assert setup_gaps.unmapped_prompts(contract) == []
    put(root, "docs/seo/runs/ai-visibility.md", "q\n")
    put(root, "docs/seo/prompts.txt", "q\n")
    put(root, "docs/seo/panel.csv", "q\n")
    assert setup_gaps.unmapped_prompts(contract) == ["docs/seo/prompts.txt",
                                                     "docs/seo/runs/ai-visibility.md"]
    contract.data["paths"]["prompt_panel"] = "docs/seo/prompts.txt"
    assert setup_gaps.unmapped_prompts(contract) == []


def test_pause_message():
    class Paused:
        schedule = {"paused_date": "2027-01-01", "paused_reason": "until step B5"}

    message = setup_gaps.pause_message(Paused(), date(2027, 1, 4))
    assert message.startswith("paused since 2027-01-01 (3 days): until step B5")
    assert "a step or document that the engine cannot check" in message
    for reason in ("until Phase 2", "wait for B5"):
        Paused.schedule["paused_reason"] = reason
        assert "cannot check" in setup_gaps.pause_message(Paused(), date(2027, 1, 4))
    Paused.schedule["paused_reason"] = "the project's own weekly run is still in charge"
    assert "cannot check" not in setup_gaps.pause_message(Paused(), date(2027, 1, 4))


GAPS = ("schedule.cron", "modules.edge.edge_config", "schedule.unattended", "run.history",
        "changes.history", "prompts.unmapped")


def test_the_whole_unhappy_case_and_its_mirror(copy_fixture, env):
    clean = checks(copy_fixture("prelaunch"), env)
    assert not set(GAPS) & set(clean) and clean["run.pause"]["status"] == "ok"

    root = copy_fixture("prelaunch")
    path = root / ".creo/seo.toml"
    path.write_text(path.read_text().replace('modules = [', 'modules = ["edge", ', 1))
    append(root, '\n[sources.search_performance]\naccess = "browser"\n'
                 '\n[sources.bing_performance]\naccess = "browser"\n'
                 '\n[schedule]\nrunner = "desktop"\ncron = "0 9 * * 1"\npaused = true\n'
                 'paused_reason = "until step B5"\npaused_date = 2026-12-01\n')
    header = (root / HEADER_ONLY).read_text().splitlines()[0]
    put(root, HEADER_ONLY, header + "\n")
    put(root, "docs/seo/runs/rank-history.csv", "date,position\n2026-11-02,7\n")
    put(root, "docs/seo/ledgers/changes.jsonl", "")
    put(root, "docs/seo/prompt-list.md", "what helps a gardener?\n")

    found = checks(root, env)
    assert set(GAPS) <= set(found)
    assert "runs only on Monday" in found["schedule.cron"]["message"]
    assert "edge step is not read" in found["modules.edge.edge_config"]["message"]
    assert "search_performance, bing_performance" in found["schedule.unattended"]["message"]
    assert "rank-history.csv holds 1 dated row(s)" in found["run.history"]["message"]
    assert "before the first weekly gate" in found["changes.history"]["message"]
    assert "docs/seo/prompt-list.md" in found["prompts.unmapped"]["message"]
    assert " days): until step B5" in found["run.pause"]["message"]
    assert "cannot check" in found["run.pause"]["message"]

    cli(root, env, "baseline", "start", "--today", DAY)
    cli(root, env, "baseline", "collect", "--today", DAY)
    register = json.loads((root / f"docs/seo/runs/{DAY}/lists/findings.json").read_text())
    history = [f for f in register["findings"] if f["step"] == "contract"
               and ("rank-history" in f["message"] or f["message"].startswith("the history"))]
    assert [(f["kind"], f["level"]) for f in history] == [("harness", "warn")] * 2
