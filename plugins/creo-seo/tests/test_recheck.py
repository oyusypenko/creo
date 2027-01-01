"""The scheduled re-audit: once-only first baseline, cadence, both schedule shapes, regressions."""

from __future__ import annotations

import json

import pytest

from conftest import run_cli
from creo_seo import actionplan, baseline, cli, ops, resolver, runstore

FIRST = "2026-12-07"
AGAIN = "2027-01-04"
LATE = "2027-01-12"


@pytest.fixture
def project(copy_fixture, tmp_path, monkeypatch):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    root = copy_fixture("programmatic-recovery")
    (root / "docs/seo/ledgers/action-items.jsonl").unlink(missing_ok=True)
    edit(root, "baseline_days = 90\n", "")
    return root


def edit(root, old, new):
    path = root / ".creo/seo.toml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))


def of(root):
    return resolver.resolve(cwd=root)


def finished(root, day):
    runstore.save_json(of(root).contract, day, "baseline.json",
                       {"run_date": day, "finished_at": f"{day}T10:00:00Z"})


def due(root, day):
    return {r["routine"]: r for r in ops.due(of(root), day)["due"]}


def register(root, day):
    return runstore.load_json(of(root).contract, day, "lists/findings.json")


def audit(root, day, *findings):
    """A whole audit run that reports ``findings`` (message, family)."""
    assert cli.main(["--cwd", str(root), "baseline", "start", "--today", day]) == 0
    for message, family in findings:
        assert cli.main(["--cwd", str(root), "baseline", "add-finding", "--step", "codebase",
                         "--level", "fail", "--kind", "code", "--family",
                         family, "--message", message, "--evidence", "scripts/seo/x.py:1",
                         "--today", day]) == 0
    state = baseline.load_state(of(root).contract, day)
    for name, entry in state["steps"].items():
        if entry["status"] == "pending":
            assert cli.main(["--cwd", str(root), "baseline", "step", name, "--status",
                             "not_read", "--reason", "test", "--today", day]) == 0


def finish(root, day):
    assert cli.main(["--cwd", str(root), "baseline", "collect", "--today", day]) == 0
    (runstore.run_dir(of(root).contract, day) / "baseline-report.md").write_text("Report.\n")
    (runstore.run_dir(of(root).contract, day) / "recheck-report.md").write_text("Report.\n")


def test_the_first_baseline_is_once_and_the_re_audit_repeats(project):
    assert "baseline" in due(project, AGAIN) and "recheck" not in due(project, AGAIN)
    finished(project, FIRST)
    assert "recheck" not in due(project, "2027-01-03")
    found = due(project, AGAIN)
    assert "recheck" in found and "baseline" not in found
    assert list(found)[-1] == "recheck"  # the last routine of the daily job


@pytest.mark.parametrize("keys, days", [("", 28), ("baseline_days = 90\n", 90),
                                        ("baseline_days = 90\naudit_days = 14\n", 14)])
def test_the_cadence_and_old_contracts(project, keys, days):
    edit(project, "panel_days = 28\n", "panel_days = 28\n" + keys)
    assert of(project).effective["cadence"]["audit_days"] == days


def test_with_its_own_job_the_daily_run_only_reports_a_late_re_audit(project):
    finished(project, FIRST)
    edit(project, "paused = false", 'paused = false\naudit_cron = "0 6 1 * *"')
    assert "recheck" not in due(project, AGAIN)
    late = due(project, LATE)["recheck"]
    assert late["report_only"] and "audit_cron" in late["reason"]


