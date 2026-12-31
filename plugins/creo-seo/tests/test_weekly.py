"""The weekly commands end to end on copies of the fixtures."""

from __future__ import annotations

import json

import pytest

from creo_seo import envelope, resolver, run_record, runstore
from conftest import run_cli

pytest.importorskip("creo_seo.verdict")
pytest.importorskip("creo_seo.ledgers")

DATE = "2027-01-04"


@pytest.fixture
def project(copy_fixture, tmp_path, monkeypatch):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    return copy_fixture("programmatic-recovery")


def weekly(project, *args, today=DATE):
    return run_cli(["weekly", *args, "--today", today], cwd=project)


def as_json(project, *args, today=DATE):
    code, out, err = weekly(project, *args, "--json", today=today)
    assert out, err
    return code, json.loads(out)


def contract_of(project):
    return resolver.resolve(cwd=project).contract


def save(project, capability, values, rows=None, variant=None):
    summary = {k: {"value": v, "state": "measured"} for k, v in values.items()}
    env = envelope.make(capability, rows or [], source="test", access="browser",
                        summary=summary, data_through="2027-01-01")
    runstore.save_reading(contract_of(project), DATE, capability, env, variant)


def save_all(project, **changes):
    values = {
        "search_performance": {"google_clicks_7d": 84, "google_impressions_7d": 2640},
        "index_totals": {"google_indexed": 780, "google_manual_actions": 0,
                         "google_security_issues": 0},
        "bing_performance": {"bing_clicks_7d": 14, "bing_impressions_7d": 250,
                             "bing_indexed": 640},
        "outcomes": {"sessions_ai_7d": 41, "sessions_organic_7d": 96, "conversions_7d": 5,
                     "conversions_ai_7d": 3, "conversions_organic_7d": 2},
        "family_counts": {"listed.parts": 1200, "listed.categories": 40, "listed.brands": 25,
                          "listed.guides": 12},
    }
    for capability, found in values.items():
        save(project, capability, {**found, **changes.get(capability, {})})
    save(project, "live_check", {}, [{"check": "home", "status": "pass"}])


def rows_of(project):
    return run_record.read(contract_of(project).role_path("run_record"))


def test_start_plans_the_run(project):
    code, plan = as_json(project, "start")
    assert code == 0
    assert plan["run_state"] == "full" and not plan["repeat"] and plan["late_by_days"] is None
    assert plan["previous_run"] == "2026-12-28" and plan["due"] == []
    how = {e["capability"]: e["how"] for e in plan["readings"]}
    assert how["search_performance"] == "agent" and how["outcomes"] == "adapter"
    assert how["family_counts"] == "adapter" and how["live_check"] == "adapter"
    uses = {e["capability"]: e["use"] for e in plan["readings"]}
    assert uses["live_check"] == "creo_seo.py weekly adapters"
    assert "crawler_logs" in plan["not_declared"]
    assert contract_of(project).root.joinpath("docs/seo/runs", DATE, "plan.json").is_file()


def test_an_export_source_is_read_by_the_workflow_and_ingested(project):
    _, plan = as_json(project, "start")
    entry = {e["capability"]: e for e in plan["readings"]}["edge_config"]
    assert entry["how"] == "agent" and "data ingest edge_config" in entry["use"]


def test_start_reports_late_repeat_and_due(project):
    _, plan = as_json(project, "start", today="2027-01-18")
    assert plan["late_by_days"] == 14
    assert [c["id"] for c in plan["due"]] == ["CH-002"]
    _, plan = as_json(project, "start", today="2026-12-28")
    assert plan["repeat"] is True


def test_start_stops_when_doctor_fails(project):
    (project / "docs/seo/PLAN.md").unlink()
    code, out, err = weekly(project, "start")
    assert code == 1 and "paths.plan" in out
    assert not (project / "docs/seo/runs" / DATE).exists()


