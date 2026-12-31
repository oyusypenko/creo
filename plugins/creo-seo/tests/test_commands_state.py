"""The changes, approvals and ledger commands, and the state doctor checks."""

from __future__ import annotations

import csv
import json

import pytest

from conftest import run_cli
from creo_seo import envelope, resolver, runstore
from creo_seo.doctor_checks import state

PAGE = "https://www.example.com/guides/new-page/"
OPEN = ["changes", "open", "--family", "parts", "--statement", "s", "--metric", "google_clicks_7d",
        "--direction", "up", "--baseline", "80", "--today", "2026-12-30"]


@pytest.fixture
def project(copy_fixture):
    return copy_fixture("programmatic-recovery")


def gated(project, today="2026-12-30"):
    contract = resolver.resolve(cwd=project).contract
    env = envelope.make("search_performance", [], source="test", access="browser",
                        summary={"google_clicks_7d": envelope.value(80)})
    runstore.save_reading(contract, today, "search_performance", env)
    code, out, err = run_cli(["weekly", "gate", "--today", today], cwd=project)
    assert code == 0, out + err


def cli(project, *args, code=0):
    got, out, err = run_cli([*args, "--json"], cwd=project)
    assert got == code, out + err
    assert "Traceback" not in err
    return json.loads(out)


def test_changes_flow(project):
    assert cli(project, *OPEN, code=1)["reasons"] == ["run weekly gate first"]
    gated(project)
    change = cli(project, *OPEN)["change"]
    assert change["id"] == "C-2026-12-30-1"
    assert "1 of 1" in cli(project, *OPEN, code=1)["reasons"][-1]
    assert cli(project, "changes", "due", "--today", "2026-12-30")["due"] == []
    assert cli(project, "changes", "grade", change["id"], "--observed", "90", "--today",
               "2027-02-01", code=1)["reasons"] == [
        "not live yet: record the live date with changes update"]
    cli(project, "changes", "update", change["id"], "--live", "2026-12-30", "--today", "2026-12-30")
    early = cli(project, "changes", "grade", change["id"], "--observed", "90",
                "--today", "2027-01-01", code=1)
    assert "too early" in early["reasons"][0]
    cli(project, "changes", "grade", change["id"], "--today", "2027-02-01", code=2)
    done = cli(project, "changes", "grade", change["id"], "--observed", "120", "--swing", "0.1",
               "--today", "2027-02-01")
    assert done["change"]["verdict"] == "worked"
    assert len(cli(project, "changes", "list")["changes"]) == 3
    assert cli(project, "changes", "summary")["judged"] == 2
    assert cli(project, "changes", "swing", "--values", "1,2,3")["swing"] is None
    assert cli(project, "changes", "gate", "--today", "2027-01-11", code=1)["due"] == ["CH-002"]


def test_named_alarm_blocks_open(project):
    gated(project)
    cli(project, *OPEN, "--open-alarm", "sitemap_move", code=1)
    cli(project, *OPEN, "--open-alarm", "sitemap_move", "--addresses", "sitemap_move")


def test_alarm_of_the_last_run_row_blocks_open_and_swing_reads_the_column(project):
    pytest.importorskip("creo_seo.run_record")
    path = project / "docs/seo/runs/weekly.csv"
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert cli(project, "changes", "swing", "--column", "google_clicks_7d")["values"] == 6
    rows[-1]["alarms"] = "indexed_drop_week"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    assert "indexed_drop_week" in cli(project, *OPEN, code=1)["reasons"][0]


def test_alarms_of_this_run_replace_the_older_row(project):
    runstore = pytest.importorskip("creo_seo.runstore")
    contract = resolver.resolve(cwd=project).contract
    runstore.save_json(contract, "2026-12-30", "checks/alarms.json", {"open": ["manual_action"]})
    assert "manual_action" in cli(project, *OPEN, code=1)["reasons"][0]


def test_approvals_commands(project):
    ledger = project / "docs/seo/ledgers/console-actions.jsonl"
    before = ledger.read_bytes()
    today = ["--today", "2026-12-30"]
    args = ["console.validate_fix", "--target", PAGE, *today]
    assert cli(project, "approvals", "check", *args, code=4)["allowed"] is False
    cli(project, "approvals", "record", *args, "--result", "ok", code=4)
    cli(project, "approvals", "check", "floor.url_removal", "--target", PAGE, code=1)
    assert ledger.read_bytes() == before
    args = ["console.sitemap.submit", "--target", "https://www.example.com/sitemap.xml", *today]
    assert cli(project, "approvals", "check", *args)["approval_id"] == "A-2026-12-07-1"
    assert cli(project, "approvals", "record", *args, "--result", "ok")["entry"]["result"] == "ok"
    cli(project, "approvals", "check", *args, code=1)
    listed = cli(project, "approvals", "list", *today)["approvals"]
    assert [a["valid"] for a in listed] == [True, True]


