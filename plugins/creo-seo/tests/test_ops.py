"""ops due, render and status: what is due and why, and the routine block."""

from __future__ import annotations

import json
import re

import pytest

from conftest import run_cli
from creo_seo import ledgers, ops
from creo_seo.resolver import resolve

# 2027-01-04 is a Monday.
MONDAY, TUESDAY = "2027-01-04", "2027-01-05"


@pytest.fixture
def project(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    path = root / ".creo" / "seo.toml"
    text = re.sub(r"\n\[cadence\][^\[]*", "\n", path.read_text())
    path.write_text(text)
    return root


def configure(root, extra):
    with (root / ".creo" / "seo.toml").open("a") as handle:
        handle.write(extra)


def due(root, today):
    result = ops.due(resolve(cwd=root), today)
    return {r["routine"]: r["reason"] for r in result["due"]}


def daily_line(root, day):
    ledgers.append(root / "docs/seo/ledgers/daily.jsonl",
                   {"date": day, "at": f"{day}T07:00:00Z", "state": "ok", "watches": {},
                    "attention": [], "due": [], "unattended": True, "note": None}, "daily")


def finished_baseline(root, day, finished=True):
    folder = root / "docs/seo/runs" / day
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "baseline.json").write_text(json.dumps(
        {"run_date": day, "finished_at": f"{day}T10:00:00Z" if finished else None}))


def panel_report(root, day, n=12):
    folder = root / "docs/seo/runs" / day / "readings"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ai_panel.json").write_text(json.dumps({"rows": [{"engine": "a", "n": n}]}))


def test_daily_is_due_until_today_has_a_line(project):
    assert due(project, TUESDAY)["daily"] == "no daily line for today"
    daily_line(project, TUESDAY)
    assert "daily" not in due(project, TUESDAY)
    configure(project, "\n[cadence]\ndaily = false\n")
    assert "daily" not in due(project, "2027-01-06")


def test_weekly_on_its_day_or_when_late(project):
    # The newest row of the fixture is older than a week, so the run is late on any day.
    assert due(project, TUESDAY)["weekly"].startswith("late:")
    record = project / "docs/seo/runs/weekly.csv"
    header, first, *_ = record.read_text().splitlines()
    record.write_text("\n".join([header, first.replace("2026-11-23", "2026-12-30")]) + "\n")
    assert "weekly" not in due(project, TUESDAY)          # 6 days old, not the weekly day
    assert due(project, MONDAY)["weekly"].startswith("today is the weekly day (mon)")
    assert due(project, "2027-01-07")["weekly"].startswith("late: the newest run row is 8 days")
    record.write_text("\n".join([header, first.replace("2026-11-23", MONDAY)]) + "\n")
    assert "weekly" not in due(project, MONDAY)           # there is a row for today


def test_panel_needs_a_panel_and_age(project):
    assert "panel" not in due(project, TUESDAY)           # none configured
    configure(project, '\n[sources.ai_panel]\naccess = "browser"\n')
    assert due(project, TUESDAY)["panel"] == "no panel report yet"
    panel_report(project, "2026-12-08", n=0)              # a report with no sampled answer
    assert due(project, TUESDAY)["panel"] == "no panel report yet"
    panel_report(project, "2026-12-09")
    assert "panel" not in due(project, "2027-01-05")      # 27 days
    assert due(project, "2027-01-06")["panel"].startswith("the last panel report is 28 days old")


def test_baseline_first_and_again(project):
    assert due(project, TUESDAY)["baseline"].startswith("first")
    finished_baseline(project, "2027-01-04", finished=False)
    assert due(project, TUESDAY)["baseline"].startswith("first")
    finished_baseline(project, "2026-12-08")
    assert "recheck" not in due(project, "2027-01-04")    # 27 days
    found = due(project, TUESDAY)
    assert "28 days old" in found["recheck"] and "baseline" not in found  # once only


def test_paused_has_only_the_reason(project):
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace(
        "paused = false", 'paused = true\npaused_reason = "freeze"\npaused_date = 2027-01-01'))
    assert ops.due(resolve(cwd=project), TUESDAY) == {"paused": "freeze"}


def test_due_names_phase_and_batch(project):
    code, out, err = run_cli(["ops", "due", "--today", TUESDAY, "--json"], cwd=project)
    assert code == 0, err
    result = json.loads(out)
    assert result["phase"] == "operating" and result["fix_batch"] == 0
    code, out, _ = run_cli(["actionplan", "add", "--kind", "code", "--title", "Fix it",
                            "--family", "parts", "--today", TUESDAY, "--json"], cwd=project)
    assert code == 0
    code, _, err = run_cli(["actionplan", "accept", "--all", "--owner-said", "yes do it",
                            "--today", TUESDAY], cwd=project)
    assert code == 0, err
    result = ops.due(resolve(cwd=project), TUESDAY)
    assert result["phase"] == "preparing" and result["fix_batch"] == 1


def test_render_appends_once_and_keeps_other_text(project):
    plan = project / "docs/seo/PLAN.md"
    before = plan.read_text()
    resolved = resolve(cwd=project)
    assert ops.render(resolved, TUESDAY)["changed"] is True
    first = plan.read_bytes()
    assert first.decode().startswith(before)
    assert ops.render(resolved, TUESDAY)["changed"] is False and plan.read_bytes() == first
    plan.write_text(first.decode().replace("| daily | every day", "| daily | stale")
                    + "\nOwner text after.\n")
    ops.render(resolved, TUESDAY)
    text = plan.read_text()
    assert text.count(ops.START) == 1 and "stale" not in text and text.endswith("Owner text after.\n")
    rows = {line.split("|")[1].strip(): line for line in text.splitlines() if line.startswith("| ")}
    assert "conversions" in rows["daily"] and "every Monday" in rows["weekly"]
    assert "not configured" in rows["panel"] and "every 28 days" in rows["re-audit"]


def test_render_shows_only_valid_approvals(project):
    with (project / "docs/seo/approvals.toml").open("a") as handle:
        handle.write('\n[[approval]]\nid = "A-90"\naction = "indexnow.ping"\nby = "owner"\n'
                     'date = 2027-01-01\nexpires = 2027-01-31\nlimit = "once per URL"\n'
                     'conditions = "changed URLs only"\nsource = "plan"\n')
    resolved = resolve(cwd=project)
    assert "ping IndexNow" in ops.block(resolved, TUESDAY)
    assert "ping IndexNow" not in ops.block(resolved, "2027-02-01")


def test_render_refusals(project):
    plan = project / "docs/seo/PLAN.md"
    plan.write_text(f"# Plan\n{ops.START}\nno end marker\n")
    code, _, err = run_cli(["ops", "render", "--today", TUESDAY], cwd=project)
    assert code == 2 and plan.read_text().endswith("no end marker\n")
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace('plan = "docs/seo/PLAN.md"\n', "", 1))
    code, _, err = run_cli(["ops", "render", "--today", TUESDAY], cwd=project)
    assert code == 3 and "paths.plan" in err


def test_status(project):
    daily_line(project, "2027-01-04")
    finished_baseline(project, "2027-01-02")
    code, out, err = run_cli(["ops", "status", "--today", TUESDAY, "--json"], cwd=project)
    assert code == 0, err
    found = json.loads(out)
    assert found["last"] == {"daily": "2027-01-04", "weekly": "2026-12-28", "panel": None,
                             "baseline": "2027-01-02"}
    assert found["phase"] == "operating" and found["action_plan"]["total"] == 0
    assert found["open_alarms"] == []