def test_whole_run(project):
    assert weekly(project, "start")[0] == 0
    save_all(project)
    code, answer = as_json(project, "gate")
    assert code == 0, answer
    assert answer["change_allowed"] and answer["open_alarms"] == []
    before = len(rows_of(project))
    code, out, err = weekly(project, "record", "--set", "notes=quiet week")
    assert code == 0, out + err
    code, out, err = weekly(project, "finish")
    assert code == 1 and "report" in out
    (project / "docs/seo/runs" / DATE / "report.md").write_text("# Week\n")
    code, out, err = weekly(project, "finish")
    assert code == 0, out + err
    rows = rows_of(project)
    assert len(rows) == before + 1
    last = rows[-1]
    assert (last["run_state"], last["google_indexed"], last["alarms"]) == ("full", "780", "none")
    assert last["notes"].startswith("quiet week")
    contract = contract_of(project)
    assert [p for p in run_record.validate(contract.role_path("run_record"), contract)
            if p.level == "error"] == []
    code, out, err = weekly(project, "record")
    assert code == 1 and "already exists" in out
    code, status = as_json(project, "status")
    assert status["row_today"] and status["report"]
    assert run_cli(["doctor"], cwd=project)[0] == 0


def test_open_alarm_stops_the_change_phase(project):
    weekly(project, "start")
    save_all(project, index_totals={"google_indexed": 500})
    code, out, err = weekly(project, "alarms")
    assert code == 1 and "indexed_drop_week" in out
    code, answer = as_json(project, "gate")
    assert code == 1 and answer["run_state"] == "measure_only"
    assert weekly(project, "gate", "--addresses", "indexed_drop_week")[0] == 0
    weekly(project, "gate", "--reset")
    assert weekly(project, "record", "--state", "full")[0] == 1
    assert weekly(project, "record")[0] == 0
    assert rows_of(project)[-1]["run_state"] == "measure_only"
    assert rows_of(project)[-1]["alarms"] == "indexed_drop_week"


@pytest.mark.parametrize("args", [["--previous-request-open"], ["--metric", "google_indexed"]])
def test_automatic_stops(project, args):
    code, answer = as_json(project, "gate", *args)
    assert code == 1 and answer["run_state"] == "measure_only" and answer["reasons"]


def test_dry_run_and_set(project):
    path = contract_of(project).role_path("run_record")
    before = path.read_bytes()
    code, result = as_json(project, "record", "--dry-run", "--set", "google_indexed=:not_read:signed out",
                           "--set", "change=Title: shorter")
    assert code == 0 and result["written"] is False
    assert "google_indexed:signed out" in result["row"]["not_read"]
    assert result["row"]["change"] == "Title: shorter"
    assert path.read_bytes() == before
    assert not (project / "docs/seo/runs" / DATE).exists()


@pytest.mark.parametrize("item,code", [
    ("google_indexed=:not_read", 2), ("google_indexed=5:not_read:x", 2),
    ("google_indexed=5:unavailable", 2), ("nonsense", 2), ("mine=1", 1), ("run_date=1", 1),
])
def test_bad_set_is_refused(project, item, code):
    assert weekly(project, "record", "--set", item)[0] == code
    assert len(rows_of(project)) == 6


def test_bad_date_is_a_usage_error(project):
    assert weekly(project, "status", today="soon")[0] == 2


def test_paused_run_writes_one_row_and_nothing_else(project):
    toml = project / ".creo/seo.toml"
    toml.write_text(toml.read_text().replace(
        "paused = false", 'paused = true\npaused_reason = "owner away"\npaused_date = 2027-01-01'))
    code, plan = as_json(project, "start")
    assert code == 0 and plan["run_state"] == "paused" and plan["readings"] == []
    assert weekly(project, "adapters")[0] == 0
    assert weekly(project, "alarms")[0] == 0
    assert weekly(project, "gate")[0] == 1
    assert weekly(project, "record", "--state", "full")[0] == 1
    assert weekly(project, "record", "--set", "google_indexed=1")[0] == 1
    code, out, err = weekly(project, "record", "--state", "paused")
    assert code == 0, out + err
    assert weekly(project, "record", "--state", "paused")[0] == 1
    code, out, err = weekly(project, "finish")
    assert code == 0, out + err
    rows = rows_of(project)
    assert len(rows) == 7
    last = rows[-1]
    assert (last["run_state"], last["notes"]) == ("paused", "owner away")
    assert last["google_indexed"] == "" and last["not_read"] == ""
    folder = project / "docs/seo/runs" / DATE
    assert [p.name for p in folder.rglob("*")] == ["plan.json"]
    code, out, err = run_cli(["doctor"], cwd=project)
    assert code == 0 and "paused since 2027-01-01" in out