def test_ledger_commands_and_corrupt_line(project):
    assert len(cli(project, "ledger", "show", "changes")["records"]) == 2
    assert len(cli(project, "ledger", "show", "changes", "--current")["records"]) == 2
    assert cli(project, "ledger", "validate")["ok"]
    with (project / "docs/seo/ledgers/changes.jsonl").open("a") as handle:
        handle.write("{broken\n")
    assert "line 3" in cli(project, "ledger", "validate", code=1)["problems"][0]
    assert "line 3" in cli(project, "ledger", "show", "changes", code=2)["reason"]
    assert "line 3" in cli(project, "changes", "list", code=2)["reasons"][0]


def checks(project, today="2026-12-30"):
    found = state.checks(resolver.resolve(cwd=project), {"today": today})
    return {c.id: c for c in found}


def test_doctor_reports_due_changes_and_verdicts(project):
    found = checks(project)
    assert {c.status for c in found.values()} == {"ok"}
    assert found["changes.verdicts"].detail == ["check: worked 1"]
    late = checks(project, "2027-02-01")["changes.due"]
    assert late.status == "warn" and "CH-002" in late.message


def test_doctor_reports_broken_files(project):
    with (project / "docs/seo/approvals.toml").open("a") as handle:
        handle.write('\n[[approval]]\nid = "A-9"\ndate = 2026-12-01\nby = "owner"\n'
                     'action = "go ahead"\nlimit = "any"\nconditions = ""\nsource = "plan"\n')
    with (project / "docs/seo/ledgers/console-actions.jsonl").open("a") as handle:
        handle.write("{broken\n")
    found = checks(project)
    assert found["approvals.parse"].status == "warn" and "go ahead" in found["approvals.parse"].detail[0]
    assert found["ledgers.parse"].status == "fail" and "line 3" in found["ledgers.parse"].detail[0]
    code, out, err = run_cli(["doctor"], cwd=project)
    assert code == 1 and "Traceback" not in out + err


def test_changes_update_withdraw_and_list_state(project):
    gated(project)
    ident = cli(project, *OPEN)["change"]["id"]
    today = ["--today", "2026-12-30"]

    def state():
        found = cli(project, "changes", "list")["changes"]
        return next(c["change_state"] for c in found if c["id"] == ident)

    assert state() == "proposed"
    cli(project, "changes", "update", ident, "--pr", "#7", *today)
    assert state() == "in review"
    cli(project, "changes", "update", "C-none", "--pr", "#7", *today, code=2)
    cli(project, "changes", "update", ident, *today, code=2)
    cli(project, "changes", "withdraw", ident, "--reason", "not needed", *today)
    assert state() == "withdrawn"
    code, out, _ = run_cli(["changes", "list"], cwd=project)
    assert code == 0 and "withdrawn (not needed)" in out


def test_doctor_counts_session_permissions(project):
    from creo_seo.doctor_checks import state

    path = project / "docs/seo/ledgers/console-actions.jsonl"
    line = {"action": "console.sitemap.submit", "target": "t", "result": "ok",
            "approval": "session"}
    with path.open("a") as handle:
        for at in ("2026-12-29T00:00:00Z", "2026-08-01T00:00:00Z"):
            handle.write(json.dumps({**line, "at": at}) + "\n")
    found = state.checks(resolver.resolve(cwd=project), {"today": "2026-12-30"})
    message = next(c.message for c in found if c.id == "approvals.session")
    assert message.startswith("1 ledger actions of the last 90 days")


@pytest.mark.parametrize("name", ["daily", "action-items"])
def test_daily_and_action_items_ledgers_are_validated(project, name):
    path = project / f"docs/seo/ledgers/{name}.jsonl"
    path.write_text("")
    assert cli(project, "ledger", "show", name)["records"] == []
    assert cli(project, "ledger", "show", name, "--current")["records"] == []
    assert cli(project, "ledger", "validate")["ok"]
    assert checks(project)["ledgers.parse"].status == "ok"
    path.write_text('{"date": "2026-12-30", "id": "A-1"}\n')
    assert f"{name}.jsonl: line 1" in cli(project, "ledger", "validate", code=1)["problems"][0]
    found = checks(project)["ledgers.parse"]
    assert found.status == "fail" and f"{name}.jsonl" in found.detail[0]