def test_the_re_audit_reopens_what_came_back(project):
    audit(project, FIRST, ("canonical is wrong", "parts"), ("title is missing", "brands"))
    finish(project, FIRST)
    assert register(project, FIRST)["kind"] == "first"
    assert cli.main(["--cwd", str(project), "baseline", "finish", "--today", FIRST]) == 0
    assert cli.main(["--cwd", str(project), "actionplan", "propose", "--today", FIRST]) == 0
    ids = sorted(actionplan.items(of(project).contract))
    assert cli.main(["--cwd", str(project), "actionplan", "accept", ids[0], "--owner-said",
                     "yes, do it", "--today", FIRST]) == 0
    for state in ("in_progress", "shipped", "verified"):
        actionplan.set_state(of(project), [ids[0]], state, today=FIRST)
    item = actionplan.items(of(project).contract)[ids[0]]
    message = next(f["message"] for f in register(project, FIRST)["findings"]
                   if f["id"] in item["findings"])

    audit(project, AGAIN, (message, item["family"]), ("something else broke", "guides"))
    finish(project, AGAIN)
    found = register(project, AGAIN)
    assert found["kind"] == "recheck" and found["came_back"] == [ids[0]]
    assert {f["status"] for f in found["findings"]} >= {"regressed", "new"}
    assert actionplan.items(of(project).contract)[ids[0]]["state"] == "verified"  # not yet
    assert cli.main(["--cwd", str(project), "baseline", "finish", "--today", AGAIN]) == 0
    after = actionplan.items(of(project).contract)
    assert after[ids[0]]["state"] == "accepted" and "came back" in after[ids[0]]["reason"]
    assert sorted(after) == ids  # nothing proposed or accepted by the audit itself


def test_an_item_never_accepted_is_not_reopened(project):
    added = actionplan.add(of(project), today=FIRST, title="x", kind="code", family="parts")
    assert actionplan.reopen(of(project), added["id"], today=FIRST, reason="r") is None


def test_the_re_audit_reuses_a_fresh_panel_and_old_market_readings(project):
    finished(project, FIRST)
    edit(project, "[sources.outcomes]", '[sources.ai_panel]\naccess = "browser"\n\n'
                                        "[sources.outcomes]")
    readings = runstore.run_dir(of(project).contract, "2026-12-30", create=True) / "readings"
    readings.mkdir(parents=True, exist_ok=True)
    (readings / "ai_panel.json").write_text(json.dumps({"rows": [{"engine": "a", "n": 3}]}))
    code, out, err = run_cli(["--json", "baseline", "start", "--today", AGAIN], cwd=project)
    assert code == 0, out + err
    state = baseline.load_state(of(project).contract, AGAIN)
    assert state["kind"] == "recheck"
    assert "2026-12-30" in state["steps"]["geo_panel"]["reason"]
    assert "--routine audit" in baseline.commands("market", AGAIN, "recheck")


def test_the_re_audit_may_run_unattended_and_accepts_nothing(project):
    finished(project, FIRST)
    code, out, err = run_cli(["baseline", "start", "--unattended", "--today", AGAIN], cwd=project)
    assert code == 0, out + err
    code, _, _ = run_cli(["actionplan", "accept", "--all", "--owner-said", "yes",
                          "--today", AGAIN], cwd=project)
    assert code != 0


def test_the_schedule_template_of_the_re_audit(project):
    for runner, said in (("desktop", "/creo-seo:baseline-recheck"), ("actions", "audit run")):
        code, out, err = run_cli(["setup", "schedule-template", "--runner", runner, "--kind",
                                  "recheck"], cwd=project)
        assert code == 0 and said in out, err


def test_every_audit_step_is_covered_by_the_re_audit():
    from conftest import PLUGIN_ROOT

    for name in ("reference/path.md", "README.md"):
        text = (PLUGIN_ROOT / name).read_text(encoding="utf-8")
        table = text.split("What re-verifies each audit step", 1)[1]
        rows = {line.split("|")[1].strip(" `"): [c.strip() for c in line.split("|")[2:-1]]
                for line in table.splitlines() if line.startswith("| `")}
        assert set(baseline.STEP_NAMES) <= set(rows), name
        assert all(rows[step][2] != "no" for step in baseline.STEP_NAMES), name