def test_adapters_store_the_port_readings(project):
    assert weekly(project, "adapters")[0] == 0
    readings = runstore.list_readings(contract_of(project), DATE)
    assert set(readings) == {"family_counts", "live_check"}
    assert readings["family_counts"]["summary"]["listed.parts"]["value"] == 1200
    _, result = as_json(project, "record", "--dry-run")
    assert result["row"]["listed.guides"] == "12"


def test_broken_adapter_is_not_read_never_zero(project):
    (project / "scripts/seo/family_counts.py").write_text("raise SystemExit(1)\n")
    assert weekly(project, "adapters")[0] == 3
    _, result = as_json(project, "record", "--dry-run")
    assert result["row"]["listed.parts"] == ""
    assert "listed.parts:" in result["row"]["not_read"]


def open_cli(project, today=DATE):
    return run_cli(["changes", "open", "--family", "parts", "--statement", "s", "--metric",
                    "google_clicks_7d", "--direction", "up", "--baseline", "84",
                    "--today", today], cwd=project)


def test_changes_open_obeys_the_gate_and_finish_wants_it(project):
    weekly(project, "start")
    save_all(project)
    code, out, err = open_cli(project)
    assert code == 1 and "run weekly gate first" in err
    assert weekly(project, "gate", "--previous-request-open")[0] == 1
    code, out, err = open_cli(project)
    assert code == 1 and "still open" in err
    assert weekly(project, "gate")[0] == 1  # the stop does not vanish with a forgotten flag
    assert weekly(project, "gate", "--reset")[0] == 0
    code, out, err = open_cli(project)
    assert code == 0, out + err
    assert weekly(project, "record")[0] == 0
    folder = project / "docs/seo/runs" / DATE
    (folder / "report.md").write_text("# Week\n")
    code, out, err = weekly(project, "finish")
    assert code == 0, out + err
    (folder / "checks" / "gate.json").unlink()
    code, out, err = weekly(project, "finish")
    assert code == 1 and "gate.json is missing" in out


def test_gate_reads_the_updates_file(project, tmp_path):
    code, out, err = weekly(project, "gate")
    assert "recovery stop: not_evaluated" in out
    updates = tmp_path / "updates.json"
    updates.write_text(json.dumps({"status": "ok", "rows": [
        {"kind": "ranking", "end": "2026-12-31"}, {"kind": "ranking", "end": "2027-01-03"}]}))
    code, answer = as_json(project, "gate", "--updates-file", str(updates))
    assert code == 1 and answer["recovery"]["state"] == "stopped"
    updates.write_text("[]")
    assert weekly(project, "gate", "--updates-file", str(updates))[0] == 2


def test_gate_inputs_are_sticky_inside_one_run(project, tmp_path):
    updates = tmp_path / "updates.json"
    updates.write_text(json.dumps({"status": "ok", "rows": [
        {"kind": "ranking", "end": "2026-12-31"}, {"kind": "ranking", "end": "2027-01-03"}]}))
    assert weekly(project, "gate", "--updates-file", str(updates))[0] == 1
    code, answer = as_json(project, "gate")
    assert code == 1 and answer["recovery"]["state"] == "stopped"
    assert answer["inputs"]["updates"]
    code, answer = as_json(project, "gate", "--reset")
    assert code == 0 and answer["recovery"]["state"] == "not_evaluated"


def test_unattended_is_stored_shown_and_sticky(project, monkeypatch):
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    assert as_json(project, "status")[1]["unattended"] is False
    assert as_json(project, "start")[1]["unattended"] is False
    assert as_json(project, "start", "--unattended")[1]["unattended"] is True
    assert as_json(project, "start")[1]["unattended"] is True
    assert as_json(project, "status")[1]["unattended"] is True
